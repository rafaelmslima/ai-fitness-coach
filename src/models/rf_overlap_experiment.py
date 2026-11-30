"""Experimento 2 (RF com janelas sobrepostas): freeze, train (validação) e test (uma única vez).

A RF tem exatamente os parâmetros da RF congelada; só o conjunto de treino muda (734 janelas
sobrepostas dos mesmos segmentos de treino revisados). Validação e teste são os originais.
"""
from importlib.metadata import version
from math import comb
from pathlib import Path
import csv
import platform

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier

from src.data.acquisition import digest, save_json, utcnow
from src.models.cnn_experiment import CLASSES, RF_DATA, RF_PARAMS, metrics, read_json, read_npz

DATA = Path("data/processed/experiments/rf_overlap/v1")
MANIFEST = Path("docs/experiments/rf_overlap_v1.json")
CNN_DATA = Path("data/processed/experiments/cnn1d/v1")
TRAIN_OVERLAP = CNN_DATA / "sequences_train_overlap.npz"
EXPLORATORY = CNN_DATA / "exploratory_rf_overlap_validation.json"
CNN_PREDICTIONS = CNN_DATA / "test_predictions.csv"
CODE_FILES = ("src/models/rf_overlap_experiment.py", "scripts/train_rf_overlap.py",
              "src/models/cnn_experiment.py", "src/models/first_experiment.py")
SECONDARY_SEEDS = (0, 1, 2, 3, 4)
PRIMARY_SEED = 42
BOOTSTRAP_REPS = 10_000
BOOTSTRAP_SEED = 0


# ----------------------------------------------------------------------------- estatística
def mcnemar_exact(correct_a, correct_b):
    """McNemar exato (bilateral). Só A acerta = b, só B acerta = c; p = min(1, 2*P(X<=min(b,c))), X~Bin(b+c, 1/2)."""
    a, b = np.asarray(correct_a, bool), np.asarray(correct_b, bool)
    only_a, only_b = int(np.sum(a & ~b)), int(np.sum(~a & b))
    n = only_a + only_b
    if n == 0:
        return {"only_a_correct": 0, "only_b_correct": 0, "p_value": 1.0}
    tail = sum(comb(n, k) for k in range(min(only_a, only_b) + 1)) / 2 ** n
    return {"only_a_correct": only_a, "only_b_correct": only_b, "p_value": float(min(1.0, 2 * tail))}


def _macro_f1_from_counts(cm):
    """cm (..., k, k), linhas = verdadeiro. F1 = 2tp/(2tp+fp+fn), 0 se o denominador for 0 (como o sklearn)."""
    tp = np.diagonal(cm, axis1=-2, axis2=-1).astype(float)
    denom = cm.sum(axis=-1) + cm.sum(axis=-2)
    f1 = np.divide(2 * tp, denom, out=np.zeros_like(tp), where=denom > 0)
    return f1.mean(axis=-1)


def _segment_confusions(y, pred, segments, order):
    index = {c: i for i, c in enumerate(CLASSES)}
    pos = {s: i for i, s in enumerate(order)}
    out = np.zeros((len(order), len(CLASSES), len(CLASSES)), dtype=np.int64)
    for t, p, s in zip(y, pred, segments):
        out[pos[s], index[str(t)], index[str(p)]] += 1
    return out


def segment_bootstrap(y, pred_a, pred_b, segments, reps=BOOTSTRAP_REPS, seed=BOOTSTRAP_SEED):
    """IC 95% (percentil) da diferença A - B em macro F1 e acurácia, sorteando SEGMENTOS com reposição."""
    y, pred_a, pred_b, segments = (np.asarray(v) for v in (y, pred_a, pred_b, segments))
    order = list(dict.fromkeys(segments.tolist()))
    ca, cb = (_segment_confusions(y, p, segments, order) for p in (pred_a, pred_b))
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(order), size=(reps, len(order)))
    sa, sb = ca[pick].sum(axis=1), cb[pick].sum(axis=1)

    def acc(s):
        return np.trace(s, axis1=-2, axis2=-1) / s.sum(axis=(-2, -1))

    def interval(d):
        return [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))]

    f1_diff = _macro_f1_from_counts(sa) - _macro_f1_from_counts(sb)
    acc_diff = acc(sa) - acc(sb)
    return {"reps": reps, "seed": seed, "n_segments": len(order), "unit_resampled": "segment (all its windows together)",
            "macro_f1_diff": {"observed": float(_macro_f1_from_counts(ca.sum(axis=0)) - _macro_f1_from_counts(cb.sum(axis=0))),
                              "ci95": interval(f1_diff)},
            "accuracy_diff": {"observed": float(acc(ca.sum(axis=0)) - acc(cb.sum(axis=0))), "ci95": interval(acc_diff)}}


def compare(y, segments, pred_a, pred_b, label):
    y, pred_a, pred_b = (np.asarray(v) for v in (y, pred_a, pred_b))
    return {"comparison": label, "mcnemar_exact": mcnemar_exact(pred_a == y, pred_b == y),
            "segment_bootstrap": segment_bootstrap(y, pred_a, pred_b, segments)}


def majority_vote(per_seed, tie_break_row=0):
    """per_seed: lista de arrays de rótulos (um por semente). Empate entre vencedores -> rótulo da linha `tie_break_row`."""
    stack = np.asarray(per_seed)
    out = []
    for column in stack.T:
        counts = {c: int(np.sum(column == c)) for c in set(column.tolist())}
        top = max(counts.values())
        winners = sorted(c for c, n in counts.items() if n == top)
        out.append(column[tie_break_row] if len(winners) > 1 and column[tie_break_row] in winners else winners[0])
    return np.asarray(out)


# ----------------------------------------------------------------------------- arquivos
def _sources(root, data_root):
    root, data_root = Path(root), Path(data_root)
    return {"train_overlap": root / TRAIN_OVERLAP, "exploratory_validation": root / EXPLORATORY,
            "validation": data_root / RF_DATA / "validation.npz", "test": data_root / RF_DATA / "test.npz",
            "frozen_rf_test_predictions": data_root / RF_DATA / "test_predictions.csv",
            "frozen_rf_test_metrics": data_root / RF_DATA / "test_metrics.json",
            "cnn_test_predictions": root / CNN_PREDICTIONS}


def _load_frozen(root):
    root = Path(root)
    manifest_path, receipt_path = root / MANIFEST, root / DATA / "freeze_receipt.json"
    if not manifest_path.exists() or not receipt_path.exists():
        raise FileNotFoundError("Experimento não congelado; execute a fase freeze primeiro.")
    manifest = read_json(manifest_path)
    if digest(manifest_path) != read_json(receipt_path)["manifest_sha256"]:
        raise ValueError("Manifesto congelado alterado.")
    for name, sha in manifest["code_sha256"].items():
        if digest(root / name) != sha:
            raise ValueError(f"Código alterado após o congelamento: {name}")
    return manifest


def _verified(root, data_root, manifest, name):
    path = _sources(root, data_root)[name]
    if digest(path) != manifest["sources_sha256"][name]:
        raise ValueError(f"Arquivo alterado após o congelamento: {name}")
    return path


def freeze(root, data_root=None):
    root = Path(root)
    data_root = Path(data_root or root)
    if (root / MANIFEST).exists() or (root / DATA).exists():
        raise FileExistsError("Experimento RF-overlap v1 já existe; não sobrescrever.")
    src = _sources(root, data_root)
    train = read_npz(src["train_overlap"])
    if (len(train["y"]) != 734 or train["X"].shape != (734, 36)
            or set(map(int, np.unique(train["participant_id"]))) != {0, 1, 2, 5, 8}):
        raise ValueError("Treino sobreposto inesperado.")
    frozen = read_json(data_root / RF_DATA / "selected_configuration.json")["parameters"]
    if any(frozen[k] != v for k, v in RF_PARAMS.items()):
        raise ValueError("RF_PARAMS diverge dos parâmetros da RF congelada.")
    (root / DATA).mkdir(parents=True)
    note = ("Esta variante (RF treinada em janelas sobrepostas) foi escolhida DEPOIS de ver o resultado exploratório na "
            "validação (macro F1 0,976 contra 0,877). Seleção pela validação é permitida; o teste nunca foi usado para isso. "
            "É a terceira abertura do teste no total (RF v1, CNN v1 e esta), cada uma com configuração congelada antes.")
    manifest = {
        "schema_version": 1, "experiment_id": "rf_overlap_v1", "frozen_at_utc": utcnow(),
        "stage": "protocol_frozen_before_any_new_training", "classes_in_metric_order": list(CLASSES),
        "selection_note": note,
        "rf_params_primary": {**RF_PARAMS, "random_state": PRIMARY_SEED},
        "rf_params_identical_to_frozen_rf": True,
        "secondary_seeds": list(SECONDARY_SEEDS),
        "training_data": {"path": TRAIN_OVERLAP.as_posix(), "sha256": digest(src["train_overlap"]), "windows": 734,
                          "participants": [0, 1, 2, 5, 8], "features": 36,
                          "description": "janelas sobrepostas (passo 5 frames) dos mesmos segmentos de treino; contém as 155 originais"},
        "validation_data": {"path": (RF_DATA / "validation.npz").as_posix(), "sha256": digest(src["validation"])},
        "test_data": {"path": (RF_DATA / "test.npz").as_posix(), "sha256": digest(src["test"]), "windows": 82},
        "sources_sha256": {k: digest(v) for k, v in src.items()},
        "primary_metric": "macro F1 no teste da RF-overlap com random_state 42 (acurácia e matriz de confusão como apoio)",
        "secondary": "random_state 0 a 4: média e desvio padrão no teste (variabilidade da floresta)",
        "exploratory_validation_reference": {"macro_f1": 0.9763955342902711, "accuracy": 0.9777777777777777},
        "validation_reproduction_rule": "a validação retreinada deve reproduzir o resultado exploratório; qualquer diferença é relatada",
        "comparisons": {"mcnemar": "exato, bilateral, nas 82 janelas de teste",
                        "bootstrap": f"por segmento, {BOOTSTRAP_REPS} repetições, seed {BOOTSTRAP_SEED}, IC 95% percentil, diferença em macro F1 e acurácia",
                        "pairs": ["RF-overlap (42) vs RF congelada", "RF-overlap (42) vs CNN-A semente 0",
                                  "RF-overlap (42) vs CNN-A voto majoritário das 5 sementes (empate -> semente 0)"]},
        "test_policy": "uma única avaliação; test_started.json impede repetir; sem refit com a validação",
        "production_rf_untouched": "models/stage5_1/rf_v1 não é lido para treino nem modificado",
        "python": platform.python_version(),
        "packages": {p: version(p) for p in ("numpy", "scikit-learn", "joblib")},
        "code_sha256": {p: digest(root / p) for p in CODE_FILES},
    }
    save_json(root / MANIFEST, manifest, exclusive=True)
    save_json(root / DATA / "freeze_receipt.json", {"manifest_sha256": digest(root / MANIFEST), "frozen_at_utc": utcnow()}, exclusive=True)
    return manifest


def train_validate(root, data_root=None):
    root = Path(root)
    data_root = Path(data_root or root)
    manifest = _load_frozen(root)
    data = root / DATA
    if (data / "selected_configuration.json").exists() or (data / "models").exists():
        raise FileExistsError("Já treinado; não sobrescrever.")
    train = read_npz(_verified(root, data_root, manifest, "train_overlap"))
    val = read_npz(_verified(root, data_root, manifest, "validation"))
    y_val = np.asarray([str(v) for v in val["y"]])
    (data / "models").mkdir(parents=True)
    dummy = DummyClassifier(strategy="most_frequent").fit(train["X"], train["y"])
    joblib.dump(dummy, data / "models" / "dummy.joblib", compress=3)
    runs, hashes = {}, {}
    for seed in (PRIMARY_SEED, *SECONDARY_SEEDS):
        forest = RandomForestClassifier(**{**RF_PARAMS, "random_state": seed}).fit(train["X"], train["y"])
        path = data / "models" / f"rf_overlap_seed{seed}.joblib"
        joblib.dump(forest, path, compress=3)
        hashes[f"rf_overlap_seed{seed}"] = digest(path)
        runs[str(seed)] = metrics(y_val, forest.predict(val["X"]))
    explor = read_json(_verified(root, data_root, manifest, "exploratory_validation"))["rf_trained_on_overlap"]
    primary = runs[str(PRIMARY_SEED)]
    reproduced = primary["confusion_matrix"] == explor["confusion_matrix"] and abs(primary["macro_f1"] - explor["macro_f1"]) < 1e-12
    secondary = [runs[str(s)] for s in SECONDARY_SEEDS]
    result = {"split": "validation", "primary_seed42": primary, "dummy": metrics(y_val, dummy.predict(val["X"])),
              "secondary_seeds": {str(s): runs[str(s)] for s in SECONDARY_SEEDS},
              "secondary_summary": {k: {"mean": float(np.mean([r[k] for r in secondary])), "std": float(np.std([r[k] for r in secondary]))}
                                    for k in ("macro_f1", "accuracy")},
              "reproduces_exploratory": bool(reproduced), "exploratory_reference": explor}
    save_json(data / "validation_metrics.json", result, exclusive=True)
    save_json(data / "selected_configuration.json", {
        "frozen_at_utc": utcnow(), "manifest_sha256": digest(root / MANIFEST),
        "validation_metrics_sha256": digest(data / "validation_metrics.json"),
        "model_sha256": {**hashes, "dummy": digest(data / "models" / "dummy.joblib")},
        "selection_reason": "Única configuração predeclarada; sem busca; sem refit com a validação."}, exclusive=True)
    return result


def _read_rows(path):
    with Path(path).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def final_test(root, data_root=None):
    root = Path(root)
    data_root = Path(data_root or root)
    data = root / DATA
    if (data / "test_started.json").exists():
        raise FileExistsError("Teste já foi aberto uma vez; não reavaliar.")
    if not (data / "selected_configuration.json").exists():
        raise FileNotFoundError("Sem selected_configuration.json; execute freeze e train antes do teste.")
    manifest = _load_frozen(root)
    selected = read_json(data / "selected_configuration.json")
    if selected["manifest_sha256"] != digest(root / MANIFEST):
        raise ValueError("Protocolo mudou após o treino.")
    for key, sha in selected["model_sha256"].items():
        if digest(data / "models" / f"{key}.joblib") != sha:
            raise ValueError("Modelo alterado após a validação.")
    save_json(data / "test_started.json", {"started_at_utc": utcnow(),
              "selected_configuration_sha256": digest(data / "selected_configuration.json"), "one_evaluation_only": True}, exclusive=True)
    test = read_npz(_verified(root, data_root, manifest, "test"))
    y = np.asarray([str(v) for v in test["y"]])
    ids = [str(v) for v in test["window_id"]]
    segments = np.asarray([str(v) for v in test["segment_id"]])
    preds = {s: joblib.load(data / "models" / f"rf_overlap_seed{s}.joblib").predict(test["X"]) for s in (PRIMARY_SEED, *SECONDARY_SEEDS)}
    dummy = joblib.load(data / "models" / "dummy.joblib").predict(test["X"])
    runs = {str(s): metrics(y, preds[s]) for s in SECONDARY_SEEDS}
    summary = {k: {"mean": float(np.mean([r[k] for r in runs.values()])), "std": float(np.std([r[k] for r in runs.values()]))}
               for k in ("macro_f1", "accuracy")}
    # referências lidas dos arquivos congelados (nada é retreinado)
    frozen_rows = {r["window_id"]: r for r in _read_rows(_verified(root, data_root, manifest, "frozen_rf_test_predictions"))}
    frozen_pred = np.asarray([frozen_rows[i]["random_forest"] for i in ids])
    frozen_ref = read_json(_verified(root, data_root, manifest, "frozen_rf_test_metrics"))["random_forest"]
    if abs(metrics(y, frozen_pred)["macro_f1"] - frozen_ref["macro_f1"]) > 1e-12:
        raise ValueError("Previsões da RF congelada não reproduzem suas métricas.")
    cnn_a = {}
    for r in _read_rows(_verified(root, data_root, manifest, "cnn_test_predictions")):
        if r["variant"] == "CNN-A":
            cnn_a.setdefault(int(r["seed"]), {})[r["window_id"]] = r["predicted"]
    cnn_seed0 = np.asarray([cnn_a[0][i] for i in ids])
    cnn_major = majority_vote([np.asarray([cnn_a[s][i] for i in ids]) for s in sorted(cnn_a)])
    primary = preds[PRIMARY_SEED]
    comparisons = [compare(y, segments, primary, frozen_pred, "RF-overlap (seed 42) vs RF congelada"),
                   compare(y, segments, primary, cnn_seed0, "RF-overlap (seed 42) vs CNN-A seed 0"),
                   compare(y, segments, primary, cnn_major, "RF-overlap (seed 42) vs CNN-A voto majoritário (5 sementes, empate -> seed 0)")]
    result = {"split": "test", "evaluated_at_utc": utcnow(), "dummy": metrics(y, dummy), "primary_seed42": metrics(y, primary),
              "secondary_seeds": runs, "secondary_summary": summary,
              "frozen_rf_reference": {m: frozen_ref[m] for m in ("accuracy", "macro_f1", "confusion_matrix")},
              "cnn_a_seed0": metrics(y, cnn_seed0), "cnn_a_majority": metrics(y, cnn_major),
              "comparisons": comparisons, "n_test_windows": len(y), "n_test_segments": len(set(segments.tolist())),
              "number_of_final_evaluations": 1}
    save_json(data / "test_metrics.json", result, exclusive=True)
    with (data / "test_predictions.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["window_id", "participant_id", "segment_id", "true", "dummy", "rf_overlap_seed42", "rf_frozen",
                         "cnn_a_seed0", "cnn_a_majority"] + [f"rf_overlap_seed{s}" for s in SECONDARY_SEEDS])
        for i in range(len(y)):
            writer.writerow([ids[i], int(test["participant_id"][i]), segments[i], y[i], dummy[i], primary[i], frozen_pred[i],
                             cnn_seed0[i], cnn_major[i]] + [preds[s][i] for s in SECONDARY_SEEDS])
    return result
