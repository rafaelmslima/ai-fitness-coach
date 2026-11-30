"""Validação e comparação offline RA-13, sem câmera, transporte ou API."""

import json
from pathlib import Path

import numpy as np
from jsonschema import Draft202012Validator

from src.data.acquisition import digest
from src.data.supervised_processing import MAJOR_JOINTS
from src.features.extraction import AGGREGATIONS, FEATURE_NAMES
from src.models.inference import load_classifier, make_schema
from src.models.video_engine import CLASSES, FPS, PTS_TOLERANCE_MS, build_features

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "docs/contracts/live_pose_v1.schema.json"
REFERENCE = ROOT / "docs/reports/stage5_2_ra03_verification_v1.json"
EXPERIMENT = ROOT / "docs/experiments/stage5_1_v1.json"
DEFAULT_FIXTURE = ROOT / "docs/examples/live_pose_development_v1.json"

# Triagem exploratória, registrada antes de receber amostras do navegador.
FEATURE_P95_LIMITS = (5., 5., 5., 5., 5., 5., .10, .025, .75)
MIN_MATCH = .95
MAX_COVERAGE_DELTA = .05
MAX_XY_P95_DIAGONALS = .02


def read_json(path):
    def reject(token):
        raise ValueError(f"JSON não admite {token}.")

    def unique(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError("Chave JSON duplicada.")
        return result

    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle, parse_constant=reject, object_pairs_hook=unique)


def validate_record(record):
    """Valida forma, números e ordem. Uma perda ou VFR é registrável, porém inelegível."""
    validator = Draft202012Validator(read_json(SCHEMA))
    if error := next(validator.iter_errors(record), None):
        # Não inclui o valor recebido no erro, pois pode conter landmarks.
        raise ValueError(f"Esquema inválido em {error.json_path} ({error.validator}).")
    samples = record["samples"]
    frames = np.array([item["frame_index"] for item in samples], dtype=np.int64)
    times = np.array([item["timestamp_ms"] for item in samples], dtype=float)
    if frames[0] != 0 or times[0] != 0:
        raise ValueError("SESSION_ORIGIN: primeiro frame e timestamp devem começar em zero.")
    if (np.diff(frames) <= 0).any():
        raise ValueError("FRAME_ORDER: índice repetido ou fora de ordem.")
    if not np.isfinite(times).all() or (np.diff(times) <= 0).any():
        raise ValueError("TIMESTAMP_ORDER: timestamp indisponível, repetido ou regressivo.")

    landmarks = np.full((len(samples), 33, 5), np.nan)
    detected = np.array([item["state"] == "pose" for item in samples], dtype=bool)
    for i in np.flatnonzero(detected):
        points = samples[i]["landmarks"]
        values = np.asarray(points, dtype=float)
        present = np.array([[field is not None for field in point] for point in points])
        if not np.isfinite(values[present]).all() or (np.abs(values[present]) > np.finfo(np.float32).max).any():
            raise ValueError("NONFINITE_LANDMARK: use números finitos no intervalo float32 ou null.")
        landmarks[i] = values

    timing = []
    if (np.diff(frames) != 1).any() or any(item["state"] == "frame_lost" for item in samples):
        timing.append("FRAME_GAP")
    drift = np.abs(times - frames * (1000 / FPS))
    if (drift > PTS_TOLERANCE_MS).any():
        timing.append("UNSUPPORTED_CADENCE")
    arrays = {"frame_index": frames, "timestamp_msec_raw": times, "timestamp_ms": np.rint(times).astype(np.int64),
              "landmarks": landmarks, "world_landmarks": np.full_like(landmarks, np.nan), "pose_detected": detected}
    return arrays, {"eligible": not timing, "reasons": timing, "max_drift_ms": float(drift.max()),
                    "no_pose_frames": sum(item["state"] == "no_pose" for item in samples),
                    "marked_lost_frames": sum(item["state"] == "frame_lost" for item in samples),
                    "omitted_frames": int(frames[-1] + 1 - len(samples))}


def development_fixture(path=DEFAULT_FIXTURE):
    fixture = read_json(path)
    if digest(EXPERIMENT) != read_json(REFERENCE)["frozen_manifest_sha256"]:
        raise ValueError("Manifesto da divisão congelada divergente.")
    split = read_json(EXPERIMENT)["splits"]
    group = fixture["group"]
    participant = fixture["participant"]
    if (group not in ("train", "validation") or type(participant) is not int
            or participant not in split[group]["participants"] or participant in split["test"]["participants"]):
        raise ValueError("Amostra fora dos grupos de desenvolvimento.")
    start, end = fixture["source_frames"]
    window_intervals = [item.split(":", 1)[1] for item in split[group]["window_ids"]
                        if item.startswith(f"{fixture['segment']}:")]
    if (fixture["session"] != fixture["segment"].split("-")[0] or fixture["exercise"] not in CLASSES
            or not fixture["provenance"].strip() or type(start) is not int or type(end) is not int
            or not 0 <= start <= end or not any(
                start <= left <= right <= end for left, right in (map(int, value.split("-")) for value in window_intervals)
            )):
        raise ValueError("Identificação ou intervalo de desenvolvimento sem vínculo com a divisão congelada.")
    return fixture


def frozen_predictor(path):
    expected = read_json(REFERENCE)["trained_bundle_hashes"]
    for name in ("artifact_receipt.json", "feature_schema.json", "random_forest.joblib"):
        if digest(path / name) != expected[name]:
            raise ValueError(f"SHA-256 congelado divergente para {name}.")
    predictor = load_classifier(path)
    if predictor.schema != make_schema() or set(predictor.estimator.classes_) != set(CLASSES):
        raise ValueError("Esquema/estimador divergente.")
    return predictor


def _derive(arrays, width, height):
    _, masks, features, aggregate, motion = build_features(arrays, width, height)
    names = [column["name"] for column in make_schema()["columns"]]
    if aggregate["feature_names"] != names:
        raise ValueError("Ordem das 36 features divergente.")
    windows = []
    for row, event in zip(aggregate["rows"], motion["windows"], strict=True):
        reasons = list(event["reasons"])
        if not row["valid"].all() or not np.isfinite(row["values"]).all():
            reasons.append("incomplete_features")
        windows.append((row, reasons))
    return masks, features, windows, names


def prefix_check(arrays, width, height, full_windows):
    """Contraexemplo mensurável à hipótese de equivalência incremental."""
    changed = []
    for full, full_reasons in full_windows:
        end = full["end_offset"] + 1
        # O último prefixo é o bloco completo e já foi calculado.
        if end == len(arrays["frame_index"]):
            continue
        prefix = {name: values[:end] for name, values in arrays.items()}
        _, _, windows, _ = _derive(prefix, width, height)
        local, reasons = windows[-1]
        coverage_changed = not np.array_equal(local["valid_count"], full["valid_count"])
        values_changed = not np.allclose(local["values"], full["values"], rtol=0, atol=1e-12, equal_nan=True)
        if reasons != full_reasons or values_changed or coverage_changed:
            changed.append({"frame_end": full["frame_end"], "eligible_changed": bool(reasons) != bool(full_reasons),
                            "coverage_changed": coverage_changed, "values_changed": values_changed,
                            "prefix_reasons": reasons, "full_reasons": full_reasons})
    return {"windows": len(full_windows), "changed": changed}


def _stats(errors):
    return {"paired": int(errors.size), "mae": float(errors.mean()) if errors.size else None,
            "p95": float(np.percentile(errors, 95)) if errors.size else None}


def _feature_stats(names, a, b, mask_a, mask_b, limits):
    result = {}
    for i, (name, limit) in enumerate(zip(names, limits, strict=True)):
        use = mask_a[:, i] & mask_b[:, i]
        delta = np.abs(a[use, i] - b[use, i])
        before, after = float(mask_a[:, i].mean()), float(mask_b[:, i].mean())
        agreement = float((mask_a[:, i] == mask_b[:, i]).mean())
        stats = _stats(delta)
        result[name] = {**stats, "reference_coverage": before, "candidate_coverage": after,
                        "mask_agreement": agreement, "p95_limit": limit,
                        "passes": (stats["p95"] is not None and stats["p95"] <= limit
                                   and abs(before - after) <= MAX_COVERAGE_DELTA + 1e-12 and agreement >= MIN_MATCH)}
    return result


def _joint_stats(a, b, masks_a, masks_b, width, height):
    mask_a, mask_b = masks_a["valid_landmark"], masks_b["valid_landmark"]
    diagonal = np.hypot(width, height)
    result = {}
    for joint in MAJOR_JOINTS:
        use = mask_a[:, joint] & mask_b[:, joint]
        delta = (a[use, joint, :2] - b[use, joint, :2]) * [width, height]
        values = _stats(np.linalg.norm(delta, axis=-1) / diagonal)
        scores = {}
        for i, name in enumerate(("visibility", "presence"), start=3):
            x, y = a[:, joint, i], b[:, joint, i]
            valid_x = np.isfinite(x)
            valid_y = np.isfinite(y)
            paired = valid_x & valid_y
            scores[name] = {**_stats(np.abs(x[paired] - y[paired])),
                            "reference_available": int(valid_x.sum()), "candidate_available": int(valid_y.sum()),
                            "reference_missing_in_candidate": int((valid_x & ~valid_y).sum())}
        static_agreement = float((mask_a[:, joint] == mask_b[:, joint]).mean())
        xy_agreement = float((masks_a["valid_temporal_pair_xy"][:, joint] == masks_b["valid_temporal_pair_xy"][:, joint]).mean())
        result[str(joint)] = {"xy_diagonals": values, "static_mask_agreement": static_agreement, "temporal_xy_mask_agreement": xy_agreement,
                              "scores": scores, "passes": (
                                  values["p95"] is not None and values["p95"] <= MAX_XY_P95_DIAGONALS
                                  and static_agreement >= MIN_MATCH and xy_agreement >= MIN_MATCH
                                  and all(score["reference_missing_in_candidate"] == 0 for score in scores.values()))}
    return result


def compare_records(reference, candidate, fixture, predictor, *, pose_hash):
    """Compara os mesmos frames e calcula a mesma representação usada pelo RA-03."""
    a, timing_a = validate_record(reference)
    b, timing_b = validate_record(candidate)
    ha, hb = reference["header"], candidate["header"]
    if (ha["runtime"]["kind"] != "python" or ha["runtime"]["sdk_version"] != "1.2.3"
            or any(h["runtime"]["delegate"] != "CPU" or h["pose_model_sha256"] != pose_hash for h in (ha, hb))
            or ha["source_sha256"] != fixture["video_sha256"] or hb["source_sha256"] != ha["source_sha256"]
            or (ha["width"], ha["height"]) != (hb["width"], hb["height"])):
        raise ValueError("Identidade de origem, geometria ou configuração da comparação divergente.")
    width, height = ha["width"], ha["height"]
    start, end = fixture["source_frames"]
    if not timing_a["eligible"] or len(a["frame_index"]) != end - start + 1:
        raise ValueError("Referência não cobre o recorte autorizado a 30 FPS.")
    report = {"protocol": ha["protocol"], "fixture": fixture, "runtimes": [ha["runtime"], hb["runtime"]],
              "width": width, "height": height, "pose_model_sha256": pose_hash,
              "kind": "python_control" if hb["runtime"]["kind"] == "python" else "web_candidate",
              "reference_timing": timing_a, "candidate_timing": timing_b, "pair_passes": False}
    if not timing_b["eligible"]:
        return report
    if (not np.array_equal(a["frame_index"], b["frame_index"])
            or not np.allclose(a["timestamp_msec_raw"], b["timestamp_msec_raw"], rtol=0, atol=1e-6)):
        raise ValueError("Quadros/timestamps não correspondem entre os registros.")
    for left, right in zip(reference["samples"], candidate["samples"], strict=True):
        if not left.get("rgb_sha256") or left["rgb_sha256"] != right.get("rgb_sha256"):
            raise ValueError(f"RGB não comprovado no frame {left['frame_index']}.")

    mask_a, fa, wa, names = _derive(a, width, height)
    mask_b, fb, wb, _ = _derive(b, width, height)
    joint_report = _joint_stats(a["landmarks"], b["landmarks"], mask_a, mask_b, width, height)
    frame_stats = _feature_stats(FEATURE_NAMES, fa["values"], fb["values"], fa["valid"], fb["valid"], FEATURE_P95_LIMITS)
    eligible_a = np.array([not reasons for _, reasons in wa], dtype=bool)
    eligible_b = np.array([not reasons for _, reasons in wb], dtype=bool)
    window_a = np.array([row["values"] for row, _ in wa]).reshape(-1, len(names))
    window_b = np.array([row["values"] for row, _ in wb]).reshape(-1, len(names))
    common = eligible_a & eligible_b
    predicted_a = predictor.predict(window_a[eligible_a], feature_names=names).tolist() if eligible_a.any() else []
    predicted_b = predictor.predict(window_b[eligible_b], feature_names=names).tolist() if eligible_b.any() else []
    labels_a = dict(zip(np.flatnonzero(eligible_a), predicted_a, strict=True))
    labels_b = dict(zip(np.flatnonzero(eligible_b), predicted_b, strict=True))
    agreement = float(np.mean([labels_a[i] == labels_b[i] for i in np.flatnonzero(common)])) if common.any() else None
    windows_stats = {}
    for i, (name, limit) in enumerate(zip(names, np.repeat(FEATURE_P95_LIMITS, len(AGGREGATIONS)).tolist(), strict=True)):
        values = _stats(np.abs(window_a[common, i] - window_b[common, i]))
        windows_stats[name] = {**values, "p95_limit": limit, "passes": values["p95"] is not None and values["p95"] <= limit}
    prefix_a = prefix_check(a, width, height, wa)
    prefix_b = prefix_check(b, width, height, wb)
    overlap = float(common.sum() / (eligible_a | eligible_b).sum()) if (eligible_a | eligible_b).any() else None
    detection_agreement = float((a["pose_detected"] == b["pose_detected"]).mean())
    report.update(
        frames=len(a["frame_index"]), detection_agreement=detection_agreement,
        joints=joint_report, frame_features=frame_stats, window_features=windows_stats,
        window_eligibility_overlap=overlap, prediction_agreement=agreement, common_eligible=int(common.sum()),
        reference_prefix=prefix_a, candidate_prefix=prefix_b,
        windows=[{"frame_start": row["frame_start"], "frame_end": row["frame_end"],
                  "reference_reasons": reasons, "candidate_reasons": wb[i][1],
                  "reference_valid_counts": row["valid_count"].tolist(),
                  "candidate_valid_counts": wb[i][0]["valid_count"].tolist(),
                  "reference_prediction": labels_a.get(i), "candidate_prediction": labels_b.get(i)}
                 for i, (row, reasons) in enumerate(wa)])
    report["pair_passes"] = bool(overlap is not None and overlap >= .90 and agreement >= MIN_MATCH
                                 and detection_agreement >= MIN_MATCH and not prefix_a["changed"] and not prefix_b["changed"]
                                 and all(item["passes"] for collection in (joint_report, frame_stats, windows_stats)
                                         for item in collection.values()))
    return report
