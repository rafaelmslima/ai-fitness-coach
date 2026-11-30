"""Compara dois filtros binários. Treino, validação e abertura única de teste."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
from time import monotonic, perf_counter
from unittest.mock import patch

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import joblib
import numpy as np
from sklearn.metrics import confusion_matrix, roc_auc_score

from scripts import evaluate_exercise_gate as old
from scripts import evaluate_exercise_segmenter as scoring
from scripts.extract_full_workouts import CALIBRATION, MEASUREMENT, FPS, MODEL_SHA256, fingerprint, guard
from src.data.acquisition import utcnow
from src.live import engine, session
from src.live.exercise_gate import DEFAULT_GATE, DEFAULT_SEGMENTER, load_gate, load_segmenter
from src.live.rest_detector import load_config
from src.models import etapa2_experiment as etapa

OUTPUT = Path("data/processed/exercise_gate/gate_v2")
MANIFEST = Path("docs/experiments/gate_v2.json")
AMENDMENT = Path("docs/experiments/gate_v2_evaluation_fix.json")
MODEL_DIR = Path("models/exercise_gate_v2")
MODEL = REPO / MODEL_DIR / "gate_v2.joblib"
HISTORICAL = Path("data/processed/exercise_gate/segmenter_v1/results.json")
MODEL_NAMES = ("v1", "v2")
MAPPING = {"freeze": "train", "validate": "validation", "test": "test"}
VIEWS = ("front", "side", "diagonal")
EXERCISES = ("abs", "back", "bicep_curl", "push_up", "shoulder", "squat", "tricep")
WEIGHTS = "n/(2*n_fonte) por janela no StandardScaler e na regressão; class_weight balanced aplicado pela regressão"
SCRIPT = "scripts/train_gate_v2.py"
CODE = (*old.PIPELINE_FILES, "src/live/exercise_gate.py", "scripts/evaluate_exercise_segmenter.py",
        "src/models/etapa2_experiment.py", "src/models/cnn_experiment.py", SCRIPT)


def read(path):
    return json.loads(path.read_bytes())


def json_write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(body, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def result_folder(root):
    path = root / OUTPUT
    if path.resolve() != path:
        raise PermissionError("Destino de experimento redirecionado.")
    return path


def input_file(root, path, phase):
    relative = Path(path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("A entrada deve estar dentro da raiz local.")
    if any(Path(part).stem.casefold() in {"w13", "w18", "w20"} for part in relative.parts):
        raise PermissionError("Treino MM-Fit reservado.")
    if "test_reserved" in tuple(part.casefold() for part in relative.parts) or relative == etapa.OUT / "test_windows.npz":
        if phase != "test":
            raise PermissionError("Somente a fase test abre o Mendeley reservado.")
        marker = result_folder(root) / "test_started.json"
        if (not marker.is_file() or read(marker).get("manifest_sha256") != fingerprint(REPO / MANIFEST)):
            raise PermissionError("Abertura do Mendeley exige recibo do manifesto congelado.")
        if (REPO / AMENDMENT).is_file() and read(marker).get("evaluation_amendment_sha256") != fingerprint(REPO / AMENDMENT):
            raise PermissionError("Recibo de teste sem a emenda de avaliação commitada.")
    return etapa.readonly_path(root, relative, phase)


def hashes(root, files):
    return {Path(path).as_posix(): fingerprint(root / path) for path in files}


def resources(limit, jobs, per_worker):
    free = etapa.memory_available()
    count = min(limit, len(jobs), max(1, int((free - 2*etapa.GB)//(per_worker*1024**2))))
    print(f"{len(jobs)} tarefas em {count} processo(s), RAM livre inicial {free/etapa.GB:.2f} GiB.", flush=True)
    return count


def work(function, jobs, limit, per_worker):
    count = resources(limit, jobs, per_worker)
    if count == 1:
        return [function(*job) for job in jobs], count
    with ProcessPoolExecutor(max_workers=count) as pool:
        return list(pool.map(function, *zip(*jobs, strict=True), chunksize=1)), count


def video_jobs(root, phase):
    split = read(input_file(root, etapa.SPLIT, phase))
    part = MAPPING[phase]
    selected = [r for r in etapa.csv_read(input_file(root, etapa.INVENTORY, phase)) if r["split"] == part]
    if set(row["subject_id"] for row in selected) != set(split[part]):
        raise ValueError("Pessoas do inventário divergem da divisão por pessoa.")
    if len({row["path"] for row in selected}) != len(selected):
        raise ValueError("Vídeo repetido no inventário.")
    return selected


def load_mendeley(root, phase, row):
    if row["exercise"] not in EXERCISES or row["split"] != MAPPING[phase]:
        raise PermissionError("Vídeo Mendeley fora da fase.")
    folder = etapa.RESERVED / "mendeley" if phase == "test" else etapa.INVENTORY.parent / "landmarks"
    relative = Path(row["path"]).relative_to("Dataset Subject-wise")
    path = input_file(root, folder / relative.with_suffix(".npz"), phase)
    with np.load(path, allow_pickle=False) as data:
        if (str(data["video_path"]) != row["path"] or str(data["source_sha256"]) != row["sha256"]
                or str(data["split"]) != row["split"] or str(data["model_sha256"]) != MODEL_SHA256):
            raise ValueError(f"Proveniência Mendeley divergente em {row['path']}.")
        pts = data["timestamp_msec_raw"]
        index = data["frame_index"]
        dims = int(data["width"]), int(data["height"])
        if not np.array_equal(index, np.arange(len(pts))) or max(dims) != 960:
            raise ValueError(f"Geometria ou quadros divergentes em {row['path']}.")
        arrays = etapa.grid({k: data[k] for k in ("landmarks", "world_landmarks", "pose_detected")}, pts)
    size = len(arrays["frame_index"])
    sl = slice(15, max(15, size-15))
    trimmed = {k: arrays[k][sl] for k in ("landmarks", "world_landmarks", "pose_detected",
               "frame_index", "timestamp_msec_raw", "timestamp_ms")}
    job = etapa.Video("test" if phase == "test" else phase, "mendeley", row["subject_id"],
                      row["path"], path, row["exercise"], row["view"], row["form"])
    windows, details = etapa.segment_windows(job, job.unit, job.label, trimmed, dims)
    X = np.asarray([item[0] for item in windows], dtype=float).reshape(-1, 36)
    return row, [item[6] for item in windows], X, details


def feature_parity(table, reference):
    part = reference["source"] == "mendeley"
    known = {str(w): idx for idx, w in enumerate(reference["window_id"]) if part[idx]}
    positive = np.flatnonzero(table["y"])
    if len(known) != int(part.sum()) or set(table["window_id"][positive]) != known.keys() or len(positive) != len(known):
        raise ValueError("As identidades das janelas positivas divergem da Etapa 2.")
    indices = [known[w] for w in table["window_id"][positive]]
    expected = reference["X"][indices]
    diff = float(np.max(np.abs(table["X"][positive] - expected)))
    if not np.array_equal(table["X"][positive], expected):
        raise ValueError(f"Atributos Mendeley divergem da Etapa 2: máximo {diff}.")
    return {"windows": len(indices), "features": 36, "maximum_absolute_delta": diff, "identical": True}


def mendeley(root, phase, limit):
    start = perf_counter()
    jobs = [(root, phase, row) for row in video_jobs(root, phase)]
    responses, workers = work(load_mendeley, jobs, limit, 190)
    keys = ("subject", "exercise", "view", "form", "video")
    xs, ys, ids, people, exercises, views, forms, videos, info = [], [], [], [], [], [], [], [], []
    for row, windows, X, details in responses:
        n = len(windows)
        subject, exercise, view, form, name = (row[k] for k in ("subject_id", "exercise", "view", "form", "path"))
        y = int(row["project_class"] in etapa.MENDELEY_CLASSES)
        xs.append(X)
        ys.extend([y]*n)
        ids.extend(windows)
        for sink, value in zip((people, exercises, views, forms, videos), (subject, exercise, view, form, name), strict=True):
            sink.extend([value]*n)
        info.append({**dict(zip(keys, (subject, exercise, view, form, name), strict=True)), "y": y, **details})
    table = {"X": np.concatenate(xs), "y": np.asarray(ys, dtype=int), "window_id": np.asarray(ids),
             **{k: np.asarray(v) for k, v in zip(keys, (people, exercises, views, forms, videos), strict=True)}}
    reference_name = {"freeze": "train", "validate": "validate", "test": "test"}[phase]
    reference = input_file(root, etapa.OUT / f"{reference_name}_windows.npz", phase)
    with np.load(reference, allow_pickle=False) as archive:
        proof = feature_parity(table, {k: archive[k] for k in ("source", "window_id", "X")})
    proof["reference_sha256"] = fingerprint(reference)
    print(f"{phase} Mendeley: {len(info)} vídeos, {len(ids)} janelas, paridade exata em {proof['windows']}.", flush=True)
    return table, info, {"parity": proof, "workers": workers, "seconds": perf_counter()-start,
                         "counts": counts(table["y"])}


def counts(y):
    return {"total": len(y), "positive": int(np.sum(y == 1)), "negative": int(np.sum(y == 0))}


class DetectWithoutFinalFilter:
    """A mesma probabilidade da sessão, mantendo candidatas para comparar o fechamento."""
    def __init__(self, gate):
        self.gate = gate

    def probability(self, row):
        return self.gate.probability(row)

    def accepts(self, features):
        return True


def current_replay(arrays, shape, predictor, rest, gate=None, params=None, features_cache=None, usage=None):
    wrapper = DetectWithoutFinalFilter(gate) if gate is not None else None
    original = session.window_features

    def get_features(times, poses, *args):
        if not len(times):
            return original(times, poses, *args)
        key = (times[0], times[-1], len(times))
        if key not in features_cache:
            features_cache[key] = original(times, poses, *args)
        return features_cache[key]

    class CaptureWindows(scoring.TraceReplay):
        def _close_set(self, end):
            before = len(self.candidates)
            super()._close_set(end)
            if len(self.candidates) > before:
                usage.extend((w["timestamp_start_msec"], w["timestamp_end_msec"])
                             for w in self.classification.windows if w["eligible"])

    def create(detector, predictor, rest):
        replay = scoring.TraceReplay if usage is None else CaptureWindows
        return replay(detector, predictor, rest, monotonic, engine.analyze_pose_sequence, None, wrapper, params)

    n = len(arrays["pose_detected"])
    with (patch.object(old, "Replay", create),
          patch.object(session, "window_features", get_features if features_cache is not None else original)):
        return old.replay(arrays, old.Span(0, n), shape, predictor, rest)


def mmfit(root, phase, name):
    guard((name,))
    names = CALIBRATION if phase == "freeze" else MEASUREMENT if phase == "validate" else ()
    if name not in names:
        raise PermissionError(f"Treino MM-Fit fora da fase {phase}: {name}.")
    if phase == "validate":
        verify_frozen(root)
    start = perf_counter()
    arrays, shape, labels, _ = old.load_workout(root, name)
    predictor = old.load_classifier(old.DEFAULT_MODEL)
    rest = load_config()
    windows = [] if phase == "validate" else None
    base = current_replay(arrays, shape, predictor, rest, usage=windows)
    row = {"name": name, "labels": labels, "F0": base, "n": len(arrays["pose_detected"])}
    if phase == "freeze":
        row["training"] = [item for span in old.full_spans(labels, len(arrays["pose_detected"]))
                           for item in old.training_windows(arrays, span, shape, predictor, rest)]
        row["counts"] = counts(np.asarray([y for _, y in row["training"]]))
    else:
        window_labels = []
        for start, stop in windows:
            span = old.Span(round(start*FPS/1000), round(stop*FPS/1000)+1)
            index, _ = old.labeled_span(span, labels)
            window_labels.append(int(index is not None and labels[index].exercise in old.CLASSES))
        row["window_counts"] = counts(np.asarray(window_labels, dtype=int))
        params = load_segmenter()
        gates = {"v1": load_gate(), "v2": load_gate(MODEL)}
        cache = {}
        row["compared"] = {}
        for tag, gate in gates.items():
            found = current_replay(arrays, shape, predictor, rest, gate, params, cache)
            row["compared"][tag] = {"F0": base, "D": [c for c in base if gate.accepts(c.features)],
                                    "S": found, "S+D": [c for c in found if gate.accepts(c.features)]}
    row["seconds"] = perf_counter()-start
    print(f"{phase} {name}: {len(base)} candidatas F0 em {row['seconds']:.1f} s.", flush=True)
    return row


def fit_equal(mm_rows, table):
    mm = [x for workout in mm_rows for x in workout["training"]]
    Xm, ym = np.asarray([x for x, _ in mm]), np.asarray([k for _, k in mm])
    data = (Xm, table["X"])
    X = np.concatenate(data)
    y = np.concatenate((ym, table["y"]))
    if X.shape != (len(y), 36) or set(y) != {0, 1} or min(map(len, data)) == 0:
        raise ValueError("O treino requer 36 atributos e duas fontes.")
    weights = np.concatenate([np.full(len(source), len(y)/(2*len(source))) for source in data])
    model = old.make_pipeline(old.StandardScaler(), old.LogisticRegression(class_weight="balanced", max_iter=3000))
    model.fit(X, y, standardscaler__sample_weight=weights, logisticregression__sample_weight=weights)
    return model, {"mmfit": counts(ym), "mendeley": counts(table["y"]),
                   "each_source_weight_sum_before_class_weighting": len(y)/2}


def oof_threshold(rows, models):
    positives, negatives, per_workout = [], [], {}
    for row in rows:
        hits = {}
        held_neg = []
        for c in row["F0"]:
            fraction = old.score(models[row["name"]], c)
            index, _ = old.labeled_span(c, row["labels"])
            if index is not None and row["labels"][index].exercise in old.CLASSES:
                hits[index] = max(hits.get(index, -1), fraction if fraction is not None else -1)
            else:
                held_neg.append(fraction)
        held_pos = [value if value >= 0 else None for value in hits.values()]
        positives.extend(held_pos)
        negatives.extend(held_neg)
        per_workout[row["name"]] = {"positive_scores": held_pos, "negative_scores": held_neg}
    return old.pick_tau(positives, negatives), per_workout


def freeze(root, limit):
    started = perf_counter()
    out = result_folder(root)
    if (REPO / MANIFEST).exists() or MODEL.exists() or (out.is_dir() and any(out.iterdir())):
        raise FileExistsError("Artefatos da fase freeze já existem.")
    print(f"Pesos declarados para o congelamento: {WEIGHTS}.", flush=True)
    train_data, videos, md = mendeley(root, "freeze", limit)
    mm, workers = work(mmfit, [(root, "freeze", name) for name in CALIBRATION], limit, 330)
    mm_counts = {row["name"]: row["counts"] for row in mm}
    fold_models, folds = {}, {}
    for held in CALIBRATION:
        others = [row for row in mm if row["name"] != held]
        model, info = fit_equal(others, train_data)
        fold_models[held] = model
        folds[held] = {"mmfit_train": [r["name"] for r in others], "source_counts": info}
    selection, all_scores = oof_threshold(mm, fold_models)
    final, source_counts = fit_equal(mm, train_data)
    out.mkdir(parents=True, exist_ok=True)
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    for held, model in fold_models.items():
        path = out / f"loo_{held}.joblib"
        with path.open("xb") as stream:
            joblib.dump(model, stream)
        folds[held].update(file=path.name, sha256=fingerprint(path), **all_scores[held])
    with MODEL.open("xb") as stream:
        joblib.dump(final, stream)
    meta = {"name": "exercise_gate_v2", "description": "Regressão logística sobre os 36 atributos do RF, com MM-Fit e Mendeley.",
            "tau": selection["tau"], "model_sha256": fingerprint(MODEL), "feature_names": list(etapa.FEATURE_COLUMNS),
            "calibration_workouts": list(CALIBRATION), "measurement_workouts": list(MEASUREMENT),
            "training_windows": {key: sum(source_counts[src][key] for src in ("mmfit", "mendeley"))
                                 for key in ("total", "positive", "negative")},
            "rest_threshold": load_config().threshold,
            "frozen_rf_sha256": fingerprint(old.DEFAULT_MODEL / "random_forest.joblib"),
            "source": "MM-Fit de calibração + Mendeley V2 de treino, pesos iguais por fonte antes do balanceamento",
            "report": "docs/reports/exercise_gate_v2.md"}
    json_write(MODEL.with_suffix(".json"), meta)
    if load_gate(MODEL) is None:
        raise ValueError("O carregador do produto não leu o bundle experimental.")
    roles = read(input_file(root, etapa.SPLIT, "freeze"))
    body = {
        "experiment": "exercise_gate_v2", "frozen_at_utc": utcnow(), **meta,
        "recipe": {"scaler": "StandardScaler", "model": "LogisticRegression", "class_weight": "balanced",
                   "max_iter": 3000, "weights": WEIGHTS},
        "source_counts": source_counts, "mmfit_per_workout": mm_counts, "mendeley_split": roles,
        "mendeley_train": {**md, "videos": len(videos),
                            "eligible_by_exercise": dict(Counter(train_data["exercise"].tolist()))},
        "tau_selection": {"method": "pick_tau (F0 real, critério i, retenção de pelo menos 95% das alcançadas por F0)",
                          **selection},
        "folds": folds, "segmenter": asdict(load_segmenter()),
        "test_policy": "Mendeley test opens once, only with committed freeze; MM-Fit w13/w18/w20 excluded",
        "criteria": {"positive_low_threshold": .30, "window_threshold": .50, "bootstrap_draws": 10000,
                     "bootstrap_seed": 0, "auc_must_not_decrease": True, "low_positive_fraction_must_decrease": True,
                     "mmfit_v2_S_plus_D_min_correct_ii": 12, "mmfit_v2_S_plus_D_max_false_ii": 10},
        "code_sha256": hashes(REPO, CODE), "public_data_sha256": hashes(root, (etapa.SPLIT, etapa.INVENTORY)),
        "protected_sha256": hashes(REPO, (DEFAULT_GATE.relative_to(REPO), DEFAULT_GATE.with_suffix(".json").relative_to(REPO),
                                        DEFAULT_SEGMENTER.relative_to(REPO),
                                        (old.DEFAULT_MODEL / "random_forest.joblib").relative_to(REPO))),
        "bundle_metadata_sha256": fingerprint(MODEL.with_suffix(".json")),
        "workers_mmfit": workers, "wall_seconds": perf_counter()-started,
    }
    json_write(out / "frozen.json", body)
    json_write(REPO / MANIFEST, body)
    print(f"Congelado, tau={selection['tau']:.6f}, {meta['training_windows']['total']} janelas.", flush=True)


def verify_frozen(root):
    local, tracked = result_folder(root) / "frozen.json", REPO / MANIFEST
    body = read(tracked)
    if (etapa.git("branch", "--show-current") != "exp/gate-v2"
            or read(local) != body or json.loads(etapa.git("show", f"HEAD:{MANIFEST.as_posix()}")) != body):
        raise PermissionError("A fase exige o manifesto congelado e commitado em exp/gate-v2.")
    expected_code = dict(body["code_sha256"])
    receipt = {"manifest_commit": etapa.git("log", "-1", "--format=%H", "--", MANIFEST.as_posix()),
               "manifest_sha256": fingerprint(tracked)}
    if (REPO / AMENDMENT).is_file():
        amendment = read(REPO / AMENDMENT)
        committed = json.loads(etapa.git("show", f"HEAD:{AMENDMENT.as_posix()}"))
        if (amendment != committed or amendment["frozen_manifest_sha256"] != receipt["manifest_sha256"]
                or amendment["script"] != SCRIPT or amendment["previous_sha256"] != expected_code[SCRIPT]):
            raise PermissionError("A emenda de avaliação não corresponde ao manifesto commitado.")
        expected_code[SCRIPT] = amendment["corrected_sha256"]
        receipt["evaluation_amendment_sha256"] = fingerprint(REPO / AMENDMENT)
        receipt["evaluation_commit"] = etapa.git("log", "-1", "--format=%H", "--", AMENDMENT.as_posix())
    if hashes(REPO, expected_code) != expected_code:
        raise PermissionError("Os hashes congelados divergem no pipeline.")
    for folder, key in ((REPO, "protected_sha256"), (root, "public_data_sha256")):
        if hashes(folder, body[key]) != body[key]:
            raise PermissionError(f"Os hashes congelados divergem em {key}.")
    if (fingerprint(MODEL) != body["model_sha256"] or fingerprint(MODEL.with_suffix(".json")) != body["bundle_metadata_sha256"]):
        raise PermissionError("O bundle treinado diverge do manifesto.")
    return body, receipt


def window_metrics(y, p, pred):
    positive = p[y == 1]
    return {**counts(y), "auc": float(roc_auc_score(y, p)) if len(set(y)) == 2 else None,
            "accuracy": float(np.mean(y == pred)) if len(y) else None,
            "confusion": confusion_matrix(y, pred, labels=[0, 1]).tolist() if len(y) else [[0, 0], [0, 0]],
            "positive_p_median": float(np.median(positive)) if len(positive) else None,
            "positive_p10": float(np.quantile(positive, .1)) if len(positive) else None,
            "positive_p_below_030": float(np.mean(positive < .3)) if len(positive) else None}


def video_metrics(videos, names, pred, tau):
    per_video = []
    for row in videos:
        votes = pred[names == row["video"]]
        fraction = float(np.mean(votes == 1)) if len(votes) else None
        per_video.append({k: row[k] for k in ("subject", "exercise", "view", "form", "video", "y")} |
                         {"eligible_windows": len(votes), "fraction_positive": fraction,
                          "passes": fraction is not None and fraction >= tau})
    pos, neg = ([r for r in per_video if r["y"] == k] for k in (1, 0))
    return {"positive_total": len(pos), "positive_pass": sum(r["passes"] for r in pos),
            "positive_no_windows": sum(r["eligible_windows"] == 0 for r in pos),
            "negative_total": len(neg), "negative_blocked": sum(not r["passes"] for r in neg),
            "negative_no_windows": sum(r["eligible_windows"] == 0 for r in neg),
            "videos": per_video}


def compare_mendeley(table, videos, models):
    output, proba = {}, {}
    for tag, gate in models.items():
        y = table["y"]
        p = gate.model.predict_proba(table["X"])[:, list(gate.model.classes_).index(1)]
        predictions = gate.model.predict(table["X"])
        proba[tag] = p
        item = {"windows": window_metrics(y, p, predictions),
                "videos": video_metrics(videos, table["video"], predictions, gate.tau), "tau": gate.tau}
        for key, options in (("view", VIEWS), ("exercise", EXERCISES)):
            item[key] = {}
            for label in options:
                mask = table[key] == label
                item[key][label] = window_metrics(y[mask], p[mask], predictions[mask])
        output[tag] = item
    return output, proba


def bootstrap(people, y, scores, *, draws=10000):
    subjects = np.unique(people)
    rng = np.random.default_rng(0)
    multiplicity = rng.multinomial(len(subjects), np.full(len(subjects), 1/len(subjects)), size=draws)
    positives = [np.flatnonzero((people == subject) & (y == 1)) for subject in subjects]
    negatives = [np.flatnonzero((people == subject) & (y == 0)) for subject in subjects]
    n_pos = multiplicity @ np.asarray(list(map(len, positives)))
    n_neg = multiplicity @ np.asarray(list(map(len, negatives)))
    observed = n_pos*n_neg > 0
    p_drop, auc = {}, {}
    for tag, p in scores.items():
        low = np.asarray([(p[group] < .3).sum() for group in positives])
        wins = np.zeros((len(subjects), len(subjects)))
        for i, pos in enumerate(positives):
            for j, neg in enumerate(negatives):
                values = np.sort(p[neg])
                left = np.searchsorted(values, p[pos], side="left")
                right = np.searchsorted(values, p[pos], side="right")
                wins[i, j] = np.sum((left+right)/2)
        m = multiplicity[observed]
        auc[tag] = np.einsum("bi,ij,bj->b", m, wins, m)/(n_pos[observed]*n_neg[observed])
        p_drop[tag] = (m @ low)/n_pos[observed]
    def receipt(values):
        low, high = np.quantile(values, [.025, .975])
        return {"ci95": [float(low), float(high)], "crosses_zero": bool(low <= 0 <= high)}
    return {"draws": draws, "valid_draws": int(observed.sum()), "seed": 0, "people": len(subjects),
            "auc_delta_v2_minus_v1": receipt(auc["v2"]-auc["v1"]),
            "positive_p_below_030_delta_v2_minus_v1": receipt(p_drop["v2"]-p_drop["v1"])}


def compare_mmfit(rows):
    grouped = {}
    for row in rows:
        grouped[row["name"]] = {"video_seconds": row["n"]/FPS, "counts": row["window_counts"], "methods": {
            tag: {m: scoring.breakdown(candidates, row["labels"])
                  for m, candidates in methods.items()} for tag, methods in row["compared"].items()}}
    table = {}
    for tag in MODEL_NAMES:
        table[tag] = {m: {c: scoring.summarize([r["methods"][tag][m][c] for r in grouped.values()])
                          for c in ("i", "ii")} for m in ("F0", "D", "S", "S+D")}
    totals = {key: sum(r["counts"][key] for r in grouped.values()) for key in ("total", "positive", "negative")}
    return {"total": table, "window_counts_F0": totals,
            "workouts": {w: {"video_seconds": d["video_seconds"], "window_counts_F0": d["counts"], "methods": {
        tag: {m: {c: scoring.summarize([record[c]]) for c in ("i", "ii")}
              for m, record in methods.items()} for tag, methods in d["methods"].items()}} for w, d in grouped.items()}}


def validate(root, limit):
    start = perf_counter()
    _, receipt = verify_frozen(root)
    path = result_folder(root) / "validation.json"
    if path.exists():
        raise FileExistsError("Validação já registrada.")
    models = {"v1": load_gate(), "v2": load_gate(MODEL)}
    table, videos, assembly = mendeley(root, "validate", limit)
    compare, _ = compare_mendeley(table, videos, models)
    rows, workers = work(mmfit, [(root, "validate", name) for name in MEASUREMENT], limit, 330)
    history = read(input_file(root, HISTORICAL, "validate"))
    reference = {m: history["measurement"]["total"][m] for m in ("F0", "D", "S", "S+D")}
    mm_result = compare_mmfit(rows)
    json_write(path, {**receipt, "mendeley": compare, "assembly": assembly, "mmfit": mm_result,
                     "historic_mmfit_v1": reference, "workers_mmfit": workers,
                     "wall_seconds": perf_counter()-start})
    print("Validação Mendeley e MM-Fit registrada.", flush=True)


def recommendation(measurement, tests, criteria):
    a, b = (tests[k]["windows"] for k in MODEL_NAMES)
    sets = measurement["mmfit"]["total"]["v2"]["S+D"]["ii"]
    differences = {"auc": b["auc"]-a["auc"],
                   "positive_p_below_030": b["positive_p_below_030"]-a["positive_p_below_030"]}
    criteria_pass = {
        "auc": differences["auc"] >= 0,
        "positive_p_below_030": differences["positive_p_below_030"] < 0,
        "correct": sets["correct"] >= criteria["mmfit_v2_S_plus_D_min_correct_ii"],
        "false": sets["false"] <= criteria["mmfit_v2_S_plus_D_max_false_ii"],
    }
    return {"recommend_live_test": all(criteria_pass.values()), "criteria": criteria_pass,
            "delta_v2_minus_v1": differences, "correct_mmfit_ii": sets["correct"], "false_mmfit_ii": sets["false"]}


def test(root, limit):
    start = perf_counter()
    manifest, receipt = verify_frozen(root)
    out = result_folder(root)
    target = out / "results.json"
    if target.exists():
        raise FileExistsError("O teste já gerou resultados.")
    validation = read(out / "validation.json")
    if any(validation[k] != value for k, value in receipt.items()):
        raise PermissionError("A validação diverge do manifesto testado.")
    json_write(out / "test_started.json", {**receipt, "started_at_utc": utcnow(),
                                          "validation_sha256": fingerprint(out / "validation.json")})
    models = {"v1": load_gate(), "v2": load_gate(MODEL)}
    table, videos, assembly = mendeley(root, "test", limit)
    comparison, probabilities = compare_mendeley(table, videos, models)
    decision = recommendation(validation, comparison, manifest["criteria"])
    body = {**receipt, "freeze": {k: manifest[k] for k in
            ("tau", "recipe", "source_counts", "mendeley_train", "mmfit_per_workout", "tau_selection",
             "segmenter", "wall_seconds", "workers_mmfit")},
            "validation": validation, "test": {"mendeley": comparison, "assembly": assembly},
            "bootstrap": bootstrap(table["subject"], table["y"], probabilities),
            "decision": decision, "test_seconds": perf_counter()-start}
    json_write(target, body)
    print(f"Teste registrado. Recomenda teste no ao vivo: {decision['recommend_live_test']}.", flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("freeze", "validate", "test"), required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 15), default=14)
    args = parser.parse_args()
    {"freeze": freeze, "validate": validate, "test": test}[args.phase](args.data_root.resolve(), args.workers)


if __name__ == "__main__":
    main()
