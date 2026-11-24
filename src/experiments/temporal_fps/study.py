"""Modelos e métricas de validação do experimento rf_temporal_v1."""

from collections import Counter
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix

from src.counting.counter import temporal_feature_mask
from src.counting.counter_v2 import count_repetitions_v2
from src.data.acquisition import digest
from src.data.processing_run import read_json
from src.features.extraction import FEATURE_NAMES
from src.models.first_experiment import CLASSES, RF_PARAMS

from .representation import (
    EPS, RATES, SCENARIOS, Variant, calibrate_fixed, observations, sample_indices, schema, validate_matrix,
    window_targets, windows,
)

VARIANTS = {
    "primary": Variant(),
    "raw": Variant(displacement="raw"),
    "accumulated": Variant(displacement="accumulated"),
    "observation_weights": Variant(weights="observation"),
    "batch_filter": Variant(filtering="batch"),
    "history_filter": Variant(filtering="history"),
    "fixed_filter": Variant(filtering="fixed"),
    "long_1_5": Variant(duration=1.5),
    "long_2": Variant(duration=2.),
}
ABSTAIN = "inconclusive"
PROTOCOL = Path("docs/experiments/temporal_fps/protocol.md")


def dataset(clips, variant, sampling, fixed, cache):
    rows = []
    for clip in clips:
        targets = window_targets(clip, variant.duration)
        if not targets:
            continue
        for scenario in SCENARIOS:
            ids = sampling[clip.segment, scenario]
            key = clip.segment, scenario, variant.filtering
            if key not in cache:
                cache[key] = observations(clip, ids, variant.filtering, fixed)
            for row in windows(*cache[key], targets, variant):
                rows.append({**row, "segment": clip.segment, "participant": clip.participant, "group": clip.group,
                             "exercise": clip.exercise, "scenario": scenario})
    return rows


def _key(row):
    return row["segment"], row["first"], row["last"]


def weight_training(rows):
    if any(r["group"] != "train" for r in rows):
        raise ValueError("Ajuste recusado fora da partição de treino.")
    views = Counter(_key(row) for row in rows)
    per_person = Counter(person for person, _ in {(row["participant"], _key(row)) for row in rows})
    weights = np.array([1 / (views[_key(r)] * per_person[r["participant"]]) for r in rows])
    return weights / weights.mean()


def fit(rows, variant, name, output, *, native_only=False):
    picks = [r for r in rows if r["group"] == "train" and not r["reasons"]
             and (not native_only or r["scenario"] == "native")]
    if {r["exercise"] for r in picks} != set(CLASSES):
        raise ValueError(f"Treino {name} sem todas as classes.")
    weights = weight_training(picks)
    artifact = schema(variant)
    names = [column["name"] for column in artifact["columns"]]
    X = np.stack([r["values"] for r in picks])
    validate_matrix(X, names, artifact)
    rf = RandomForestClassifier(**RF_PARAMS)
    started = perf_counter()
    rf.fit(X, [r["exercise"] for r in picks], sample_weight=weights)
    seconds = perf_counter() - started
    filename = output / f"{name}.joblib"
    if filename.exists():
        raise FileExistsError(filename)
    joblib.dump(rf, filename, compress=3)
    names_by_importance = sorted(zip(names, rf.feature_importances_.tolist()), key=lambda pair: -pair[1])
    trained = {"schema": artifact, "scenario_rows": dict(Counter(r["scenario"] for r in picks)),
               "participant_rows": dict(Counter(r["participant"] for r in picks)),
               "train_rows": len(picks), "train_unique_windows": len({_key(r) for r in picks}),
               "seconds_training": seconds, "sha256": digest(filename),
               "impurity_importance_desc": dict(names_by_importance)}
    return rf, trained


def metric_slice(rows, labels=CLASSES):
    truth = [r["exercise"] for r in rows]
    pred = [r["prediction"] for r in rows]
    known = [r for r in rows if r["prediction"] != ABSTAIN]
    def scores(y, p):
        if not y:
            return None
        report = classification_report(y, p, labels=labels, output_dict=True, zero_division=0)
        return {"accuracy": float(np.mean(np.array(y) == p)), "macro_f1": report["macro avg"]["f1-score"],
                "per_class": {label: report[label] for label in labels}}
    matrix = confusion_matrix(truth, pred, labels=(*CLASSES, ABSTAIN))[:3, :].tolist()
    return {"n": len(rows), "eligible": len(known), "coverage": len(known) / len(rows),
            "inconclusive_fraction": 1 - len(known) / len(rows),
            "reasons": dict(Counter(reason for r in rows for reason in r["reasons"])),
            "inclusive": scores(truth, pred),
            "eligible_only": scores([r["exercise"] for r in known], [r["prediction"] for r in known]),
            "confusion_true_by_predicted": matrix}


def evaluate(rows, model, expected, *, historic_predictions=None):
    result = {}
    names = [column["name"] for column in expected["columns"]]
    native = {}
    for scenario in SCENARIOS:
        relevant = [r for r in rows if r["group"] == "validation" and r["scenario"] == scenario]
        if not relevant:
            continue
        accepted = [r for r in relevant if not r["reasons"]]
        elapsed = 0.
        if historic_predictions is not None:
            elapsed, predicted = historic_predictions
        elif accepted:
            X = np.stack([r["values"] for r in accepted])
            validate_matrix(X, names, expected)
            started = perf_counter()
            predicted = model.predict(X).tolist()
            elapsed = perf_counter() - started
        else:
            predicted = []
        lookup = {_key(r): pred for r, pred in zip(accepted, predicted, strict=True)}
        labelled = [{**r, "prediction": lookup.get(_key(r), ABSTAIN)} for r in relevant]
        details = metric_slice(labelled)
        if scenario == "native":
            native = lookup
        pairs = [(p, native[k]) for k, p in lookup.items() if k in native]
        details["paired_against_native"] = len(pairs)
        details["agreement_with_eligible_native"] = float(np.mean([a == b for a, b in pairs])) if pairs else None
        details["seconds_prediction"] = elapsed
        people = sorted({r["participant"] for r in labelled})
        slices = {p: [r for r in labelled if r["participant"] == p] for p in people}
        details["by_participant"] = {p: metric_slice(part, tuple(k for k in CLASSES if any(r["exercise"] == k for r in part)))
                                     for p, part in slices.items()}
        details["class_coverage"] = {
            label: sum(r["exercise"] == label for r in accepted) / n for label in CLASSES
            if (n := sum(r["exercise"] == label for r in relevant))
        }
        result[scenario] = details
    return result


def baseline(predictor, table):
    started = perf_counter()
    predicted = predictor.predict(table["X"], feature_names=table["feature_names"]).tolist()
    elapsed = perf_counter() - started
    rows = [{"group": "validation", "scenario": "native", "segment": str(segment), "first": int(lo),
             "last": int(hi), "participant": int(person), "exercise": str(label), "reasons": []}
            for segment, lo, hi, person, label in zip(*(table[k] for k in
                ("segment_id", "frame_start", "frame_end", "participant_id", "y")), strict=True)]
    return evaluate(rows, predictor, predictor.schema, historic_predictions=(elapsed, predicted))


def timing_summary(clips, sampling):
    summary = {}
    for scenario in SCENARIOS:
        intervals, rates, counts = [], [], []
        for clip in clips:
            t = clip.times[sampling[clip.segment, scenario]]
            intervals.extend(np.diff(t).tolist())
            rates.append(len(t) / clip.duration)
            counts.append(len(t))
        summary[scenario] = {"observations": sum(counts), "median_observations_per_second": float(np.median(rates)),
                             "interval_ms": dict(zip(("minimum", "median", "p95", "max"),
                                                       (np.quantile(intervals, [0, .5, .95, 1]) * 1000).tolist()))}
    return summary


def redundancy_and_extrema(rows):
    native = {_key(r): r["values"] for r in rows if r["scenario"] == "native" and not r["reasons"]}
    eligible = [r for r in rows if r["group"] == "validation" and not r["reasons"]]
    X = np.stack([r["values"] for r in eligible])
    redundancy = {"displacement_to_speed_r": np.diag(np.corrcoef(X[:, 28:36], rowvar=False)[:4, 4:]).tolist(),
                  "max_abs_residual_disp_minus_speed_over_30": float(abs(X[:, 28:32] - X[:, 32:] / 30).max())}
    bounds = list(range(2, 36, 4)) + list(range(3, 36, 4))
    names = [column["name"] for column in schema(Variant())["columns"]]
    for scenario in SCENARIOS:
        paired = [(r["values"], native[_key(r)]) for r in eligible if r["scenario"] == scenario and _key(r) in native]
        if paired:
            diff = np.abs(np.stack([a - b for a, b in paired]))
            redundancy.setdefault("extrema_against_native", {})[scenario] = {
                "pairs": len(paired), "median_absolute_error_by_bound": {
                    names[j]: float(np.median(diff[:, j])) for j in bounds}}
    return redundancy


def prefix_audit(clips, sampling, fixed, cache):
    result = {}
    for policy in ("batch", "history", "rolling", "fixed"):
        counts, changed = Counter(), []
        variant = Variant(filtering=policy)
        for clip in clips:
            for scenario in ("native", "vfr_10_20"):
                targets = window_targets(clip, 1.)
                if not targets:
                    continue
                indices = sampling[clip.segment, scenario]
                original = list(windows(*cache[clip.segment, scenario, policy], targets, variant))
                for target, before in zip(targets, original, strict=True):
                    ids = indices[clip.times[indices] < target[1] - EPS]
                    after, = windows(*observations(clip, ids, policy, fixed), [target], variant)
                    flags = {"count_change": not np.array_equal(after["counts"], before["counts"]),
                             "value_change": not np.allclose(after["values"], before["values"], atol=1e-12, rtol=0, equal_nan=True),
                             "reasons_change": after["reasons"] != before["reasons"],
                             "eligibility_change": bool(after["reasons"]) != bool(before["reasons"])}
                    counts["windows"] += 1
                    counts.update(k for k, value in flags.items() if value)
                    if any(flags.values()):
                        changed.append({"segment": clip.segment, "first": before["first"], "scenario": scenario, **flags})
        result[policy] = {**counts, "changed": changed}
    return result


def counting_diagnostic(clips, sampling, code):
    manifest = code / "docs/manifests/counting_human_reference_v1.json"
    receipt = read_json(code / "docs/reports/stage5_3_1_reference_receipt_v1.json")
    if digest(manifest) != receipt["reference_manifest_sha256"]:
        raise ValueError("Referências humanas divergentes do recibo.")
    binding = {item["reference"]["segment_id"]: item["original_review_entry"] for item in receipt["bound_sources"]}
    by_segment = {c.segment: c for c in clips}
    report = {}
    for scenario in SCENARIOS:
        cases = []
        for ref in read_json(manifest)["entries"]:
            c = by_segment[ref["segment_id"]]
            original = binding[c.segment]
            if (c.exercise != ref["exercise"] or c.participant != ref["participant_id"] or c.group != ref["split"]
                    or c.receipt["feature_sha256"] != original["feature_npz_sha256"]
                    or original["video_frames"] != {"start": c.frames[0], "end": c.frames[-1]}):
                raise ValueError("Referência humana fora do recorte exato.")
            ids = sampling[c.segment, scenario]
            data = c.historic
            temporal = temporal_feature_mask(c.masks["valid_temporal_pair_xy"])[ids]
            result = count_repetitions_v2(c.exercise, data["values"][ids], data["timestamp_msec"][ids],
                                          data["valid"][ids], feature_names=FEATURE_NAMES, frame_index=c.frames[ids],
                                          temporal_valid=temporal)
            # Amplitude dos canais brutos, independente da possibilidade de integrar um ciclo.
            columns = (0, 1) if c.exercise == "squats" else (2, 3) if c.exercise == "bicep_curls" else (4, 5, 6)
            ratios = []
            for j in columns:
                full = data["values"][:, j]
                observed = full[ids]
                a, b = full[np.isfinite(full)], observed[np.isfinite(observed)]
                ratios.append(float(np.ptp(b) / np.ptp(a)) if len(a) and len(b) and np.ptp(a) else None)
            cases.append({"segment": c.segment, "reference": ref["complete_cycles"], "exercise": c.exercise,
                          "observation_count": len(ids), "skipped_frame_boundaries": int((np.diff(c.frames[ids]) != 1).sum()),
                          "retained_raw_range_fraction": ratios, "prediction": result.repetitions,
                          "mode": result.motion_mode, "reasons": result.diagnostics["summary"]["inconclusive_reasons"],
                          "per_arm": {side: arm["repetitions"] for side, arm in result.per_arm.items()}})
        errors = [abs(r["reference"] - r["prediction"]) for r in cases if r["prediction"] is not None]
        report[scenario] = {"n": len(cases), "numeric": len(errors), "coverage": len(errors) / len(cases),
                            "mae": float(np.mean(errors)) if errors else None,
                            "exact_fraction": float(np.mean(np.array(errors) == 0)) if errors else None,
                            "details": cases}
    return report


def decision(reports):
    val = lambda metric: metric["inclusive"]["macro_f1"]
    a, c, d = (reports[name] for name in ("A", "C", "D"))
    comparison = d["native"]
    native_gate = val(comparison) >= val(a["native"]) - .05
    per_rate = {}
    for rate in RATES:
        key = "native" if rate == 30 else str(rate)
        row = d[key]
        per_rate[rate] = {
            "coverage": row["coverage"] >= .80, "macro_f1": val(row) >= .75,
            "per_class_recall": all(v["recall"] >= .65 for v in row["inclusive"]["per_class"].values()),
            "relative_to_native": val(row) >= val(comparison) - .08,
            "native_vs_A": native_gate,
        }
    lesser = [str(r) for r in RATES if r < 30]
    gain = float(np.mean([val(d[key]) - val(c[key]) for key in lesser]))
    candidates = [key for key in reports if key.startswith("D") and key not in ("D_batch_filter", "D_long_1_5", "D_long_2")]
    ranked = sorted(candidates, key=lambda key: (-np.mean([val(reports[key][k]) for k in lesser]),
                                                 -np.mean([reports[key][k]["coverage"] for k in lesser])))
    return {"per_rate_gates": per_rate, "minimum_acceptable_rate": next((r for r, gates in per_rate.items() if all(gates.values())), None),
            "native_vs_A_macro_f1_delta": val(comparison) - val(a["native"]), "mean_gain_from_augmentation": gain,
            "augmentation_gate": native_gate and gain >= .03, "rank_causal_ablation_1s": ranked}
