"""Travas de fase, histerese causal e denominadores da medição offline."""

import numpy as np
import pytest

from scripts import evaluate_exercise_segmenter as exp
from src.models.video_engine import build_features


@pytest.mark.parametrize("workout", ("w13", "w18", "w20", "../w05"))
def test_forbidden_workout_aborts_before_loading_any_source(tmp_path, workout, monkeypatch):
    monkeypatch.setattr(exp.gate, "load_workout", lambda *_: pytest.fail("Acesso fora da fase."))
    with pytest.raises(ValueError, match="reservado"):
        exp.load_phase(tmp_path, "calibration", workout)


def test_measurement_requires_freeze_and_is_unavailable_during_calibration(tmp_path, monkeypatch):
    monkeypatch.setattr(exp.gate, "load_workout", lambda *_: pytest.fail("Acesso antes do congelamento."))
    with pytest.raises(PermissionError, match="fora da fase"):
        exp.load_phase(tmp_path, "calibration", "w17")
    with pytest.raises(ValueError, match="congelados"):
        exp.load_phase(tmp_path, "measurement", "w17")


def track(n, stationary=None):
    return {"ends": 29 + 15*np.arange(n), "stationary": np.arange(n) == stationary,
            "observed": np.ones(n, dtype=bool)}


def test_hysteresis_uses_first_window_for_boundary_and_last_window_for_display():
    settings = exp.Params(1, .65, .3, 2, 2)
    windows, states = exp.segment(track(8), [.9]*6 + [.1]*2, 150, settings)
    assert windows == [exp.Interval(15, 105, 44)]
    assert states == {"exercicio": 90, "parado": 0, "em_movimento": 31, "sem_observacao": 29}


def test_stationary_window_closes_immediately_and_resets_smoothing():
    settings = exp.Params(3, .5, .3, 1, 2)
    windows, states = exp.segment(track(7, stationary=5), [1.0]*6+[.5], 130, settings)
    assert windows == [exp.Interval(15, 90, 29)]
    assert states["parado"] == 15


def test_intervals_are_capped_at_120_seconds():
    settings = exp.Params(1, .5, .3, 1, 1)
    windows, _ = exp.segment(track(499), [1]*499, 7500, settings)
    assert [item.stop-item.start for item in windows] == [3600, 3600, 285]
    assert {item.shown for item in windows} == {29}


def test_matching_prioritizes_cardinality_before_overlap():
    overlap = np.asarray([[99, 20], [21, 0]])
    assert exp.matching(overlap, overlap > 0) == {0: 1, 1: 0}


def candidate(start, stop):
    return exp.Timed(start, stop, "squats", 3, {"squats": 3}, np.ones((3, 36)), start+10)


def test_covering_two_labels_is_one_match_and_one_join():
    labels = [exp.gate.Span(10, 100, "squats", 3), exp.gate.Span(130, 220, "squats", 3)]
    result = exp.breakdown([candidate(0, 240)], labels)
    assert not result["i"]["records"]
    assert len(result["ii"]["records"]) == 1
    assert result["ii"]["joined"] == 1


def test_two_fragments_count_a_split_even_without_covering_half_the_label():
    labels = [exp.gate.Span(0, 160, "squats", 3)]
    result = exp.breakdown([candidate(0, 65), candidate(80, 145)], labels)
    assert len(result["i"]["records"]) == 1
    assert result["i"]["duplicate"] == 1
    assert result["ii"]["split"] == 1 and not result["ii"]["records"]


@pytest.mark.parametrize("missing", (0, 7, 30))
def test_scoring_without_diagnostic_summary_preserves_product_features(missing):
    n = 30
    rng = np.random.default_rng(1)
    landmarks = np.ones((n, 33, 5), dtype=float)
    landmarks[..., :3] = rng.uniform(.15, .85, (n, 33, 3))
    landmarks[:missing] = np.nan
    raw = np.arange(n)*1000/30
    arrays = {"landmarks": landmarks, "world_landmarks": landmarks.copy(), "pose_detected": np.arange(n) >= missing,
              "timestamp_ms": np.rint(raw).astype(int), "timestamp_msec_raw": raw, "frame_index": np.arange(n)}
    _, _, _, aggregate, review = build_features(arrays, 960, 540)
    row, mark = exp.window_features(arrays, (960, 540))
    np.testing.assert_array_equal(row["values"], aggregate["rows"][0]["values"])
    np.testing.assert_array_equal(row["valid"], aggregate["rows"][0]["valid"])
    assert mark == review["windows"][0]
