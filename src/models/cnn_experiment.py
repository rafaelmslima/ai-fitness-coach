"""Experimento 1: CNN 1D vs Random Forest congelada (mesmos dados, mesmo protocolo).

Fases: freeze -> train (validação) -> test (uma única vez). Nada de busca de hiperparâmetros.
Importar este módulo NÃO exige torch; apenas as funções de rede/treino exigem.
"""

from importlib.metadata import version
from pathlib import Path
import csv
import json
import platform
from time import perf_counter

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

from src.data.acquisition import digest, save_json, utcnow
from src.features.extraction import AGGREGATIONS, FEATURE_NAMES, aggregate_windows

CLASSES = ("squats", "bicep_curls", "jumping_jacks")
WINDOW = 30
SOURCE = Path("data/processed/supervised_preparation/stage4_3_2")
FRAME_FEATURES = SOURCE / "v1/dataset/frame_features.npz"
ALL_WINDOWS = SOURCE / "human_overlay_review_v1/window_features.npz"
RF_DATA = Path("data/processed/experiments/stage5_1/v1")
RF_MODEL = Path("models/stage5_1/rf_v1")
DATA = Path("data/processed/experiments/cnn1d/v1")
MANIFEST = Path("docs/experiments/cnn1d_v1.json")
CODE_FILES = ("src/models/cnn_experiment.py", "scripts/train_cnn.py", "src/features/extraction.py",
              "src/models/first_experiment.py")
RF_PARAMS = {"n_estimators": 200, "max_depth": 5, "min_samples_split": 6, "min_samples_leaf": 3,
             "max_features": "sqrt", "class_weight": "balanced", "bootstrap": True, "random_state": 42,
             "n_jobs": 1, "criterion": "gini"}
CONFIG = {
    "input": {"channels": 9, "frames": WINDOW, "standardization": "per channel, mean/std of the training frames of each variant"},
    "network": "Conv1d(9,32,k5,p2)-BN-ReLU-Conv1d(32,32,k5,p2)-BN-ReLU-GlobalAvgPool(time)-Dropout(0.3)-Linear(32,3)",
    "optimizer": {"name": "Adam", "lr": 1e-3, "weight_decay": 1e-4}, "batch_size": 32, "epochs": 150,
    "early_stopping": False, "loss": "cross_entropy with balanced class weights n/(k*count) from the variant training set",
    "augmentation_train_only": {"gaussian_noise_sigma": 0.05, "amplitude_scale": [0.9, 1.1],
                                "time_warp_speed": [0.9, 1.1], "time_warp_note": "resample at speed s (positions o+k*s, linear), random crop offset when s<1, edge-replicate padding when s>1"},
    "seeds": [0, 1, 2, 3, 4], "primary_metric": "test macro F1, mean and std over seeds",
    "variants": {"CNN-A": "overlapping training windows (step 5) from the same reviewed training segments",
                 "CNN-B": "exactly the original 155 training windows"},
    "overlap_step": 5, "min_coverage": 0.8,
    "missing_frames_for_cnn_input": "linear interpolation inside the window (edge values held); the project itself does not interpolate: it aggregates only valid frames and requires coverage >= 0.8",
    "validation_exception": "if a variant is at or below the dummy macro F1 on validation, ONE documented fix is allowed before test; otherwise no change after validation",
}


# ----------------------------------------------------------------------------- utilidades
def read_json(path):
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream)


def read_npz(path):
    with np.load(path, allow_pickle=False) as z:
        return dict(z)


def save_npz(path, data):
    with Path(path).open("xb") as stream:
        np.savez_compressed(stream, **data)


def metrics(y, predicted):
    return {"class_order": list(CLASSES), "accuracy": float(accuracy_score(y, predicted)),
            "macro_f1": float(f1_score(y, predicted, labels=CLASSES, average="macro", zero_division=0)),
            "confusion_matrix": confusion_matrix(y, predicted, labels=CLASSES).tolist(),
            "matrix_convention": "rows=true, columns=predicted; explicit class_order"}


def encode(y):
    return np.asarray([CLASSES.index(str(v)) for v in y], dtype=np.int64)


# ----------------------------------------------------------------------------- sequências
def segment_tables(frames):
    """(session, segment_id) -> dados por frame, na ordem original."""
    result = {}
    keys = list(zip(frames["session"].tolist(), frames["segment_id"].tolist()))
    for key in dict.fromkeys(keys):
        rows = np.flatnonzero((frames["session"] == key[0]) & (frames["segment_id"] == key[1]))
        result[key] = {"values": frames["values"][rows], "valid": frames["valid"][rows],
                       "frame_index": frames["frame_index"][rows], "time_msec": frames["timestamp_msec"][rows]}
    return result


def raw_sequence(segment, first):
    """(30, 9) com NaN nos frames ausentes (ausência permanece explícita, como no projeto)."""
    values = segment["values"][first:first + WINDOW].copy()
    values[~segment["valid"][first:first + WINDOW]] = np.nan
    return values


def aggregate_sequence(sequence):
    """Aplica a agregação do PROJETO (aggregate_windows) a uma janela (30, 9) com NaN. Retorna (36 valores, 36 válidos)."""
    sequence = np.asarray(sequence, dtype=float)
    if sequence.shape != (WINDOW, len(FEATURE_NAMES)):
        raise ValueError("Sequência deve ter forma (30, 9).")
    valid = ~np.isnan(sequence)
    out = aggregate_windows(sequence, valid, np.arange(WINDOW), np.arange(WINDOW) * 1000 / 30, WINDOW, WINDOW, 0.8)
    row = out["rows"][0]
    return row["values"], row["valid"]


def interpolate_sequence(sequence):
    """Interpolação linear por canal dentro da janela; bordas repetem o valor válido mais próximo."""
    out = np.array(sequence, dtype=float)
    t = np.arange(out.shape[0])
    for j in range(out.shape[1]):
        ok = ~np.isnan(out[:, j])
        if not ok.any():
            raise ValueError("Canal sem nenhum frame válido.")
        if not ok.all():
            out[~ok, j] = np.interp(t[~ok], t[ok], out[ok, j])
    return out


def window_start_offset(window_id, segment):
    start = int(str(window_id).rsplit(":", 1)[1].split("-")[0])
    offset = int(np.flatnonzero(segment["frame_index"] == start)[0])
    return offset


def rebuild_split(table, segments):
    """Reconstrói (n, 30, 9) bruto + prova de consistência com X (36) armazenado."""
    sequences, diffs, exceptions = [], [], []
    for i, window_id in enumerate(table["window_id"]):
        segment = segments[(str(table["session"][i]), str(table["segment_id"][i]))]
        sequence = raw_sequence(segment, window_start_offset(window_id, segment))
        values, valid = aggregate_sequence(sequence)
        if not valid.all() or not np.isfinite(values).all():
            exceptions.append(str(window_id))
            diffs.append(float("inf"))
        else:
            diffs.append(float(np.max(np.abs(values - table["X"][i]))))
        sequences.append(sequence)
    return np.stack(sequences), {"windows": len(diffs), "max_abs_diff": float(max(diffs)),
                                 "windows_over_1e-6": [str(table["window_id"][i]) for i, d in enumerate(diffs) if d > 1e-6],
                                 "exceptions": exceptions}


def build_overlapping(train, all_windows, segments, step=5):
    """Janelas sobrepostas (passo 5) dos MESMOS segmentos de treino revisados.

    Regra do projeto: todas as 36 features válidas (cobertura >= 0,8 em cada um dos 9 sinais).
    Regra adicional (conservadora): descarta janelas que se sobrepõem a qualquer janela original
    marcada needs_review do segmento (o rótulo desse trecho foi considerado incerto por humanos).
    """
    labels, sequences, features, ids, people = [], [], [], [], []
    stats = {"candidate_windows": 0, "dropped_incomplete": 0, "dropped_overlaps_needs_review": 0}
    seen = dict.fromkeys(zip(train["session"].tolist(), train["segment_id"].tolist()))
    for session, segment_id in seen:
        segment = segments[(session, segment_id)]
        rows = np.flatnonzero((train["session"] == session) & (train["segment_id"] == segment_id))
        exercise = {str(train["y"][r]) for r in rows}
        person = {int(train["participant_id"][r]) for r in rows}
        if len(exercise) != 1 or len(person) != 1:
            raise ValueError("Identidade conflitante no segmento.")
        bad = np.flatnonzero((all_windows["session"] == session) & (all_windows["segment_id"] == segment_id)
                             & (all_windows["label_status"] == "needs_review"))
        bad_ranges = [(int(all_windows["frame_start"][b]), int(all_windows["frame_end"][b])) for b in bad]
        agg = aggregate_windows(segment["values"], segment["valid"], segment["frame_index"], segment["time_msec"],
                                WINDOW, step, 0.8)
        for row in agg["rows"]:
            stats["candidate_windows"] += 1
            if not row["valid"].all():
                stats["dropped_incomplete"] += 1
                continue
            if any(row["frame_start"] <= b1 and b0 <= row["frame_end"] for b0, b1 in bad_ranges):
                stats["dropped_overlaps_needs_review"] += 1
                continue
            sequences.append(raw_sequence(segment, row["start_offset"]))
            features.append(row["values"])
            labels.append(next(iter(exercise)))
            ids.append(f"{segment_id}:{row['frame_start']}-{row['frame_end']}")
            people.append(next(iter(person)))
    original_ids = set(train["window_id"].tolist())
    stats.update(kept=len(ids), originals_included=len(original_ids & set(ids)), original_total=len(original_ids))
    return {"sequences": np.stack(sequences), "X": np.stack(features), "y": np.asarray(labels),
            "window_id": np.asarray(ids), "participant_id": np.asarray(people)}, stats


def check_overlap_features(overlap, train):
    """Janelas originais reaparecem nas sobrepostas com as mesmas 36 features (checagem extra)."""
    index = {w: i for i, w in enumerate(overlap["window_id"].tolist())}
    diffs = [float(np.max(np.abs(overlap["X"][index[w]] - train["X"][k])))
             for k, w in enumerate(train["window_id"].tolist()) if w in index]
    return float(max(diffs)) if diffs else float("nan")


def standardize_stats(sequences):
    flat = np.concatenate([interpolate_sequence(s) for s in sequences])
    return flat.mean(axis=0), np.maximum(flat.std(axis=0), 1e-8)


def prepare_input(sequences, mean, std):
    """(n, 30, 9) bruto -> (n, 9, 30) float32 interpolado e padronizado."""
    x = np.stack([interpolate_sequence(s) for s in sequences])
    return ((x - mean) / std).transpose(0, 2, 1).astype(np.float32)


# ----------------------------------------------------------------------------- rede (torch)
def _torch():
    import torch
    return torch


def make_network():
    torch = _torch()
    nn = torch.nn
    return nn.Sequential(nn.Conv1d(9, 32, 5, padding=2), nn.BatchNorm1d(32), nn.ReLU(),
                         nn.Conv1d(32, 32, 5, padding=2), nn.BatchNorm1d(32), nn.ReLU(),
                         nn.AdaptiveAvgPool1d(1), nn.Flatten(), nn.Dropout(0.3), nn.Linear(32, 3))


def parameter_count(model):
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def augment(x, generator, cfg=None):
    torch = _torch()
    cfg = cfg or CONFIG["augmentation_train_only"]
    b, c, t = x.shape
    lo_s, hi_s = cfg["time_warp_speed"]
    speed = lo_s + (hi_s - lo_s) * torch.rand(b, generator=generator)
    slack = torch.clamp((t - 1) - (t - 1) * speed, min=0)
    offset = torch.rand(b, generator=generator) * slack
    pos = (offset[:, None] + speed[:, None] * torch.arange(t, dtype=torch.float32)[None]).clamp(0, t - 1)
    lo = pos.floor().long()
    hi = (lo + 1).clamp(max=t - 1)
    frac = (pos - lo.float())[:, None, :]
    warped = (x.gather(2, lo[:, None, :].expand(-1, c, -1)) * (1 - frac)
              + x.gather(2, hi[:, None, :].expand(-1, c, -1)) * frac)
    lo_a, hi_a = cfg["amplitude_scale"]
    scale = (lo_a + (hi_a - lo_a) * torch.rand(b, 1, 1, generator=generator))
    noise = torch.randn(x.shape, generator=generator) * cfg["gaussian_noise_sigma"]
    return warped * scale + noise


def class_weights(y_idx):
    counts = np.bincount(y_idx, minlength=len(CLASSES)).astype(float)
    return len(y_idx) / (len(CLASSES) * counts)


def train_one(x_train, y_train, seed, epochs=None):
    """Treina uma rede (época final, sem early stopping). Retorna (modelo, segundos, perda final)."""
    torch = _torch()
    epochs = epochs or CONFIG["epochs"]
    torch.manual_seed(seed)
    generator = torch.Generator().manual_seed(seed)
    model = make_network()
    opt = torch.optim.Adam(model.parameters(), lr=CONFIG["optimizer"]["lr"], weight_decay=CONFIG["optimizer"]["weight_decay"])
    loss_fn = torch.nn.CrossEntropyLoss(weight=torch.tensor(class_weights(y_train), dtype=torch.float32))
    x, y = torch.from_numpy(x_train), torch.from_numpy(y_train)
    n, batch, last = len(x), CONFIG["batch_size"], float("nan")
    start = perf_counter()
    for _ in range(epochs):
        model.train()
        order = torch.randperm(n, generator=generator)
        total = 0.0
        for i in range(0, n, batch):
            idx = order[i:i + batch]
            if len(idx) < 2:  # BatchNorm exige > 1 amostra por lote
                continue
            opt.zero_grad()
            loss = loss_fn(model(augment(x[idx], generator)), y[idx])
            loss.backward()
            opt.step()
            total += float(loss.detach()) * len(idx)
        last = total / n
    return model, perf_counter() - start, last


def predict(model, x):
    torch = _torch()
    model.eval()
    with torch.no_grad():
        return model(torch.from_numpy(x)).argmax(dim=1).numpy()


# ----------------------------------------------------------------------------- fases
def _paths(root):
    root = Path(root)
    return root, root / DATA, root / MANIFEST


def _sources(data_root):
    data_root = Path(data_root)
    return {"frame_features": data_root / FRAME_FEATURES, "all_windows": data_root / ALL_WINDOWS,
            **{n: data_root / RF_DATA / f"{n}.npz" for n in ("train", "validation", "test")}}


def _rf_files(data_root):
    data_root = Path(data_root)
    names = [RF_DATA / n for n in ("selected_configuration.json", "validation_metrics.json", "test_metrics.json",
                                   "train.npz", "validation.npz", "test.npz", "freeze_receipt.json")]
    names += [RF_MODEL / "random_forest.joblib", Path("docs/experiments/stage5_1_v1.json")]
    return {p.as_posix(): digest(data_root / p) for p in names if (data_root / p).exists()}


def _verify_code(root, manifest):
    for name, sha in manifest["code_sha256"].items():
        if digest(root / name) != sha:
            raise ValueError(f"Código alterado após o congelamento: {name}")


def _load_frozen(root, data_root):
    root, data, manifest_path = _paths(root)
    if not manifest_path.exists() or not (data / "freeze_receipt.json").exists():
        raise FileNotFoundError("Experimento não congelado; execute a fase freeze primeiro.")
    manifest = read_json(manifest_path)
    if digest(manifest_path) != read_json(data / "freeze_receipt.json")["manifest_sha256"]:
        raise ValueError("Manifesto congelado alterado.")
    _verify_code(root, manifest)
    return root, data, manifest


def _load_sequences(data, manifest, name):
    receipt = manifest["sequence_files"][name]
    path = data / receipt["file"]
    if digest(path) != receipt["sha256"]:
        raise ValueError("Arquivo de sequências alterado.")
    return read_npz(path)


def freeze(root, data_root=None):
    root, data, manifest_path = _paths(root)
    data_root = Path(data_root or root)
    if data.exists() or manifest_path.exists():
        raise FileExistsError("Experimento CNN v1 já existe; não sobrescrever.")
    src = _sources(data_root)
    frames, all_windows = read_npz(src["frame_features"]), read_npz(src["all_windows"])
    splits = {n: read_npz(src[n]) for n in ("train", "validation", "test")}
    segments = segment_tables(frames)
    sequences, consistency = {}, {}
    for name, table in splits.items():
        sequences[name], consistency[name] = rebuild_split(table, segments)
    worst = max(c["max_abs_diff"] for c in consistency.values())
    if worst > 1e-6 or any(c["exceptions"] for c in consistency.values()):
        raise ValueError(f"Reconstrução não reproduz as 36 features (max diff {worst}); parar e investigar: {consistency}")
    overlap, overlap_stats = build_overlapping(splits["train"], all_windows, segments, CONFIG["overlap_step"])
    overlap_stats["max_diff_original_windows_vs_stored_X"] = check_overlap_features(overlap, splits["train"])
    if overlap_stats["max_diff_original_windows_vs_stored_X"] > 1e-6:
        raise ValueError("Janelas originais dentro das sobrepostas divergem do X armazenado.")
    data.mkdir(parents=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    files = {}
    meta = lambda name: {k: splits[name][k] for k in ("window_id", "participant_id", "segment_id", "frame_start", "frame_end", "y", "X")}
    for name, payload in (("train_original", {"sequences": sequences["train"], **meta("train")}),
                          ("train_overlap", {"sequences": overlap["sequences"], "window_id": overlap["window_id"], "participant_id": overlap["participant_id"], "y": overlap["y"], "X": overlap["X"]}),
                          ("validation", {"sequences": sequences["validation"], **meta("validation")}),
                          ("test", {"sequences": sequences["test"], **meta("test")})):
        path = data / f"sequences_{name}.npz"
        save_npz(path, payload)
        files[name] = {"file": path.name, "sha256": digest(path), "windows": int(len(payload["y"]))}
    net = make_network_param_count()
    manifest = {"schema_version": 1, "experiment_id": "cnn1d_v1", "frozen_at_utc": utcnow(),
                "stage": "protocol_frozen_before_any_training", "classes_in_metric_order": CLASSES,
                "config": CONFIG, "network_trainable_parameters": net,
                "rf_reference": {"note": "RF frozen; numbers read from its own metric files, never retrained here",
                                 "rf_params": RF_PARAMS, "files_sha256": _rf_files(data_root)},
                "sources_sha256": {k: digest(v) for k, v in src.items()},
                "sources_relative": {k: v.relative_to(data_root).as_posix() for k, v in src.items()},
                "feature_names": list(FEATURE_NAMES), "aggregations": list(AGGREGATIONS),
                "sequence_files": files, "consistency_proof": consistency, "overlap_build": overlap_stats,
                "test_policy": "test sequences were rebuilt and checked against stored X at freeze (features only, no model, no labels used for any decision); they are loaded again only by the test phase, once",
                "splits_windows": {n: int(len(splits[n]["y"])) for n in splits},
                "python": platform.python_version(),
                "packages": {p: version(p) for p in ("numpy", "scikit-learn", "torch", "joblib")},
                "code_sha256": {p: digest(root / p) for p in CODE_FILES}}
    save_json(manifest_path, manifest, exclusive=True)
    save_json(data / "freeze_receipt.json", {"manifest_sha256": digest(manifest_path), "frozen_at_utc": utcnow(),
                                             "rf_protected_hashes": _rf_files(data_root)}, exclusive=True)
    return {"consistency": consistency, "overlap": overlap_stats, "files": files, "parameters": net}


def make_network_param_count():
    return parameter_count(make_network())


def _variant_data(data, manifest, variant):
    name = "train_overlap" if variant == "CNN-A" else "train_original"
    train = _load_sequences(data, manifest, name)
    return train["sequences"], encode(train["y"])


def train_validate(root, data_root=None, epochs=None, seeds=None):
    torch = _torch()
    root, data, manifest = _load_frozen(root, data_root)
    if (data / "selected_configuration.json").exists() or (data / "validation_metrics.json").exists():
        raise FileExistsError("CNN já treinada; criar outra rodada em vez de sobrescrever.")
    if (data / "test_started.json").exists():
        raise FileExistsError("Teste já iniciado.")
    validation = _load_sequences(data, manifest, "validation")
    train_original = _load_sequences(data, manifest, "train_original")
    y_val = np.asarray([str(v) for v in validation["y"]])
    dummy = DummyClassifier(strategy="most_frequent").fit(train_original["X"], train_original["y"])
    dummy_val = metrics(y_val, dummy.predict(validation["X"]))
    (data / "models").mkdir()
    runs, rows = {}, []
    for variant in ("CNN-A", "CNN-B"):
        seq, y_idx = _variant_data(data, manifest, variant)
        mean, std = standardize_stats(seq)
        x_train, x_val = prepare_input(seq, mean, std), prepare_input(validation["sequences"], mean, std)
        runs[variant] = []
        for seed in (seeds if seeds is not None else CONFIG["seeds"]):
            model, seconds, loss = train_one(x_train, y_idx, seed, epochs)
            pred = np.asarray([CLASSES[i] for i in predict(model, x_val)])
            m = metrics(y_val, pred)
            path = data / "models" / f"{variant}_seed{seed}.pt"
            torch.save({"state_dict": model.state_dict(), "mean": mean, "std": std}, path)
            runs[variant].append({"seed": seed, "train_seconds": seconds, "final_train_loss": loss,
                                  "n_train_windows": int(len(y_idx)), "model_sha256": digest(path), **m})
            rows += [{"variant": variant, "seed": seed, "window_id": str(w), "true": str(t), "predicted": str(p)}
                     for w, t, p in zip(validation["window_id"], y_val, pred)]
    summary = {v: {"macro_f1_mean": float(np.mean([r["macro_f1"] for r in rs])), "macro_f1_std": float(np.std([r["macro_f1"] for r in rs])),
                   "accuracy_mean": float(np.mean([r["accuracy"] for r in rs])), "accuracy_std": float(np.std([r["accuracy"] for r in rs])),
                   "train_seconds_total": float(sum(r["train_seconds"] for r in rs)),
                   "at_or_below_dummy": bool(np.mean([r["macro_f1"] for r in rs]) <= dummy_val["macro_f1"])}
               for v, rs in runs.items()}
    result = {"split": "validation", "dummy": dummy_val, "runs": runs, "summary": summary,
              "parameters": make_network_param_count(), "torch_threads": torch.get_num_threads()}
    save_json(data / "validation_metrics.json", result, exclusive=True)
    with (data / "validation_predictions.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    if epochs is None:  # execução real: exploração RF só em validação, nunca teste
        result["exploratory_rf_overlap_validation"] = exploratory_rf(data, manifest, validation, y_val)
        save_json(data / "exploratory_rf_overlap_validation.json", result["exploratory_rf_overlap_validation"], exclusive=True)
    selected = {"frozen_at_utc": utcnow(), "manifest_sha256": digest(root / MANIFEST),
                "validation_metrics_sha256": digest(data / "validation_metrics.json"),
                "model_sha256": {f"{v}_seed{r['seed']}": r["model_sha256"] for v, rs in runs.items() for r in rs},
                "any_variant_at_or_below_dummy": any(s["at_or_below_dummy"] for s in summary.values()),
                "selection_reason": "Single predeclared configuration; no hyperparameter search, no early stopping, test untouched."}
    save_json(data / "selected_configuration.json", selected, exclusive=True)
    return result


def exploratory_rf(data, manifest, validation, y_val):
    """EXPLORATÓRIO (só validação): a RF com as mesmas 36 features, treinada nas janelas sobrepostas."""
    overlap = _load_sequences(data, manifest, "train_overlap")
    train_original = _load_sequences(data, manifest, "train_original")
    out = {"label": "EXPLORATORY - validation only; not part of the predeclared comparison",
           "rf_params": RF_PARAMS, "n_train_windows": int(len(overlap["y"]))}
    for name, table in (("rf_trained_on_overlap", overlap), ("rf_trained_on_original_recomputed", train_original)):
        forest = RandomForestClassifier(**RF_PARAMS).fit(table["X"], table["y"])
        out[name] = metrics(y_val, forest.predict(validation["X"]))
    return out


def final_test(root, data_root=None):
    torch = _torch()
    data = Path(root) / DATA
    if (data / "test_started.json").exists():
        raise FileExistsError("Teste já foi aberto uma vez; não reavaliar.")
    if not (data / "selected_configuration.json").exists():
        raise FileNotFoundError("Sem selected_configuration.json; execute freeze e train antes do teste.")
    root, data, manifest = _load_frozen(root, data_root)
    selected = read_json(data / "selected_configuration.json")
    if selected["manifest_sha256"] != digest(root / MANIFEST):
        raise ValueError("Protocolo mudou após o treino.")
    for key, sha in selected["model_sha256"].items():
        if digest(data / "models" / f"{key}.pt") != sha:
            raise ValueError("Modelo alterado após a validação.")
    save_json(data / "test_started.json", {"started_at_utc": utcnow(),
              "selected_configuration_sha256": digest(data / "selected_configuration.json"), "one_evaluation_only": True}, exclusive=True)
    test = _load_sequences(data, manifest, "test")
    y_test = np.asarray([str(v) for v in test["y"]])
    train_original = _load_sequences(data, manifest, "train_original")
    dummy = DummyClassifier(strategy="most_frequent").fit(train_original["X"], train_original["y"])
    runs, rows = {}, []
    for variant in ("CNN-A", "CNN-B"):
        runs[variant] = []
        for seed in CONFIG["seeds"]:
            blob = torch.load(data / "models" / f"{variant}_seed{seed}.pt", weights_only=False)
            model = make_network()
            model.load_state_dict(blob["state_dict"])
            pred = np.asarray([CLASSES[i] for i in predict(model, prepare_input(test["sequences"], blob["mean"], blob["std"]))])
            runs[variant].append({"seed": seed, **metrics(y_test, pred)})
            rows += [{"variant": variant, "seed": seed, "window_id": str(w), "participant_id": int(p), "true": str(t), "predicted": str(q)}
                     for w, p, t, q in zip(test["window_id"], test["participant_id"], y_test, pred)]
    summary = {}
    for v, rs in runs.items():
        summary[v] = {"macro_f1_mean": float(np.mean([r["macro_f1"] for r in rs])), "macro_f1_std": float(np.std([r["macro_f1"] for r in rs])),
                      "accuracy_mean": float(np.mean([r["accuracy"] for r in rs])), "accuracy_std": float(np.std([r["accuracy"] for r in rs])),
                      "confusion_matrix_sum_over_seeds": np.sum([r["confusion_matrix"] for r in rs], axis=0).tolist()}
    rf_ref = {"test": read_json(Path(data_root or root) / RF_DATA / "test_metrics.json")["random_forest"],
              "validation": read_json(Path(data_root or root) / RF_DATA / "validation_metrics.json")["random_forest"]}
    if _rf_files(data_root or root) != read_json(data / "freeze_receipt.json")["rf_protected_hashes"]:
        raise ValueError("Arquivos da RF congelada mudaram.")
    result = {"split": "test", "evaluated_at_utc": utcnow(), "dummy": metrics(y_test, dummy.predict(test["X"])),
              "runs": runs, "summary": summary, "random_forest_frozen_reference": {k: {m: v[m] for m in ("accuracy", "macro_f1", "confusion_matrix")} for k, v in rf_ref.items()},
              "number_of_final_evaluations": 1}
    save_json(data / "test_metrics.json", result, exclusive=True)
    with (data / "test_predictions.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return result
