"""Protocolo offline para MM-Fit e Mendeley. Nenhum componente do produto é modificado."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
import ctypes
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter

import numpy as np

from src.data.acquisition import digest, utcnow
from src.features.extraction import AGGREGATIONS, FEATURE_NAMES, aggregate_windows, compute_frame_features
from src.models import cnn_experiment as cnn
from src.models.temporal_grid import SLOT_KINDS, assemble_grid, plan_grid

REPO = Path(__file__).resolve().parents[2]
OUT = Path("data/processed/experiments/etapa2/v2")
MANIFEST = Path("docs/experiments/etapa2_v2.json")
HISTORICAL = Path(".local/worktrees/cnn-exp") / cnn.DATA / "sequences_test.npz"
INVENTORY = Path("data/processed/mendeley_v2/inventory.csv")
SPLIT = INVENTORY.with_name("split.json")
RESERVED = Path("data/processed/test_reserved")
MM_FIT = Path("data/processed/exercise_gate/landmarks")
RF_V1 = Path("models/stage5_1/rf_v1")
CLASSES = cnn.CLASSES
MENDELEY_CLASSES = ("squats", "bicep_curls")
SEEDS = tuple(cnn.CONFIG["seeds"])
PEOPLE = {"w05": 2, "w11": 1, "w14": 0, "w16": 5, "w19": 8, "w12": 3, "w17": 6,
          "w13": 4, "w18": 7, "w20": 9}
MM_SPLITS = {"train": ("w05", "w11", "w14", "w16", "w19"), "validate": ("w12", "w17"),
             "test": ("w13", "w18", "w20")}
RF_PARAMS = {**cnn.RF_PARAMS, "n_jobs": -1}
MODEL_ORDER = ("rf_v1", "rf_v2_mmfit", "rf_v2", "cnn_v2_mmfit", "cnn_v2")
MODEL_NAMES = dict(zip(MODEL_ORDER, ("RF v1", "RF v2-MMFit", "RF v2", "CNN v2-MMFit", "CNN v2"), strict=True))
CODE = (
    "src/models/etapa2_experiment.py", "scripts/train_etapa2.py", "src/models/etapa2_report.py",
    "src/models/cnn_experiment.py", "src/features/extraction.py", "src/features/geometry.py",
    "src/models/video_engine.py", "src/models/temporal_grid.py", "src/pose/quality.py",
    "src/data/supervised_processing.py", "src/models/inference.py",
)
FEATURE_COLUMNS = tuple(f"{name}__{stat}" for name in FEATURE_NAMES for stat in AGGREGATIONS)
GB = 1024**3


def json_write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def read_json(path):
    return json.loads(path.read_bytes())


def csv_read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def git(*args):
    return subprocess.check_output(["git", "-c", "safe.directory=*", *args], cwd=REPO).decode("utf-8").strip()


def readonly_path(root, relative, phase):
    """A trava se aplica ao caminho e à identidade da fase antes de abrir a fonte."""
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Caminho de entrada relativo inválido: {path}.")
    if phase != "test" and (
        any(part.casefold() == "test_reserved" for part in path.parts)
        or path in (HISTORICAL, cnn.RF_DATA / "test.npz")
        or (path.parent.name in MM_SPLITS["test"] and "mm-fit" in path.parts)
    ):
        raise PermissionError("Dados reservados só podem ser abertos na fase test.")
    whole = root / path
    if whole.resolve() != whole:
        raise PermissionError(f"Entrada redirecionada: {path}.")
    return whole


def require_test_open(root):
    marker = root / OUT / "test_started.json"
    if not marker.is_file() or read_json(marker).get("manifest_sha256") != digest(REPO / MANIFEST):
        raise PermissionError("Abertura do teste exige recibo do manifesto verificado.")


def file_hashes(root, names):
    return {Path(name).as_posix(): digest(root / name) for name in names}


def freeze(root):
    historical = read_json(REPO / cnn.MANIFEST)
    stage1 = read_json(root / SPLIT)
    manifest = {
        "experiment": "etapa2_v2", "frozen_at_utc": utcnow(),
        "base_commit": "77acc87694c0531253d6078a8f2350f99389eb87",
        "mmfit_label_parsing_origin": "6230e35:scripts/evaluate_exercise_gate.py::load_workout",
        "code_sha256": file_hashes(REPO, CODE),
        "public_inputs_sha256": file_hashes(root, (INVENTORY, SPLIT)),
        "rf_v1_sha256": file_hashes(REPO, (RF_V1 / name for name in
                       ("artifact_receipt.json", "feature_schema.json", "random_forest.joblib"))),
        "mmfit": {phase: {workout: PEOPLE[workout] for workout in sessions}
                  for phase, sessions in MM_SPLITS.items()},
        "mendeley": stage1,
        "historical_T1": {"windows": 82, "source": cnn.MANIFEST.as_posix(),
                          "artifact": HISTORICAL.as_posix(), "sha256": historical["sequence_files"]["test"]["sha256"],
                          "reference_data_sha256": historical["sources_sha256"]["test"],
                          "frame_features_sha256": historical["sources_sha256"]["frame_features"],
                          "maximum_feature_delta_exclusive": 1e-9},
        "windows": {"grid_hz": 30, "frames": 30, "train_and_validation_stride": 15, "test_stride": 30,
                    "mmfit_edge_frames": 30, "mendeley_edge_frames": 15,
                    "features": list(FEATURE_COLUMNS), "minimum_valid_fraction": .8,
                    "eligibility": "product motion_review plus all 36 valid and finite; T1 unchanged",
                    "stage1_label_policy": "dataset labels; quality flags are descriptive",
                    "grid": "product plan_grid/assemble_grid; 30 Hz CFR audited MM-Fit, actual PTS Mendeley"},
        "recipes": {"rf": RF_PARAMS, "cnn": {k: cnn.CONFIG[k] for k in
                    ("input", "network", "optimizer", "batch_size", "epochs", "loss", "augmentation_train_only", "seeds")},
                    "train_variants": {"mmfit": ["mmfit"], "combined": ["mmfit", "mendeley"]},
                    "rf_parity": "serial comparison; use serial decision for numerical ties to 1e-13",
                    "cnn_threads": 1, "cnn_deterministic_algorithms": True,
                    "cnn_standalone_equivalence": "one full repeat of seed 0 per variant",
                    "selection": "final epoch, training-only normalization, validation for reporting"},
        "evaluation": {
            "T1": "82 reviewed historical windows", "T2": "reserved MM-Fit by window and labeled series",
            "T3": "reserved Mendeley by window and video, with form and view breakdown",
            "metrics": ["macro F1", "accuracy", "confusion matrices", "false jumping jacks on T3"],
            "class_order": list(CLASSES), "f1_classes_T3": list(MENDELEY_CLASSES),
            "group_vote": "largest vote count; ties by mean probability among tied classes, then fixed class order",
            "groups_without_valid_windows": "reported separately; group scores condition on at least one valid window",
            "cnn_report": "per-seed metrics and population mean/std; mean-softmax ensemble for paired tests",
            "paired": ["rf_v2-vs-rf_v1", "cnn_v2-vs-rf_v2", "rf_v2-vs-rf_v2_mmfit"],
            "bootstrap": {"draws": 10000, "seed": 0, "interval": .95, "unit": "person then series or video within person"},
            "mcnemar": "exact two-sided paired disagreement, window and group when available",
        },
        "acceptance": {"T3_video_min_delta_exclusive": 0, "T1_window_min_delta": -.02,
                       "T2_window_min_delta": -.02, "T2_series_min_delta": -.02},
        "test_access": "committed pre-training protocol, artifact hashes and exclusive first-open receipt",
    }
    json_write(REPO / MANIFEST, manifest)
    return manifest


def verify_frozen(root):
    if git("branch", "--show-current") != "exp/models-v2":
        raise ValueError("A fase exige exp/models-v2.")
    manifest = read_json(REPO / MANIFEST)
    committed = json.loads(git("show", f"HEAD:{MANIFEST.as_posix()}"))
    commit = git("log", "-1", "--format=%H", "--", MANIFEST.as_posix())
    if manifest != committed or not commit:
        raise ValueError("O manifesto atual precisa estar commitado antes de rodar a fase.")
    for folder, key in ((REPO, "code_sha256"), (REPO, "rf_v1_sha256"), (root, "public_inputs_sha256")):
        if file_hashes(folder, manifest[key]) != manifest[key]:
            raise ValueError(f"Hash congelado divergente em {key}.")
    return manifest, {"manifest_commit": commit, "manifest_sha256": digest(REPO / MANIFEST)}


@dataclass(frozen=True)
class Video:
    phase: str
    source: str
    person: str
    unit: str
    pose: Path
    label: str = ""
    view: str = ""
    form: str = ""
    source_sha256: str = ""


def video_jobs(root, phase):
    if phase not in MM_SPLITS:
        raise ValueError("Fase de montagem inválida.")
    if phase == "test":
        require_test_open(root)
    session_folder = RESERVED / "mmfit_full/landmarks" if phase == "test" else MM_FIT
    jobs = [Video(phase, "mmfit", f"mmfit:{PEOPLE[w]}", w, session_folder / f"{w}.npz")
            for w in MM_SPLITS[phase]]
    mendeley_part = "validation" if phase == "validate" else phase
    split = read_json(root / SPLIT)
    folder = RESERVED / "mendeley" if phase == "test" else INVENTORY.parent / "landmarks"
    for row in csv_read(root / INVENTORY):
        if row["split"] != mendeley_part or row["project_class"] not in MENDELEY_CLASSES:
            continue
        if row["subject_id"] not in split[mendeley_part]:
            raise ValueError("Pessoa fora da divisão Mendeley congelada.")
        relative = Path(row["path"]).relative_to("Dataset Subject-wise")
        jobs.append(Video(phase, "mendeley", f"mendeley:{row['subject_id']}", row["path"],
                          folder / relative.with_suffix(".npz"), row["project_class"], row["view"], row["form"],
                          row["sha256"]))
    return jobs


def mm_labels(root, job, n):
    if job.unit not in MM_SPLITS[job.phase]:
        raise PermissionError("Treino MM-Fit fora da fase.")
    relative = Path("data/raw/mm-fit") / job.unit / f"{job.unit}_labels.csv"
    with readonly_path(root, relative, job.phase).open(encoding="utf-8", newline="") as stream:
        labels = sorted((int(a), int(b) + 1, name) for a, b, _, name in csv.reader(stream))
    prev = 0
    for start, stop, _ in labels:
        if not prev <= start < stop <= n:
            raise ValueError(f"Limites MM-Fit inválidos em {job.unit}.")
        prev = stop
    return labels


def grid(poses, timestamps):
    plan = plan_grid(timestamps)
    detected, normalized, world = (poses[k] for k in ("pose_detected", "landmarks", "world_landmarks"))
    return assemble_grid(plan, {i: (detected[i], normalized[i].astype(float), world[i].astype(float))
                                for i in plan.needed_frames})


def feature_rows(arrays, width, height, stride):
    """Mesmas funções de build_features do produto, com o passo congelado por fase."""
    from src.data.supervised_processing import motion_review
    from src.pose.quality import analyze_arrays

    _, masks, motion = analyze_arrays(arrays, width, height)
    index = arrays["frame_index"]
    times = motion["time_ms"]
    computed = compute_frame_features(arrays["landmarks"][..., :2], masks["valid_landmark"],
                                      masks["valid_temporal_pair_xy"], index, times, width, height)
    aggregate = aggregate_windows(computed["values"], computed["valid"], index, times, 30, stride, .8)
    table = {"values": np.asarray([r["values"] for r in aggregate["rows"]]).reshape(-1, 36),
             "frame_start": np.asarray([r["frame_start"] for r in aggregate["rows"]], dtype=np.int64),
             "frame_end": np.asarray([r["frame_end"] for r in aggregate["rows"]], dtype=np.int64)}
    review = motion_review(arrays, masks, times, computed["normalization"], width, height, table)
    result, exclusions = [], Counter()
    for row, mark in zip(aggregate["rows"], review["windows"], strict=True):
        reasons = list(mark["reasons"])
        if not row["valid"].all() or not np.isfinite(row["values"]).all():
            reasons.append("incomplete_features")
        if reasons:
            exclusions.update(set(reasons))
        else:
            result.append((row, cnn.raw_sequence(computed, row["start_offset"])))
    return result, len(aggregate["rows"]), exclusions


def segment_windows(job, group, label, arrays, dims, original_start=0):
    size = len(arrays["frame_index"])
    if size < 30:
        return [], {"unit": group, "label": label, "eligible": 0, "candidates": 0, "reasons": {"short": 1}}
    rows, n, excluded = feature_rows(arrays, *dims, stride=30 if job.phase == "test" else 15)
    windows = []
    for row, seq in rows:
        first, last = original_start + row["frame_start"], original_start + row["frame_end"]
        windows.append((row["values"], seq, label, job.source, job.person, group,
                        f"{group}:{first}-{last}", job.view, job.form, first, last))
    return windows, {"unit": group, "label": label, "eligible": len(rows), "candidates": n, "reasons": dict(excluded)}


def process_video(root, job):
    expected_job = job.phase in MM_SPLITS and ((job.source == "mmfit" and job.unit in MM_SPLITS[job.phase])
                   or (job.source == "mendeley" and job.label in MENDELEY_CLASSES))
    if not expected_job:
        raise PermissionError("Identidade do vídeo incompatível com a fase.")
    if job.phase == "test":
        require_test_open(root)
    path = readonly_path(root, job.pose, job.phase)
    with np.load(path, allow_pickle=False) as data:
        poses = {k: data[k] for k in ("pose_detected", "landmarks", "world_landmarks")}
        pts = data["timestamp_msec_raw"]
        index = data["frame_index"]
        dims = int(data["width"]), int(data["height"])
        if (not np.array_equal(index, np.arange(len(pts))) or max(dims) != 960
                or str(data["model_sha256"]) != "4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad"):
            raise ValueError(f"Cache de pose incompatível em {job.unit}.")
        if job.source == "mmfit":
            if str(data["workout"]) != job.unit or not np.array_equal(pts, index*1000/30):
                raise ValueError(f"Relógio ou identidade MM-Fit divergente em {job.unit}.")
        elif (str(data["video_path"]) != job.unit or str(data["source_sha256"]) != job.source_sha256
              or str(data["split"]) != ("validation" if job.phase == "validate" else job.phase)):
            raise ValueError(f"Proveniência Mendeley divergente em {job.unit}.")
    windows, units, kinds = [], [], Counter()
    if job.source == "mmfit":
        for start, stop, label in mm_labels(root, job, len(pts)):
            if label not in CLASSES:
                continue
            group = f"{job.unit}:{start}-{stop-1}"
            left, right = start + 30, stop - 30
            if right > left + 1:
                arrays = grid({k: v[left:right] for k, v in poses.items()}, pts[left:right])
                kinds.update(arrays["slot_kind"].tolist())
            else:
                arrays = {"frame_index": np.empty(0, dtype=int)}
            new, receipt = segment_windows(job, group, label, arrays, dims, left)
            windows.extend(new)
            units.append(receipt)
    else:
        arrays = grid(poses, pts)
        positions = len(arrays["frame_index"])
        sl = slice(15, max(15, positions-15))
        trimmed = {k: arrays[k][sl] for k in ("landmarks", "world_landmarks", "pose_detected",
                    "frame_index", "timestamp_msec_raw", "timestamp_ms")}
        kinds.update(arrays["slot_kind"][sl].tolist())
        windows, receipt = segment_windows(job, job.unit, job.label, trimmed, dims)
        units.append(receipt)
    return windows, [{"source": job.source, "person": job.person, **row} for row in units], job.source, dict(kinds)


def memory_available():
    if os.name != "nt":
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    class Memory(ctypes.Structure):
        _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
            (name, ctypes.c_uint64) for name in ("total", "free", "pt", "pf", "vt", "vf", "extra")
        ]
    info = Memory()
    info.length = ctypes.sizeof(info)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
        raise OSError("Falha ao consultar memória disponível.")
    return info.free


def capacity(requested, per_worker_mib):
    return min(requested, max(1, int((memory_available()-2*GB)//(per_worker_mib*1024**2))))


def assemble(root, phase, requested):
    jobs = video_jobs(root, phase)
    workers = capacity(requested, 175)
    print(f"{phase}: {len(jobs)} arquivos, {workers} processos de janelas.", flush=True)
    start = perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        output = list(pool.map(process_video, [root]*len(jobs), jobs, chunksize=1))
    all_windows, units, slots = [], [], {}
    for windows, records, source, counts in output:
        all_windows.extend(windows)
        units.extend(records)
        slots.setdefault(source, Counter()).update(counts)
    if not all_windows:
        raise ValueError(f"Fase {phase} ficou sem janelas válidas.")
    keys = ("X", "sequences", "y", "source", "person", "unit", "window_id", "view", "form", "first", "last")
    table = {k: np.asarray(v) for k, v in zip(keys, zip(*all_windows, strict=True), strict=True)}
    if len(set(table["window_id"])) != len(table["y"]):
        raise ValueError("Identidades de janela duplicadas.")
    counts = Counter(zip(table["source"].tolist(), table["y"].tolist()))
    stats = {
        "phase": phase, "files": len(jobs), "count": len(all_windows), "workers": workers,
        "seconds": perf_counter()-start, "unit_receipts": units,
        "counts": [{"source": s, "class": c, "windows": n} for (s, c), n in sorted(counts.items())],
        "slots": {s: {k: {"count": ct[k], "fraction": ct[k]/sum(ct.values())} for k in SLOT_KINDS}
                  for s, ct in slots.items()},
    }
    return table, stats


def historical_t1(root, manifest):
    require_test_open(root)
    expected = manifest["historical_T1"]
    archived = readonly_path(root, HISTORICAL, "test")
    stored = readonly_path(root, cnn.RF_DATA / "test.npz", "test")
    frames = readonly_path(root, cnn.FRAME_FEATURES, "test")
    for p, spec in ((archived, "sha256"), (stored, "reference_data_sha256"), (frames, "frame_features_sha256")):
        if digest(p) != expected[spec]:
            raise ValueError(f"Referência histórica de T1 divergente: {p.name}.")
    reference = cnn.read_npz(archived)
    table = cnn.read_npz(stored)
    seq, proof = cnn.rebuild_split(table, cnn.segment_tables(cnn.read_npz(frames)))
    expected_x = np.stack([cnn.aggregate_sequence(x)[0] for x in seq])
    difference = float(np.max(np.abs(expected_x-reference["X"])))
    if (len(seq) != expected["windows"] or proof["exceptions"]
            or proof["max_abs_diff"] >= expected["maximum_feature_delta_exclusive"]
            or difference >= expected["maximum_feature_delta_exclusive"]
            or not np.array_equal(seq, reference["sequences"], equal_nan=True)
            or any(not np.array_equal(table[k], reference[k]) for k in ("window_id", "y", "participant_id"))):
        raise ValueError("Falhou a consistência das 82 janelas e dos 36 atributos de T1.")
    counts = Counter(table["y"].tolist())
    proof.update(max_abs_diff_vs_cnn_v1=difference, features=36, exact_sequences=True,
                 counts=[{"source": "mmfit_reviewed", "class": k, "windows": v} for k, v in sorted(counts.items())])
    return {"X": expected_x, "sequences": seq, "y": table["y"],
            "source": np.repeat("mmfit_reviewed", len(seq)),
            "person": np.asarray([f"mmfit:{p}" for p in table["participant_id"]]),
            "unit": table["segment_id"], "window_id": table["window_id"], "view": np.repeat("", len(seq)),
            "form": np.repeat("", len(seq)), "first": table["frame_start"], "last": table["frame_end"]}, proof


def align_probabilities(values, labels):
    return values[:, [list(labels).index(c) for c in CLASSES]]


def grouped_vote(table, probabilities, declared=None):
    y, person, group = table["y"], table["person"], table["unit"]
    selected, decisions = [], []
    predictions = probabilities.argmax(axis=1) if declared is None else declared
    for unit in dict.fromkeys(group.tolist()):
        rows = np.flatnonzero(group == unit)
        if len(set(y[rows])) != 1 or len(set(person[rows])) != 1:
            raise ValueError(f"Rótulo ou pessoa ambígua dentro do grupo {unit}.")
        counts = np.bincount(predictions[rows], minlength=len(CLASSES))
        mean = probabilities[rows].mean(axis=0)
        winners = np.flatnonzero(counts == counts.max())
        decisions.append(winners[np.argmax(mean[winners])])
        selected.append(rows[0])
    grouped = {k: v[selected] for k, v in table.items() if k not in ("X", "sequences")}
    return grouped, np.asarray(decisions)


def score_metrics(y, predictions, t3=False):
    from sklearn.metrics import confusion_matrix, f1_score

    indices = list(range(len(MENDELEY_CLASSES) if t3 else len(CLASSES)))
    if not len(y):
        return {"n": 0, "accuracy": None, "macro_f1": None, "confusion": [[0]*3 for _ in range(3)],
                "false_jumping_jacks": 0 if t3 else None}
    true = cnn.encode(y)
    return {"n": len(true), "accuracy": float(np.mean(true == predictions)),
            "macro_f1": float(f1_score(true, predictions, labels=indices, average="macro", zero_division=0)),
            "confusion": confusion_matrix(true, predictions, labels=[0, 1, 2]).tolist(),
            "false_jumping_jacks": int(np.sum(predictions == 2)) if t3 else None}


def summarize_prediction(table, probabilities, *, group=False, t3=False, declared=None):
    if group:
        table, prediction = grouped_vote(table, probabilities, declared)
    else:
        prediction = probabilities.argmax(axis=1) if declared is None else declared
    metric = score_metrics(table["y"], prediction, t3)
    if t3:
        for col, values in (("view", ("front", "side", "diagonal")), ("form", ("good", "bad"))):
            metric[col] = {
                tag: score_metrics(table["y"][table[col] == tag], prediction[table[col] == tag], True)
                for tag in values
            }
    return metric


def paired_analysis(table, predictions, *, t3, bootstrap, draws=10000):
    from scipy.stats import binomtest

    y = cnn.encode(table["y"])
    comparisons = (("rf_v2", "rf_v1"), ("cnn_v2", "rf_v2"), ("rf_v2", "rf_v2_mmfit"))
    output = {}
    for a, b in comparisons:
        correct_a, correct_b = predictions[a] == y, predictions[b] == y
        only_a = int(np.sum(correct_a & ~correct_b))
        only_b = int(np.sum(correct_b & ~correct_a))
        observed = score_metrics(table["y"], predictions[a], t3)["macro_f1"] - score_metrics(
            table["y"], predictions[b], t3)["macro_f1"]
        item = {"delta_f1": observed, "only_a_correct": only_a, "only_b_correct": only_b,
                "mcnemar_exact_p": float(binomtest(only_a, only_a+only_b, .5).pvalue) if only_a+only_b else 1.0}
        if bootstrap:
            pair = np.stack([y*3 + predictions[a], y*3 + predictions[b]])
            grouped_counts = []
            for person in np.unique(table["person"]):
                mask = table["person"] == person
                grouped_counts.append(np.stack([
                    np.stack([np.bincount(values[mask & (table["unit"] == unit)], minlength=9)
                              for values in pair])
                    for unit in np.unique(table["unit"][mask])
                ]))
            rng = np.random.default_rng(0)
            n = len(grouped_counts)
            people = rng.integers(n, size=(draws, n))
            sampled = np.zeros((draws, 2, 9), dtype=np.int64)
            for column in people.T:
                for person, counts in enumerate(grouped_counts):
                    chosen = np.flatnonzero(column == person)
                    m = len(counts)
                    sampled[chosen] += counts[rng.integers(m, size=(len(chosen), m))].sum(axis=1)
            confusion = sampled.reshape(-1, 2, 3, 3)
            tp = np.diagonal(confusion, axis1=2, axis2=3)
            denom = confusion.sum(axis=2) + confusion.sum(axis=3)
            f1 = np.divide(2*tp, denom, out=np.zeros_like(denom, dtype=float), where=denom > 0)
            macro = f1[:, :, :2 if t3 else 3].mean(axis=-1)
            lo, hi = np.quantile(macro[:, 0]-macro[:, 1], [.025, .975])
            item.update(ci95=[float(lo), float(hi)], crosses_zero=bool(lo <= 0 <= hi), bootstrap_draws=draws)
        output[f"{a}_vs_{b}"] = item
    return output
