"""Filtro de exercício (gate_v1): carga verificada e decisão por fração de janelas."""

import json

import numpy as np
import pytest

from src.live.exercise_gate import DEFAULT_GATE, ExerciseGate, load_gate


class Always:
    def __init__(self, labels):
        self.labels = labels

    def predict(self, X):
        return np.asarray(self.labels[: len(X)])


def test_score_is_fraction_of_windows_predicted_as_exercise():
    gate = ExerciseGate(Always([1, 1, 0, 0]), tau=0.5)
    assert gate.score(np.zeros((4, 36))) == 0.5
    assert gate.accepts(np.zeros((4, 36)))
    assert not ExerciseGate(Always([1, 0, 0]), tau=0.5).accepts(np.zeros((3, 36)))


def test_no_eligible_window_is_rejected():
    gate = ExerciseGate(Always([1]), tau=0.5)
    assert gate.score(None) is None and gate.score(np.zeros((0, 36))) is None
    assert not gate.accepts(None)


def test_versioned_gate_loads_with_frozen_tau_and_checksum():
    gate = load_gate()
    assert gate is not None
    meta = json.loads(DEFAULT_GATE.with_suffix(".json").read_text(encoding="utf-8"))
    assert gate.tau == pytest.approx(0.5128205128205128) == meta["tau"]
    assert gate.score(np.zeros((3, 36))) is not None


def test_live_default_gate_is_v2_and_loads_with_checksum():
    from src.api.live import LIVE_GATE_DEFAULT_MODEL

    assert LIVE_GATE_DEFAULT_MODEL.parts[-2:] == ("exercise_gate_v2", "gate_v2.joblib")
    gate = load_gate(LIVE_GATE_DEFAULT_MODEL)
    assert gate is not None
    meta = json.loads(LIVE_GATE_DEFAULT_MODEL.with_suffix(".json").read_text(encoding="utf-8"))
    assert gate.tau == meta["tau"]
    assert gate.probability(np.zeros(36)) is not None


def test_checksum_mismatch_is_refused(tmp_path):
    model = tmp_path / "gate_v1.joblib"
    model.write_bytes(DEFAULT_GATE.read_bytes())
    meta = json.loads(DEFAULT_GATE.with_suffix(".json").read_text(encoding="utf-8"))
    meta["model_sha256"] = "0" * 64
    model.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError):
        load_gate(model)


def test_missing_gate_returns_none(tmp_path):
    assert load_gate(tmp_path / "nao_existe.joblib") is None


def test_frozen_segmenter_parameters():
    from src.live.exercise_gate import SegmenterParams, load_segmenter

    assert load_segmenter() == SegmenterParams(smooth=3, on=0.8, off=0.3, on_steps=1, off_steps=2,
                                               window_ms=1000.0, step_ms=500.0)


def test_probability_of_missing_window_is_zero():
    gate = load_gate()
    assert gate.probability(None) == 0.0
    assert 0.0 <= gate.probability(np.zeros(36)) <= 1.0
