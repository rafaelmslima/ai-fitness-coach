"""Contratos de treino e inferência; teste reservado real nunca é reavaliado aqui."""

from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.ensemble import RandomForestClassifier

from src.data.acquisition import digest, save_json
from src.data.processing_run import read_json, read_npz
from src.models.first_experiment import (CLASSES, DATA, GROUPS, MANIFEST, MODEL,
    RF_PARAMS, audit_candidates, final_test, load_split, metrics)
from src.models.inference import FeatureClassifier, load_classifier, make_schema, validate_matrix


def names():
    return [c["name"] for c in make_schema()["columns"]]


def test_schema_is_ordered_36_columns_with_units_and_no_identity_features():
    schema = make_schema()
    assert len(names()) == len(set(names())) == 36
    assert names()[:4] == [f"left_knee_angle_deg__{s}" for s in ("mean", "std", "min", "max")]
    assert schema["columns"][0]["unit"] == "degrees"
    assert schema["columns"][-1]["unit"] == "reference_torso_lengths_per_second"
    assert not any(n in names() for n in ["exercise", "participant_id", "session", "split"])
    assert schema["window_policy"]["std_ddof"] == 0


@pytest.mark.parametrize("problem", ["nan", "inf", "integer", "boolean", "object", "wrong_columns", "one_dimensional", "empty", "reordered", "duplicate_names"])
def test_inference_rejects_invalid_matrix_or_unproven_column_order(problem):
    X, order = np.ones((2, 36)), names()
    if problem == "nan": X[0, 0] = np.nan
    elif problem == "inf": X[0, 0] = np.inf
    elif problem == "integer": X = X.astype(int)
    elif problem == "boolean": X = X.astype(bool)
    elif problem == "object": X = X.astype(object)
    elif problem == "wrong_columns": X = X[:, :-1]
    elif problem == "one_dimensional": X = X[0]
    elif problem == "empty": X = X[:0]
    elif problem == "reordered": order = order[::-1]
    else: order[0] = order[1]
    with pytest.raises(ValueError):
        validate_matrix(X, order, make_schema())


@pytest.fixture
def candidate_tables():
    people = np.repeat(list(GROUPS), 3)
    y = np.tile(CLASSES, 10)
    n = len(people)
    ids = np.array([f"p{p}-{cls}:100-129" for p, cls in zip(people, y)])
    table = {"X": np.ones((n, 36)), "X_valid": np.ones((n, 36), bool), "y": y,
        "feature_names": np.array(names()), "participant_id": people,
        "split": np.array([GROUPS[int(p)] for p in people]), "window_id": ids,
        "segment_id": np.array([f"p{p}-{cls}" for p, cls in zip(people, y)]),
        "session": np.array([f"p{p}" for p in people]), "frame_start": np.full(n, 100), "frame_end": np.full(n, 129),
        "timestamp_start_msec": np.full(n, 1000.), "timestamp_end_msec": np.full(n, 2000.),
        "label_status": np.full(n, "segment_label_candidate")}
    all_windows = {k: v.copy() for k, v in table.items() if k not in ("X", "X_valid", "y")}
    all_windows.update(values=table["X"].copy(), valid=table["X_valid"].copy(), exercise=y.copy())
    return table, all_windows


def test_participant_split_covers_all_classes_and_preserves_people(candidate_tables):
    table, full = candidate_tables
    d = audit_candidates(table, full)
    assert d["train"]["participants"] == [0, 1, 2, 5, 8]
    assert d["validation"]["participants"] == [3, 6]
    assert d["test"]["participants"] == [4, 7, 9]


def test_participant_leakage_is_rejected_before_fit(candidate_tables):
    table, full = candidate_tables
    table["split"][0] = "test"
    with pytest.raises(ValueError, match="Vazamento"):
        audit_candidates(table, full)


def test_uncertain_labels_are_not_accepted_as_complete_candidates(candidate_tables):
    table, full = candidate_tables
    table["label_status"] = table["label_status"].astype("U40")
    table["label_status"][0] = "needs_review"
    with pytest.raises(ValueError, match="incertos"):
        audit_candidates(table, full)


def test_missing_class_in_a_group_is_rejected(candidate_tables):
    table, full = candidate_tables
    keep = ~((table["split"] == "validation") & (table["y"] == "jumping_jacks"))
    table = {k: (v if k == "feature_names" else v[keep]) for k, v in table.items()}
    full = {k: (v if k == "feature_names" else v[keep]) for k, v in full.items()}
    with pytest.raises(ValueError, match="Ausência de classe"):
        audit_candidates(table, full)


def test_metrics_keep_true_prediction_orientation_and_explicit_class_order():
    result = metrics(np.array(["squats", "squats", "bicep_curls", "jumping_jacks"]),
                     np.array(["squats", "bicep_curls", "bicep_curls", "jumping_jacks"]))
    assert result["confusion_matrix"] == [[1, 1, 0], [0, 1, 0], [0, 0, 1]]
    assert result["accuracy"] == .75
    assert result["classification_report"]["squats"]["recall"] == .5


def test_fixed_seed_reproduces_a_forest_and_joblib_inference(tmp_path):
    # Dados artificiais somente deste teste unitário; não entram no MM-Fit.
    rng = np.random.default_rng(20)
    X = rng.normal(size=(60, 36))
    y = np.tile(CLASSES, 20)
    a = RandomForestClassifier(**{**RF_PARAMS, "n_estimators": 12}).fit(X, y)
    b = RandomForestClassifier(**{**RF_PARAMS, "n_estimators": 12}).fit(X, y)
    assert np.array_equal(a.predict(X), b.predict(X))
    joblib.dump(a, tmp_path / "random_forest.joblib")
    save_json(tmp_path / "feature_schema.json", make_schema(), exclusive=True)
    save_json(tmp_path / "artifact_receipt.json", {"packages": {"scikit-learn": version("scikit-learn")},
        "files": {name: {"sha256": digest(tmp_path / name)} for name in ["random_forest.joblib", "feature_schema.json"]}}, exclusive=True)
    predictor = load_classifier(tmp_path)
    assert np.array_equal(predictor.predict(X.astype(np.float32), feature_names=names()), a.predict(X))
    with (tmp_path / "random_forest.joblib").open("ab") as stream: stream.write(b"corruption")
    with pytest.raises(ValueError, match="Integridade"):
        load_classifier(tmp_path)


def test_changed_frozen_split_cannot_be_loaded(tmp_path):
    p = tmp_path / "validation.npz"
    p.write_bytes(b"original")
    manifest = {"splits": {"validation": {"path": p.name, "sha256": digest(p)}}}
    p.write_bytes(b"changed")
    with pytest.raises(ValueError, match="congelado"):
        load_split(tmp_path, "validation", manifest)


def test_real_artifact_reproduces_recorded_validation_only():
    import csv
    root = Path(__file__).resolve().parents[1]
    path = root / DATA / "validation_predictions.csv"
    if not path.exists():
        pytest.skip("Requer artefato local treinado; não utiliza o teste reservado.")
    records = list(csv.DictReader(path.open(encoding="utf8")))
    data = load_split(root, "validation", read_json(root / MANIFEST))
    predicted = load_classifier(root / MODEL).predict(data["X"], feature_names=data["feature_names"])
    assert predicted.tolist() == [r["random_forest"] for r in records]


def test_second_final_evaluation_is_blocked_before_reading_test(tmp_path, monkeypatch):
    from src.models import first_experiment
    (tmp_path / MANIFEST).parent.mkdir(parents=True)
    save_json(tmp_path / MANIFEST, {"splits": {}})
    (tmp_path / MODEL).mkdir(parents=True)
    (tmp_path / MODEL / "random_forest.joblib").write_bytes(b"not loaded in this test")
    save_json(tmp_path / MODEL / "artifact_receipt.json", {})
    (tmp_path / DATA).mkdir(parents=True)
    save_json(tmp_path / DATA / "selected_configuration.json", {
        "manifest_sha256": digest(tmp_path / MANIFEST),
        "model_sha256": digest(tmp_path / MODEL / "random_forest.joblib"),
        "artifact_receipt_sha256": digest(tmp_path / MODEL / "artifact_receipt.json")})
    save_json(tmp_path / DATA / "test_started.json", {"already_evaluated": True})
    def forbidden(*args):
        pytest.fail("Uma segunda avaliação não pode sequer carregar o teste.")
    monkeypatch.setattr(first_experiment, "load_split", forbidden)
    with pytest.raises(FileExistsError):
        final_test(tmp_path)
