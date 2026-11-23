"""Inferência isolada: somente atributos ordenados, sem vídeo ou interface."""

from importlib.metadata import version
import json
from pathlib import Path

import numpy as np

from src.data.acquisition import digest
from src.features.extraction import AGGREGATIONS, feature_schema


def make_schema():
    columns = [{"name": f"{base['name']}__{stat}", "base_feature": base["name"],
                "aggregation": stat, "unit": base["unit"], "dtype": "float64"}
               for base in feature_schema() for stat in AGGREGATIONS]
    return {"schema_version": 1, "columns": columns, "n_features": 36,
            "storage_dtype": "float64", "input": "finite floating numpy matrix (N,36), N>0; explicit ordered names required",
            "window_policy": {"frames": 30, "stride": 30, "minimum_valid_fraction": .8, "std_ddof": 0},
            "geometry": "XY in pixels using video resolution; fixed first-valid causal torso reference per segment",
            "metadata_excluded": ["exercise", "participant_id", "session", "segment_id", "split", "frames", "timestamps", "coverage"],
            "missing_policy": "reject; no imputation or scaling", "uses_z": False}


def validate_matrix(X, feature_names, schema):
    expected = [c["name"] for c in schema["columns"]]
    if (schema.get("schema_version") != 1 or schema.get("n_features") != 36
            or len(expected) != 36 or len(set(expected)) != 36
            or expected != [c["name"] for c in make_schema()["columns"]]):
        raise ValueError("Esquema de atributos incompatível.")
    if list(feature_names) != expected:
        raise ValueError("Nomes ou ordem das colunas divergentes do esquema.")
    if not isinstance(X, np.ndarray) or X.ndim != 2 or X.shape[1] != 36 or X.shape[0] == 0:
        raise ValueError("X deve ser matriz NumPy não vazia (N,36).")
    if X.dtype.kind != "f" or not np.isfinite(X).all():
        raise ValueError("X deve conter floats finitos, sem NaN, infinito, objetos ou inteiros.")
    return np.asarray(X, dtype=np.float64)


class FeatureClassifier:
    def __init__(self, estimator, schema):
        self.estimator = estimator
        self.schema = schema
        if getattr(estimator, "n_features_in_", None) != 36:
            raise ValueError("Modelo não foi ajustado com 36 atributos.")

    def predict(self, X, *, feature_names):
        values = validate_matrix(X, feature_names, self.schema)
        return self.estimator.predict(values)


def load_classifier(folder):
    """Carrega somente bundle local confiável. Joblib não deve receber arquivos de terceiros."""
    folder = Path(folder)
    receipt = json.loads((folder / "artifact_receipt.json").read_text(encoding="utf8"))
    if receipt["packages"]["scikit-learn"] != version("scikit-learn"):
        raise ValueError("Versão de scikit-learn divergente do artefato.")
    for name in ("random_forest.joblib", "feature_schema.json"):
        if digest(folder / name) != receipt["files"][name]["sha256"]:
            raise ValueError("Integridade do bundle divergente.")
    schema = json.loads((folder / "feature_schema.json").read_text(encoding="utf8"))
    import joblib
    estimator = joblib.load(folder / "random_forest.joblib")
    return FeatureClassifier(estimator, schema)
