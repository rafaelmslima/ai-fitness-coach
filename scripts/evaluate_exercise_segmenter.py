"""Replay offline da segmentação por probabilidade, com medição após o congelamento."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import ctypes
from dataclasses import asdict, dataclass
from itertools import product
import json
import math
import os
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import joblib
import numpy as np
from scipy.optimize import linear_sum_assignment

from scripts import evaluate_exercise_gate as gate
from scripts.extract_full_workouts import CALIBRATION, FPS, MEASUREMENT, OUTPUT, fingerprint, guard
from src.data.supervised_processing import motion_review
from src.features.extraction import aggregate_windows, compute_frame_features
from src.live import engine, session
from src.live.rest_detector import load_config, motion_score
from src.models.video_engine import classify_pose_arrays
from src.pose.quality import landmark_masks, temporal_analysis

RUN = OUTPUT / "segmenter_v1"
SCRIPT = "scripts/evaluate_exercise_segmenter.py"
METHODS = ("F0", "D", "S", "S+D", "Segmentos")
STRIDE = 15
MIN_LENGTH = int(session.MIN_SET_SECONDS * FPS)
MAX_LENGTH = int(session.MAX_SET_MS * FPS / 1000)
REST_STATES = ("exercicio", "parado", "em_movimento", "sem_observacao")
CODE = (*gate.PIPELINE_FILES, SCRIPT)


@dataclass(frozen=True)
class Params:
    smooth: int
    on: float
    off: float
    on_steps: int
    off_steps: int


GRID = tuple(Params(*p) for p in product((1, 3), (.50, .65, .80), (.30, .45), (1, 2), (1, 2)))


@dataclass(frozen=True)
class Interval:
    start: int
    stop: int
    shown: int


@dataclass
class Timed(gate.Candidate):
    shown: int


def folder(root):
    path = root / RUN
    if path.resolve() != path:
        raise ValueError("Destino experimental redirecionado.")
    return path


def verified_gate(root):
    paths = [root / OUTPUT / name for name in ("gate_v1.json", "gate_v1.joblib")]
    if any(p.resolve() != p for p in paths):
        raise ValueError("Gate anterior redirecionado.")
    manifest = json.loads(paths[0].read_bytes())
    if (fingerprint(paths[1]) != manifest["model_sha256"]
            or fingerprint(gate.DEFAULT_MODEL / "random_forest.joblib") != manifest["frozen_rf_sha256"]
            or tuple(manifest["calibration_workouts"]) != CALIBRATION
            or tuple(manifest["measurement_workouts"]) != MEASUREMENT):
        raise ValueError("A origem do gate anterior diverge do manifesto.")
    return manifest, paths[1]


def hashes():
    return {name: fingerprint(REPO / name) for name in CODE}


def frozen(root):
    path = folder(root) / "parameters.json"
    if not path.is_file() or path.resolve() != path:
        raise ValueError("A medição exige parâmetros de calibração congelados.")
    form = json.loads(path.read_bytes())
    manifest, _ = verified_gate(root)
    if (tuple(form["calibration"]) != CALIBRATION or tuple(form["measurement"]) != MEASUREMENT
            or form["pipeline_sha256"] != hashes() or form["gate_sha256"] != manifest["model_sha256"]
            or form["rf_sha256"] != manifest["frozen_rf_sha256"] or form["tau_d"] != manifest["tau"]
            or form["rest_threshold"] != load_config().threshold
            or form["step_frames"] != STRIDE or Params(**form["winner"]) not in GRID):
        raise ValueError("O congelamento anterior diverge do pipeline atual.")
    if set(form["folds"]) != set(CALIBRATION):
        raise ValueError("O congelamento exige as cinco dobras de calibração.")
    for held, item in form["folds"].items():
        model = folder(root) / item["file"]
        expected = [name for name in CALIBRATION if name != held]
        if (item["train_workouts"] != expected or model.parent != folder(root)
                or model.resolve() != model or fingerprint(model) != item["sha256"]):
            raise ValueError("Um gate fora da dobra diverge do recibo.")
    return form


def load_phase(root, phase, workout):
    guard((workout,))
    allowed = {"calibration": CALIBRATION, "measurement": MEASUREMENT}[phase]
    if workout not in allowed:
        raise PermissionError(f"{workout} está fora da fase {phase}.")
    if phase == "measurement":
        frozen(root)
    return gate.load_workout(root, workout)


class TraceReplay(gate.Replay):
    def __init__(self, *args):
        super().__init__(*args)
        self.shown = None

    def _advance(self, t):
        before = self._state
        super()._advance(t)
        if before != "active" and self._state == "active":
            self.shown = round(t * FPS / 1000)

    def _close_set(self, end_t):
        n = len(self.candidates)
        super()._close_set(end_t)
        if len(self.candidates) > n:
            self.candidates[-1] = Timed(**vars(self.candidates[-1]), shown=self.shown)


def baseline(arrays, labels, shape, predictor, rest):
    n = len(arrays["pose_detected"])
    with patch.object(gate, "Replay", TraceReplay):
        continuous = gate.replay(arrays, gate.Span(0, n), shape, predictor, rest)
        segmented = [c for span in gate.full_spans(labels, n)
                     for c in gate.replay(arrays, span, shape, predictor, rest)]
    return continuous, segmented


def window_features(selected, shape):
    """Pipeline de build_features sem montar o relatório descritivo por articulação."""
    masks = landmark_masks(selected["landmarks"], selected["pose_detected"])
    motion = temporal_analysis(selected, *shape)
    static = masks["valid_landmark"]
    temporal_xy = np.zeros_like(static)
    temporal_xy[1:] = static[:-1] & static[1:]
    temporal_xy &= motion["observed_pair"] & ~motion["candidate_jump_xy"]
    index, times = selected["frame_index"], motion["time_ms"]
    computed = compute_frame_features(selected["landmarks"][..., :2], static, temporal_xy, index, times, *shape)
    row, = aggregate_windows(computed["values"], computed["valid"], index, times, FPS, FPS, .8)["rows"]
    table = {k: np.asarray([row[k]]) for k in ("values", "frame_start", "frame_end")}
    mark, = motion_review(selected, {"valid_temporal_pair_xy": temporal_xy}, times,
                          computed["normalization"], *shape, table)["windows"]
    return row, mark


def rolling(arrays, shape, rest):
    """Cada janela termina no último quadro disponível, com a mesma elegibilidade do RF."""
    ends, features, stationary, observed = [], [], [], []
    for start in range(0, len(arrays["pose_detected"]) - FPS + 1, STRIDE):
        stop = start + FPS
        selected = {k: v[start:stop] for k, v in arrays.items()}
        motion = motion_score(selected["landmarks"], *shape, rest)
        still = motion is not None and motion < rest.threshold
        values = np.full(36, np.nan)
        if motion is not None and not still:
            times = selected["timestamp_msec_raw"]
            selected.update(frame_index=np.arange(FPS), timestamp_ms=np.rint(times-times[0]).astype(np.int64))
            selected["landmarks"] = selected["landmarks"].astype(float)
            selected["world_landmarks"] = selected["world_landmarks"].astype(float)
            row, mark = window_features(selected, shape)
            if row["valid"].all() and not mark["reasons"] and np.isfinite(row["values"]).all():
                values = row["values"]
        ends.append(stop - 1)
        features.append(values)
        stationary.append(still)
        observed.append(motion is not None)
    return {"ends": np.asarray(ends), "features": np.asarray(features),
            "stationary": np.asarray(stationary), "observed": np.asarray(observed)}


def analyze_interval(arrays, shape, predictor, start, stop):
    observed = []

    def capture(*args, **kwargs):
        classification = classify_pose_arrays(*args, **kwargs)
        observed.append(classification)
        return classification

    sl = slice(start, stop)
    poses = list(zip(arrays["pose_detected"][sl], arrays["landmarks"][sl], arrays["world_landmarks"][sl]))
    with patch.object(engine, "classify_pose_arrays", capture):
        measured = engine.analyze_pose_sequence(arrays["timestamp_msec_raw"][sl], poses, *shape, predictor)
    if measured.exercise is None:
        return None
    classification, = observed
    X = np.asarray([w["features"] for w in classification.windows if w["eligible"]], dtype=float)
    return gate.Candidate(start, stop, measured.exercise, measured.repetitions, dict(classification.votes), X)


def prepare(root, phase, workout, params=None):
    start = perf_counter()
    arrays, shape, labels, _ = load_phase(root, phase, workout)
    predictor = gate.load_classifier(gate.DEFAULT_MODEL)
    rest = load_config()
    n = len(arrays["pose_detected"])
    track = rolling(arrays, shape, rest)
    continuous, segmented = baseline(arrays, labels, shape, predictor, rest)
    row = {"workout": workout, "labels": labels, "n": n, "track": track, "continuous": continuous,
           "segmented": segmented}
    if phase == "calibration":
        row["training"] = [x for span in gate.full_spans(labels, n)
                           for x in gate.training_windows(arrays, span, shape, predictor, rest)]
    else:
        _, path = verified_gate(root)
        model = joblib.load(path)
        row["probability"] = probabilities(model, track["features"])
        intervals, states = segment(track, row["probability"], n, params)
        computed = {(x.start, x.stop): analyze_interval(arrays, shape, predictor, x.start, x.stop)
                    for x in intervals}
        row["s"] = attach(intervals, computed)
        row["states"] = states
    row["seconds"] = perf_counter() - start
    print(f"{phase} {workout}: {len(track['ends'])} janelas, {len(continuous)} F0, {row['seconds']:.1f} s.", flush=True)
    return row


def probabilities(model, X):
    valid = np.isfinite(X).all(axis=1)
    out = np.zeros(len(X))
    if valid.any():
        out[valid] = model.predict_proba(X[valid])[:, list(model.classes_).index(1)]
    return out


def segment(track, probability, frames, params):
    """Histerese causal. Os limites retrospectivos não antecipam a emissão para a tela."""
    ends = track["ends"]
    still = track["stationary"]
    seen = track["observed"]
    samples = zip(ends, probability, still, seen, strict=True)
    spans = []
    state_frames = dict.fromkeys(REST_STATES, 0)
    state_frames["sem_observacao"] = int(ends[0]) if len(ends) else frames
    active = False
    pending = 0
    first = confirmed = boundary = 0
    ema = 0.0
    alpha = 2 / (params.smooth + 1)

    def close(start, stop, shown):
        for left in range(start, stop, MAX_LENGTH):
            right = min(stop, left + MAX_LENGTH)
            if right - left >= MIN_LENGTH:
                spans.append(Interval(left, right, shown))

    for i, (end, p, stopped, observed) in enumerate(samples):
        end = int(end)
        center = end - (FPS - 1) // 2
        next_end = int(ends[i+1]) if i+1 < len(ends) else frames
        if stopped:
            if active:
                close(first, center, confirmed)
            active, pending, ema = False, 0, 0.0
        else:
            ema = alpha * p + (1 - alpha) * ema
            transits = ema < params.off if active else ema >= params.on
            if transits:
                if not pending:
                    boundary = center
                pending += 1
                if active and pending >= params.off_steps:
                    close(first, boundary, confirmed)
                    active, pending = False, 0
                elif not active and pending >= params.on_steps:
                    active, pending = True, 0
                    first, confirmed = boundary, end
            else:
                pending = 0
        state = "exercicio" if active else "parado" if stopped else "em_movimento" if observed else "sem_observacao"
        state_frames[state] += next_end - end
    if active:
        close(first, frames, confirmed)
    assert sum(state_frames.values()) == frames
    return spans, state_frames


def attach(intervals, computed):
    return [Timed(**vars(res), shown=interval.shown) for interval in intervals
            if (res := computed[interval.start, interval.stop]) is not None]


def analyze_batch(root, workout, intervals):
    arrays, shape, _, _ = load_phase(root, "calibration", workout)
    predictor = gate.load_classifier(gate.DEFAULT_MODEL)
    return workout, {(start, stop): analyze_interval(arrays, shape, predictor, start, stop)
                     for start, stop in intervals}


def overlap_matrix(candidates, labels):
    a0 = np.asarray([x.start for x in candidates], dtype=int)
    a1 = np.asarray([x.stop for x in candidates], dtype=int)
    b0 = np.asarray([y.start for y in labels], dtype=int)
    b1 = np.asarray([y.stop for y in labels], dtype=int)
    overlap = np.maximum(0, np.minimum(a1[:, None], b1) - np.maximum(a0[:, None], b0))
    return overlap, a1 - a0, b1 - b0


def matching(overlap, eligible):
    """Maximiza primeiro a cardinalidade e depois a interseção total em quadros."""
    if not eligible.any():
        return {}
    base = int(overlap.sum()) + 1
    row, col = linear_sum_assignment(np.where(eligible, base + overlap, 0), maximize=True)
    return {int(i): int(j) for i, j in zip(row, col, strict=True) if eligible[i, j]}


def breakdown(candidates, labels):
    overlap, a_len, b_len = overlap_matrix(candidates, labels)
    product = np.asarray([x.exercise in gate.CLASSES for x in labels], dtype=bool)
    by_candidate = (overlap > 0) & (2*overlap >= a_len[:, None])
    by_label = (overlap > 0) & (2*overlap >= b_len[None, :])
    joined = int(np.count_nonzero(by_label.sum(axis=1) >= 2))
    split = int(np.count_nonzero(by_candidate[:, product].sum(axis=0) >= 2))
    totals = {"listed": len(candidates), "total": int(product.sum()), "joined": joined, "split": split}
    output = {}
    for name, qualifies in (("i", by_candidate), ("ii", by_label)):
        own = matching(overlap, qualifies & product[None, :])
        records = []
        for i, j in own.items():
            c, label = candidates[i], labels[j]
            correct = c.exercise == label.exercise
            records.append({"label": [label.start, label.stop], "candidate": [c.start, c.stop],
                            "correct": correct, "start_error": (c.start-label.start)/FPS,
                            "stop_error": (c.stop-label.stop)/FPS,
                            "delay": (c.shown-label.start)/FPS if c.shown is not None else None,
                            "count_error": abs(c.repetitions-label.reps) if correct and c.repetitions is not None else None})
        false_other, false_gap, duplicate = 0, 0, 0
        for i, line in enumerate(qualifies):
            if i in own:
                continue
            if (line & product).any():
                duplicate += 1
            elif (line & ~product).any():
                false_other += 1
            else:
                false_gap += 1
        output[name] = {**totals, "false_other": false_other, "false_gap": false_gap, "duplicate": duplicate,
                        "records": records}
    return output


def keep_gate(model, candidates, tau):
    return [c for c in candidates if (fraction := gate.score(model, c)) is not None and fraction >= tau]


def grid_rank(params, rows, resolved):
    correct = matches = false = joined = 0
    for workout, labels, intervals in rows:
        seen = attach(intervals, resolved[workout])
        score = breakdown(seen, labels)["ii"]
        matches += len(score["records"])
        correct += sum(r["correct"] for r in score["records"])
        false += score["false_other"] + score["false_gap"]
        joined += score["joined"]
    utility = correct - .25 * false - .5 * joined
    return {"params": asdict(params), "utility": utility, "correct": correct, "matched": matches,
            "false": false, "joined": joined}


def memory_free():
    if os.name != "nt":
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    class Memory(ctypes.Structure):
        _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
            (key, ctypes.c_uint64) for key in ("total", "free", "swap", "free_swap", "virtual", "free_virtual", "extended")
        ]
    info = Memory()
    info.length = ctypes.sizeof(info)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
        raise OSError("Windows não informou a RAM disponível.")
    return info.free


def worker_count(limit, per_worker, tasks):
    return max(1, min(limit, tasks, int((memory_free()-2*1024**3)//(per_worker*1024**2))))


def distribution(samples):
    return {"n": len(samples), "median": float(np.median(samples)) if samples else None,
            "p90": float(np.quantile(samples, .9)) if samples else None}


def count_metrics(records):
    observed = [r["count_error"] for r in records if r["count_error"] is not None]
    return {"exact": observed.count(0), "numeric": len(observed), "unavailable": len(records)-len(observed),
            "mae": float(np.mean(observed)) if observed else None}


def summarize(groups):
    totals = {k: sum(row[k] for row in groups) for k in
              ("listed", "total", "joined", "split", "false_other", "false_gap", "duplicate")}
    records = [rec for group in groups for rec in group["records"]]
    correct = [r for r in records if r["correct"]]
    near = [r for r in correct if max(abs(r["start_error"]), abs(r["stop_error"])) <= 1]
    far = [r for r in correct if max(abs(r["start_error"]), abs(r["stop_error"])) > 1]
    return {**totals, "matched": len(records), "correct": len(correct), "false": totals["false_other"]+totals["false_gap"],
            "precision": len(correct)/totals["listed"] if totals["listed"] else None,
            "start_abs_seconds": distribution([abs(r["start_error"]) for r in records]),
            "stop_abs_seconds": distribution([abs(r["stop_error"]) for r in records]),
            "delay_seconds": distribution([r["delay"] for r in records if r["delay"] is not None]),
            "count": count_metrics(correct), "count_boundaries_within_1s": count_metrics(near),
            "count_boundaries_over_1s": count_metrics(far)}


def evaluate(rows, candidates, model_for, tau):
    intermediates, output, combined = {}, {}, Counter()
    for row in rows:
        name = row["workout"]
        model = model_for[name]
        s = candidates[name]
        sets = {"F0": row["continuous"], "D": keep_gate(model, row["continuous"], tau), "S": s,
                "S+D": keep_gate(model, s, tau), "Segmentos": row["segmented"]}
        raw = {method: breakdown(sets[method], row["labels"]) for method in METHODS}
        intermediates[name] = raw
        combined.update(row["states"])
        output[name] = {"video_seconds": row["n"]/FPS, "rolling_windows": len(row["track"]["ends"]),
                        "eligible_windows": int(np.isfinite(row["track"]["features"]).all(axis=1).sum()),
                        "runtime_seconds": row["seconds"], "state_frames": row["states"],
                        "methods": {m: {k: summarize([raw[m][k]]) for k in ("i", "ii")} for m in METHODS}}
    total = {m: {k: summarize([d[m][k] for d in intermediates.values()]) for k in ("i", "ii")} for m in METHODS}
    return {"workouts": output, "total": total, "state_frames": dict(combined)}


def calibration(root, limit):
    start = perf_counter()
    out = folder(root)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise FileExistsError("O destino da calibração precisa estar vazio.")
    manifest, _ = verified_gate(root)
    workers = worker_count(limit, 330, len(CALIBRATION))
    print(f"Calibração: {workers} processos por treino.", flush=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(prepare, [root]*len(CALIBRATION), ["calibration"]*len(CALIBRATION), CALIBRATION))
    models, receipts = {}, {}
    for name in CALIBRATION:
        train = [row for row in rows if row["workout"] != name]
        models[name], info = gate.train(train)
        path = out / f"loo_{name}.joblib"
        with path.open("xb") as stream:
            joblib.dump(models[name], stream)
        receipts[name] = {"file": path.name, "sha256": fingerprint(path),
                          "train_workouts": [row["workout"] for row in train], "training_windows": info}

    schedules, unique = [], {name: set() for name in CALIBRATION}
    for row in rows:
        row["probability"] = probabilities(models[row["workout"]], row["track"]["features"])
    for params in GRID:
        plan = []
        for row in rows:
            name = row["workout"]
            intervals, _ = segment(row["track"], row["probability"], row["n"], params)
            unique[name].update((x.start, x.stop) for x in intervals)
            plan.append((name, row["labels"], intervals))
        schedules.append(plan)
    batches = []
    for name, intervals in unique.items():
        queue = sorted(intervals)
        stride = max(1, math.ceil(len(queue)/3))
        batches.extend((name, queue[k:k+stride]) for k in range(0, len(queue), stride))
    resolved = {name: {} for name in CALIBRATION}
    workers_intervals = worker_count(limit, 340, len(batches))
    print(f"Grade: {len(GRID)} pontos e {sum(map(len, unique.values()))} intervalos distintos. "
          f"{workers_intervals} processos para rodar o motor.", flush=True)
    with ProcessPoolExecutor(max_workers=workers_intervals) as pool:
        for name, cases in pool.map(analyze_batch, [root]*len(batches), (n for n, _ in batches), (b for _, b in batches)):
            resolved[name].update(cases)
    # Os votos não mudam durante o ranking. Cada ponto recebe apenas suas candidatas.
    ranking = [{name: {(x.start, x.stop): resolved[name][x.start, x.stop] for x in intervals}
                for name, _, intervals in plan} for plan in schedules]
    workers_grid = worker_count(limit, 185, len(GRID))
    with ProcessPoolExecutor(max_workers=workers_grid) as pool:
        scores = list(pool.map(grid_rank, GRID, schedules, ranking))
    ordered = sorted(scores, key=lambda p: (p["utility"], p["correct"], p["matched"],
                     -p["false"], -p["joined"]), reverse=True)
    winner = Params(**ordered[0]["params"])
    final = {}
    for row in rows:
        name = row["workout"]
        intervals, row["states"] = segment(row["track"], row["probability"], row["n"], winner)
        final[name] = attach(intervals, resolved[name])
    result = evaluate(rows, final, models, manifest["tau"])
    settings = {"calibration": list(CALIBRATION), "measurement": list(MEASUREMENT), "step_frames": STRIDE,
                "winner": asdict(winner), "gate_sha256": manifest["model_sha256"], "rf_sha256": manifest["frozen_rf_sha256"],
                "tau_d": manifest["tau"], "rest_threshold": load_config().threshold, "pipeline_sha256": hashes(),
                "folds": receipts, "seconds": perf_counter()-start,
                "workers": {"workouts": workers, "intervals": workers_intervals, "grid": workers_grid},
                "selection": "correct_ii - 0.25*false_ii - 0.5*joined; maximize matched after correct on ties",
                "grid": ordered, "calibration_reference": result}
    gate.json_out(out / "parameters.json", settings)
    print(f"Parâmetros congelados: {ordered[0]}.", flush=True)


def decision(total):
    f0, d, s = (total[key]["ii"] for key in ("F0", "D", "S"))
    limits = {"more_correct_than_F0_and_D": s["correct"] > max(f0["correct"], d["correct"]),
              "false_at_most_D": s["false"] <= d["false"], "joined_at_most_F0": s["joined"] <= f0["joined"]}
    return {"recommend_S": all(limits.values()), **limits,
            "delta_correct_vs_F0": s["correct"]-f0["correct"], "delta_correct_vs_D": s["correct"]-d["correct"]}


def measurement(root, limit):
    start = perf_counter()
    params = frozen(root)
    out = folder(root)
    report = REPO / "docs/reports/exercise_segmenter_v1.md"
    if (out / "results.json").exists() or report.exists():
        raise FileExistsError("Resultados anteriores preservados.")
    _, path = verified_gate(root)
    workers = worker_count(limit, 330, len(MEASUREMENT))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(prepare, [root]*len(MEASUREMENT), ["measurement"]*len(MEASUREMENT),
                             MEASUREMENT, [Params(**params["winner"])]*len(MEASUREMENT)))
    model = joblib.load(path)
    measured = evaluate(rows, {r["workout"]: r["s"] for r in rows},
                        dict.fromkeys(MEASUREMENT, model), params["tau_d"])
    result = {"frozen_parameters_sha256": fingerprint(out / "parameters.json"), "parameters": params["winner"],
              "step_frames": STRIDE, "tau_d": params["tau_d"], "rest_threshold": params["rest_threshold"],
              "grid": params["grid"], "selection": params["selection"], "calibration": params["calibration_reference"],
              "measurement": measured, "decision": decision(measured["total"]),
              "timing_seconds": {"calibration": params["seconds"], "measurement": perf_counter()-start},
              "workers": {**params["workers"], "measurement": workers}}
    gate.json_out(out / "results.json", result)
    with report.open("x", encoding="utf-8") as stream:
        stream.write(render(json.loads((out / "results.json").read_bytes())))


def number(value, digits=2):
    return "n/d" if value is None else f"{value:.{digits}f}".replace(".", ",")


def percent(value):
    return "n/d" if value is None else number(100*value, 1) + "%"


def comparison_table(methods):
    yield "| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |"
    yield "|---|---:|---:|---:|---:|---:|---:|---:|---:|"
    for name, metrics in methods.items():
        x, y = metrics["i"], metrics["ii"]
        yield (f"| {name} | {x['matched']}/{x['total']} | {y['matched']}/{y['total']} | {y['correct']} | "
               f"{y['joined']} | {y['split']} | {y['false']} | {percent(y['precision'])} | "
               f"{number(y['delay_seconds']['median'])} s |")


def detail_table(methods):
    yield ("| Método | Critério | Corretas | Outros | Intervalo | Duplicadas | Precisão | Início abs. med./P90 (s) | "
           "Fim abs. med./P90 (s) | Atraso med./P90 (s) | Contagens exatas / numéricas | MAE | n/d |")
    yield "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    for name, item in methods.items():
        for criterion, m in item.items():
            boundaries = [" / ".join(number(m[k][q]) for q in ("median", "p90"))
                          for k in ("start_abs_seconds", "stop_abs_seconds", "delay_seconds")]
            c = m["count"]
            yield (f"| {name} | {criterion} | {m['correct']} | {m['false_other']} | {m['false_gap']} | {m['duplicate']} | "
                   f"{percent(m['precision'])} | {' | '.join(boundaries)} | {c['exact']}/{c['numeric']} | "
                   f"{number(c['mae'])} | {c['unavailable']} |")


def render(result):
    p, decision_row = result["parameters"], result["decision"]
    total = result["measurement"]["total"]
    measured_s, measured_d = total["S"]["ii"], total["D"]["ii"]
    measured_f0 = total["F0"]["ii"]
    reference = total["Segmentos"]["i"]
    winner = result["grid"][0]
    lines = [
        "# Segmentador exercício × repouso no Treino ao vivo", "",
        "O detector atual mede movimento. Caminhar entre séries mantém a sessão em estado ativo",
        "e pode juntar exercícios, deslocamento e manipulação de peso na mesma candidata.", "",
        "```text",
        "Tempo          ├──── série A ────┼─ caminhada ─┼──── série B ────┤",
        "F0             ├────────────────── trecho ativo ────────────────┤",
        "Meta de S      ├──── exercício ──┤   repouso   ├──── exercício ──┤",
        "```", "",
        "## Resultado principal · w17 e w12", "",
        *comparison_table(total), "",
        f"O replay por segmentos anotados recuperou {reference['matched']}/{reference['total']} no critério (i). "
        "Ele recebe os limites dos rótulos como ponto de partida e serve de referência de teto.", "",
        "Os falsos e a precisão da tabela usam o critério (ii). Atraso mede a primeira confirmação",
        "de estado ativo em relação ao início rotulado. Valores negativos indicam estado ativo antecipado,",
        "inclusive quando a sessão já estava ativa por um trecho anterior. O atraso mede tempo de vídeo",
        "e estado de exercício. A classificação do nome na tela e a latência de rede estão fora desse cálculo.", "",
        "## Como funciona", "",
        "S usa janelas causais de 1 s com passo de 0,5 s. Os 36 atributos e a elegibilidade vêm do",
        "mesmo pós-pose do RF. Janela sem atributos válidos recebe probabilidade zero. Janela",
        f"com movimento abaixo de {number(result['rest_threshold'], 5)} entra diretamente em repouso parado,",
        "fecha o trecho no centro da primeira janela parada e zera a suavização.", "",
        "A média exponencial usa α = 2/(N+1). O estado entra após uma sequência acima de τ_on,",
        "e sai após uma sequência abaixo de τ_off. A borda retrospectiva fica no centro da primeira janela",
        "da sequência. A confirmação só ocorre após receber a última janela. Os trechos seguem para",
        "o RF e o contador do ao vivo, com mínimo de 2 s, classe obrigatória e corte em 120 s.", "",
        f"**Parâmetros congelados.** N = {p['smooth']}, τ_on = {number(p['on'])}, τ_off = {number(p['off'])}, "
        f"T_on = {number(p['on_steps']*STRIDE/FPS, 1)} s e T_off = {number(p['off_steps']*STRIDE/FPS, 1)} s.",
        f"D usa a fração de classes positivas no trecho com τ = {number(result['tau_d'], 6)}.", "",
        "A calibração treinou cinco regressões logísticas padronizadas e balanceadas, cada uma em",
        "quatro treinos. O quinto treino recebe probabilidades fora da dobra. Em w17 e w12, o",
        "segmentador e D usaram o gate_v1 congelado.", "",
        "A grade cruzou N de 1 ou 3, τ_on de 0,50, 0,65 ou 0,80, τ_off de 0,30 ou 0,45 e",
        "T_on e T_off de 0,5 ou 1 s. Os 48 pontos foram comparados após a análise real dos trechos.",
        "A utilidade foi corretas (ii) − 0,25 × falsas (ii) − 0,5 × juntadas. Empates preferiram",
        "mais corretas, mais encontradas, menos falsas, menos juntadas e, por fim, a ordem da grade.",
        f"O melhor ponto obteve utilidade {number(winner['utility'])} com {winner['correct']} corretas, "
        f"{winner['false']} falsas e {winner['joined']} juntadas na calibração.", "",
        "## Como ler as métricas", "",
        "(i) exige pelo menos metade da candidata dentro do rótulo. (ii) exige cobertura de pelo menos",
        "metade do rótulo pela candidata. O casamento maximiza o número de pares com rótulos do produto",
        "e depois a interseção total. Candidatas excedentes com vínculo ao produto são duplicadas.",
        "As demais são falsas de outro exercício se atingirem o critério naquele rótulo, ou de intervalo",
        "quando ficam sem vínculo. Precisão divide as classes corretas pela lista inteira.", "",
        "Uma juntada cobre pelo menos metade de dois rótulos de qualquer exercício. Uma partida",
        "é um rótulo do produto com pelo menos duas candidatas que satisfaçam (i). O erro de borda",
        "é absoluto. Contagem usa os pares de exercício correto e MAE só nas contagens numéricas.", "",
        "## Estados estimados no tempo de vídeo", "",
        "| Parte | Treino | Exercício | Repouso parado | Repouso em movimento | Sem observação |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for part, title in (("measurement", "Medição"), ("calibration", "Calibração OOF")):
        data = result[part]
        states = [("Total", data["state_frames"])] + [(w, row["state_frames"]) for w, row in data["workouts"].items()]
        for name, frames in states:
            rates = [percent(frames[k]/sum(frames.values())) for k in REST_STATES]
            lines.append(f"| {title} | {name} | " + " | ".join(rates) + " |")

    for part, title in (("measurement", "Medição congelada"), ("calibration", "Calibração fora da dobra")):
        data = result[part]
        groups = [("Total", data["total"])] + [(w, row["methods"]) for w, row in data["workouts"].items()]
        lines.extend(["", f"## {title}", ""])
        for name, methods in groups:
            lines.extend([f"### {name}", "", *comparison_table(methods), "", *detail_table(methods), ""])
    lines.extend(["## Contagem e bordas na medição", "",
                  "Os grupos de comparação usam pares corretos pelo critério (ii). Bordas próximas",
                  "significam até 1 s de erro tanto no início quanto no fim. As amostras podem conter",
                  "exercícios diferentes. Leia a diferença de MAE como descritiva.", "",
                  "| Método | Bordas até 1 s | Exatas / numéricas | MAE | n/d |",
                  "|---|---|---:|---:|---:|"])
    for name, methods in total.items():
        for label, key in (("sim", "count_boundaries_within_1s"), ("não", "count_boundaries_over_1s")):
            c = methods["ii"][key]
            lines.append(f"| {name} | {label} | {c['exact']}/{c['numeric']} | {number(c['mae'])} | {c['unavailable']} |")
    recommend = ("A medição sustenta recomendar S pelo critério congelado." if decision_row["recommend_S"] else
                 "A recomendação é manter a segmentação atual. S ficou abaixo do conjunto de critérios de integração.")
    lines.extend([
        "", "## Decisão e limites", "", recommend,
        f"Pelo critério (ii), S teve {measured_s['correct']} corretas, {measured_s['false']} falsas e "
        f"{measured_s['joined']} juntadas. F0 teve {measured_f0['correct']} corretas e {measured_f0['joined']} juntadas. "
        f"D teve {measured_d['correct']} corretas e {measured_d['false']} falsas.", "",
        "A medição tem 15 séries reais. Uma série de diferença é inconclusiva. O MM-Fit traz rótulos",
        "de exercício. Caminhar e pegar peso podem aparecer nos intervalos sem anotação própria.",
        "O replay usa pose de arquivo e fica fora das condições de entrega pela rede do ao vivo.", "",
        f"Calibração em {number(result['timing_seconds']['calibration'], 1)} s e medição em "
        f"{number(result['timing_seconds']['measurement'], 1)} s. Os parâmetros e a grade completa estão no JSON local.", "",
    ])
    return "\n".join(lines)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("calibration", "measurement"))
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 15), default=14)
    args = parser.parse_args()
    root = args.data_root.resolve()
    if args.phase == "calibration":
        calibration(root, args.workers)
    else:
        measurement(root, args.workers)


if __name__ == "__main__":
    main()
