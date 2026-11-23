"""Protocolo congelado: baseline, uma floresta, validação e um único teste final."""

from collections import Counter
from importlib.metadata import version
from pathlib import Path
import platform
from time import perf_counter

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

from src.data.acquisition import digest, save_json, utcnow
from src.data.processing_run import protected_hashes, read_json, read_npz, save_npz
from src.data.processing_dataset import write_dicts
from src.data.supervised_processing import check_participant_split
from src.models.inference import make_schema, validate_matrix, load_classifier

SOURCE = Path("data/processed/supervised_preparation/stage4_3_2/human_overlay_review_v1")
DATA = Path("data/processed/experiments/stage5_1/v1")
MODEL = Path("models/stage5_1/rf_v1")
MANIFEST = Path("docs/experiments/stage5_1_v1.json")
CLASSES = ("squats", "bicep_curls", "jumping_jacks")
GROUPS = {0: "train", 1: "train", 2: "train", 5: "train", 8: "train",
          6: "validation", 7: "test", 9: "test", 3: "validation", 4: "test"}
RF_PARAMS = {"n_estimators": 200, "max_depth": 5, "min_samples_split": 6,
             "min_samples_leaf": 3, "max_features": "sqrt", "class_weight": "balanced",
             "bootstrap": True, "random_state": 42, "n_jobs": 1, "criterion": "gini"}


def audit_candidates(table, all_windows):
    validate_matrix(table["X"], table["feature_names"], make_schema())
    if not table["X_valid"].all() or np.any(table["label_status"] == "needs_review"):
        raise ValueError("Candidatas contêm ausências ou rótulos incertos.")
    if set(table["y"].tolist()) != set(CLASSES):
        raise ValueError("Classes inesperadas.")
    people = check_participant_split(table)
    if people != GROUPS:
        raise ValueError("Divisão por participante diverge da proposta auditada.")
    ids = table["window_id"].tolist()
    if len(ids) != len(set(ids)):
        raise ValueError("Janelas duplicadas.")
    eligible = (all_windows["label_status"] != "needs_review") & all_windows["valid"].all(axis=1)
    if ids != all_windows["window_id"][eligible].tolist():
        raise ValueError("Seleção não corresponde exatamente às janelas completas elegíveis.")
    for key, original in (("X", "values"), ("X_valid", "valid"), ("y", "exercise"),
                          *[(k, k) for k in ("participant_id", "split", "segment_id", "session", "frame_start", "frame_end", "timestamp_start_msec", "timestamp_end_msec")]):
        if not np.array_equal(table[key], all_windows[original][eligible]):
            raise ValueError("Valores/identidades divergem da consolidação.")
    for segment in np.unique(table["segment_id"]):
        rows = np.flatnonzero(table["segment_id"] == segment)
        if (len(set(table["y"][rows])) != 1 or len(set(table["participant_id"][rows])) != 1
                or len(set(table["split"][rows])) != 1):
            raise ValueError("Identidade conflitante no mesmo segmento.")
        ordered = rows[np.argsort(table["frame_start"][rows])]
        if len(ordered) > 1 and np.any(table["frame_start"][ordered[1:]] <= table["frame_end"][ordered[:-1]]):
            raise ValueError("Janelas sobrepostas no mesmo segmento.")
    distribution = {}
    for group in ("train", "validation", "test"):
        select = table["split"] == group
        per_class = {}
        for cls in CLASSES:
            rows = select & (table["y"] == cls)
            if not rows.any():
                raise ValueError(f"Ausência de classe: {group}/{cls}.")
            per_class[cls] = {"windows": int(rows.sum()), "segments": len(set(table["segment_id"][rows])),
                              "participants": sorted(set(table["participant_id"][rows].tolist()))}
        distribution[group] = {"windows": int(select.sum()), "participants": sorted(set(table["participant_id"][select].tolist())),
                               "segments": len(set(table["segment_id"][select])), "by_class": per_class}
    return distribution


def freeze(root):
    root = Path(root)
    if any((root / p).exists() for p in (DATA, MODEL, MANIFEST)):
        raise FileExistsError("Experimento v1 já existe; não sobrescrever nem reabrir teste.")
    update = read_json(root / SOURCE / "overlay_review_update.json")
    human = update["human_report"]
    if digest(root / human["path"]) != human["sha256"]:
        raise ValueError("Revisão humana mais recente alterada.")
    for name, receipt in update["new_files"].items():
        if digest(root / SOURCE / name) != receipt["sha256"]:
            raise ValueError("Dados mais recentes divergem do recibo.")
    validation = read_json(root / SOURCE / "validation.json")
    for name, sha in validation["new_files_sha256"].items():
        if digest(root / SOURCE / name) != sha:
            raise ValueError("Artefato da revisão mais recente foi alterado.")
    table = read_npz(root / SOURCE / "candidates_complete_case.npz")
    all_windows = read_npz(root / SOURCE / "window_features.npz")
    distribution = audit_candidates(table, all_windows)
    if len(table["X"]) != 282:
        raise ValueError("Esperadas 282 janelas; alteração exige outro experimento.")
    offline = read_json(root / ".local/stage5_1_offline_wheels/provenance.json")
    print("Freezing data and protecting historical sources before any fitting.", flush=True)
    before = protected_hashes(root, root / DATA)
    for path in (root / "models").rglob("*"):
        if path.is_file():
            before[path.relative_to(root).as_posix()] = digest(path)
    (root / DATA).mkdir(parents=True)
    (root / MODEL).mkdir(parents=True)
    (root / MANIFEST).parent.mkdir(parents=True, exist_ok=True)
    save_json(root / MODEL / "feature_schema.json", make_schema(), exclusive=True)
    splits = {}
    for group in ("train", "validation", "test"):
        select = table["split"] == group
        subset = {k: (v.copy() if k == "feature_names" else v[select].copy()) for k, v in table.items()}
        path = root / DATA / f"{group}.npz"
        save_npz(path, subset)
        splits[group] = {"path": path.relative_to(root).as_posix(), "sha256": digest(path),
                         "window_ids": subset["window_id"].tolist(), **distribution[group]}
    packages = {p: version(p) for p in ("numpy", "scikit-learn", "scipy", "joblib", "threadpoolctl", "narwhals", "cloudpickle")}
    limitations = ["Only ten people; windows of one segment/person are dependent, not independent statistical replicates.",
        "205 eligible windows retain pending individual overlay review; original clips approved and numerical masks passed; not automatically approved here.",
        "Jumping-jack validation represents only participant 6; test jumping jacks only participants 4 and 9.",
        "Hand cropping and the historical w20-row027 tracking caveat remain; scores are not biomechanical accuracy.",
        "82 approved clips yield 75 segments in the complete-case experiment; 34 uncertain and 12 incomplete windows excluded.",
        "Short annotated exercise interiors only; no rest/transition/unknown class and no continuous-video claim.",
        "Causal torso anchor resets on annotated segment boundaries; deployment reset policy not yet validated."]
    manifest = {"schema_version": 1, "experiment_id": "stage5_1_v1", "frozen_at_utc": utcnow(),
        "stage": "data_and_protocol_frozen_before_fitting", "source": {"path": (SOURCE / "candidates_complete_case.npz").as_posix(),
        "sha256": digest(root / SOURCE / "candidates_complete_case.npz"), "human_review": human},
        "source_all_windows_sha256": digest(root / SOURCE / "window_features.npz"),
        "classes_in_metric_order": CLASSES, "seed": 42, "splits": splits, "participant_overlap": False,
        "split_decision": "Adopt p3 validation and p4 test for this experiment; all eight historical participant groups preserved.",
        "feature_schema": {"path": (MODEL / "feature_schema.json").as_posix(), "sha256": digest(root / MODEL / "feature_schema.json")},
        "eligibility": "all 36 features finite and valid; label_status != needs_review; no new criteria selected from validation/test outcomes",
        "individual_overlay_status_counts": dict(Counter(table["pose_visual_review_status"].tolist())),
        "rf_candidates_predeclared": [RF_PARAMS], "selection": "one conservative configuration, no search; no refit on validation",
        "baseline": {"strategy": "most_frequent"}, "preprocessing": {"imputation": False, "scaling": False},
        "test_policy": "single final evaluation per estimator after selected_configuration.json; test_started.json forbids re-evaluation",
        "python": platform.python_version(), "packages": packages, "offline_installation": offline,
        "new_download_bytes": 0, "limitations": limitations,
        "code_sha256": {p: digest(root / p) for p in ("src/models/first_experiment.py", "src/models/inference.py", "scripts/train_first_classifier.py")}}
    save_json(root / MANIFEST, manifest, exclusive=True)
    save_json(root / DATA / "freeze_receipt.json", {"manifest_sha256": digest(root / MANIFEST), "protected_history": before}, exclusive=True)
    return manifest


def load_split(root, name, manifest):
    receipt = manifest["splits"][name]
    if digest(root / receipt["path"]) != receipt["sha256"]:
        raise ValueError("Conjunto congelado foi alterado.")
    return read_npz(root / receipt["path"])


def metrics(y, predicted):
    return {"class_order": CLASSES, "accuracy": float(accuracy_score(y, predicted)),
            "macro_f1": float(f1_score(y, predicted, labels=CLASSES, average="macro", zero_division=0)),
            "classification_report": classification_report(y, predicted, labels=CLASSES, target_names=CLASSES,
                                                           output_dict=True, zero_division=0),
            "confusion_matrix": confusion_matrix(y, predicted, labels=CLASSES).tolist(),
            "matrix_convention": "rows=true, columns=predicted; explicit class_order", "unit": "window; not independent people"}


def save_predictions(path, table, dummy, forest):
    rows = [{"window_id": str(table["window_id"][i]), "participant_id": int(table["participant_id"][i]),
             "segment_id": str(table["segment_id"][i]), "true": str(table["y"][i]),
             "dummy": str(dummy[i]), "random_forest": str(forest[i])} for i in range(len(dummy))]
    write_dicts(path, rows, tuple(rows[0]))


def train_validate(root):
    root = Path(root)
    manifest = read_json(root / MANIFEST)
    if digest(root / MANIFEST) != read_json(root / DATA / "freeze_receipt.json")["manifest_sha256"]:
        raise ValueError("Manifesto congelado alterado.")
    if (root / DATA / "selected_configuration.json").exists() or (root / MODEL / "random_forest.joblib").exists():
        raise FileExistsError("Modelo já treinado; criar outra rodada em vez de sobrescrever.")
    train, validation = load_split(root, "train", manifest), load_split(root, "validation", manifest)
    baseline = DummyClassifier(strategy="most_frequent")
    forest = RandomForestClassifier(**manifest["rf_candidates_predeclared"][0])
    start = perf_counter()
    baseline.fit(train["X"], train["y"])
    forest.fit(train["X"], train["y"])
    fit_seconds = perf_counter() - start
    dummy_pred, forest_pred = baseline.predict(validation["X"]), forest.predict(validation["X"])
    result = {"split": "validation", "dummy": metrics(validation["y"], dummy_pred),
              "random_forest": metrics(validation["y"], forest_pred), "fit_seconds": fit_seconds}
    save_json(root / DATA / "validation_metrics.json", result, exclusive=True)
    save_predictions(root / DATA / "validation_predictions.csv", validation, dummy_pred, forest_pred)
    joblib.dump(forest, root / MODEL / "random_forest.joblib", compress=3)
    joblib.dump(baseline, root / MODEL / "dummy.joblib", compress=3)
    receipt = {"experiment_manifest_sha256": digest(root / MANIFEST), "packages": manifest["packages"],
        "classes": forest.classes_.tolist(), "n_features": int(forest.n_features_in_), "parameters": forest.get_params(),
        "files": {name: {"sha256": digest(root / MODEL / name), "size_bytes": (root / MODEL / name).stat().st_size}
                  for name in ("random_forest.joblib", "dummy.joblib", "feature_schema.json")}}
    save_json(root / MODEL / "artifact_receipt.json", receipt, exclusive=True)
    predictor = load_classifier(root / MODEL)
    if not np.array_equal(predictor.predict(validation["X"], feature_names=validation["feature_names"]), forest_pred):
        raise ValueError("Serialização alterou previsões na validação.")
    selected = {"frozen_at_utc": utcnow(), "manifest_sha256": digest(root / MANIFEST),
        "validation_metrics_sha256": digest(root / DATA / "validation_metrics.json"),
        "artifact_receipt_sha256": digest(root / MODEL / "artifact_receipt.json"),
        "model_sha256": digest(root / MODEL / "random_forest.joblib"), "parameters": forest.get_params(),
        "selection_reason": "Only predeclared configuration; no hyperparameter search, test untouched and no train+validation refit."}
    save_json(root / DATA / "selected_configuration.json", selected, exclusive=True)
    return result


def final_test(root):
    root = Path(root)
    selected = read_json(root / DATA / "selected_configuration.json")
    manifest = read_json(root / MANIFEST)
    if selected["manifest_sha256"] != digest(root / MANIFEST) or selected["model_sha256"] != digest(root / MODEL / "random_forest.joblib"):
        raise ValueError("Modelo ou protocolo mudou após congelamento.")
    if selected["artifact_receipt_sha256"] != digest(root / MODEL / "artifact_receipt.json"):
        raise ValueError("Recibo do modelo alterado.")
    save_json(root / DATA / "test_started.json", {"started_at_utc": utcnow(),
        "selected_configuration_sha256": digest(root / DATA / "selected_configuration.json"),
        "one_evaluation_only": True}, exclusive=True)
    test = load_split(root, "test", manifest)
    predictor = load_classifier(root / MODEL)
    receipt = read_json(root / MODEL / "artifact_receipt.json")
    if digest(root / MODEL / "dummy.joblib") != receipt["files"]["dummy.joblib"]["sha256"]:
        raise ValueError("Baseline alterado.")
    baseline = joblib.load(root / MODEL / "dummy.joblib")
    dummy_pred = baseline.predict(test["X"])
    forest_pred = predictor.predict(test["X"], feature_names=test["feature_names"])
    result = {"split": "test", "evaluated_at_utc": utcnow(), "dummy": metrics(test["y"], dummy_pred),
              "random_forest": metrics(test["y"], forest_pred), "configuration_frozen_before_test": True,
              "number_of_final_evaluations_per_estimator": 1}
    save_json(root / DATA / "test_metrics.json", result, exclusive=True)
    save_predictions(root / DATA / "test_predictions.csv", test, dummy_pred, forest_pred)
    return result
