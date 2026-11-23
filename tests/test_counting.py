"""Lógica determinística em sinais controlados; não mede acurácia em MM-Fit."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import numpy as np
import pytest

from src.counting.counter import CounterConfig, count_repetitions, temporal_feature_mask
from src.counting.references import evaluate_counts, validate_reference_review
from src.features.extraction import FEATURE_NAMES


def make_signal(exercise, phases):
    values = []
    for phase, count in phases:
        v = np.full((count, 9), 0., dtype=float)
        if exercise == "squats":
            v[:, :2] = {"base": 175., "target": 90., "mid": 135.}[phase]
        elif exercise == "bicep_curls":
            v[:, 2:4] = {"base": 170., "target": 30., "mid": 100.}[phase]
        else:
            v[:, 4:6] = {"base": 20., "target": 140., "mid": 70.}[phase]
            v[:, 6] = {"base": .2, "target": 1.2, "mid": .7}[phase]
        values.append(v)
    values = np.concatenate(values)
    return values, np.arange(len(values)) * 1000 / 30, np.ones_like(values, bool)


def run(exercise, phases=None, *, signal=None, **kwargs):
    values, times, valid = signal if signal is not None else make_signal(exercise, phases)
    return count_repetitions(exercise, values, times, valid, feature_names=FEATURE_NAMES, **kwargs)


@pytest.mark.parametrize("exercise", ["squats", "bicep_curls", "jumping_jacks"])
def test_full_cycle_counts_once_and_preserves_input(exercise):
    signal = make_signal(exercise, [("base", 15), ("target", 15), ("base", 15)])
    before = [a.copy() for a in signal]
    result = run(exercise, signal=signal)
    assert result.status == "ok" and result.repetitions == 1
    assert len(result.events) == 1 and result.events[0]["end_frame"] < 45
    assert all(np.array_equal(a, b) for a, b in zip(signal, before))


@pytest.mark.parametrize("exercise", ["squats", "bicep_curls", "jumping_jacks"])
def test_multiple_bilateral_cycles_not_double_counted(exercise):
    result = run(exercise, [("base", 15), ("target", 15), ("base", 15), ("target", 15), ("base", 15)])
    assert result.repetitions == 2 and result.observed_complete_cycles == 2


@pytest.mark.parametrize("phases", [[("base", 20), ("target", 20)], [("target", 20), ("base", 20)]])
def test_partial_prefix_or_tail_does_not_become_full_cycle(phases):
    result = run("squats", phases)
    assert result.repetitions == 0 and result.events == []


def test_constant_baseline_is_observed_zero_not_missing_data():
    result = run("squats", [("base", 90)])
    assert result.status == "ok" and result.repetitions == 0


def test_unobserved_baseline_or_all_missing_returns_none():
    mid = run("squats", [("mid", 60)])
    assert mid.status == "inconclusive" and mid.repetitions is None
    signal = make_signal("squats", [("base", 60)])
    signal[0][:, :2] = np.nan
    signal[2][:, :2] = False
    absent = run("squats", signal=signal)
    assert absent.repetitions is None and absent.observed_complete_cycles == 0


def test_short_observation_does_not_claim_observed_zero():
    assert run("squats", [("base", 5)]).repetitions is None


def test_short_target_pause_does_not_create_extra_cycles():
    result = run("squats", [("base", 20), ("target", 60), ("base", 20), ("base", 90)])
    assert result.repetitions == 1


def test_long_hold_timeout_does_not_bridge_interruption():
    result = run("squats", [("base", 20), ("target", 300), ("base", 20)])
    assert result.repetitions is None and result.observed_complete_cycles == 0
    assert any(e["reason"] == "cycle_timeout_not_activity_detection" for e in result.diagnostics["summary"]["reset_events"])


def test_noise_near_upper_threshold_and_deadband_is_not_repetition():
    values, times, valid = make_signal("squats", [("base", 120)])
    values[20:, :2] = (159 + 3 * np.sin(np.arange(100))[:, None])
    result = run("squats", signal=(values, times, valid))
    assert result.repetitions == 0


def test_one_frame_spikes_are_rejected_by_smoothing_and_dwell():
    values, times, valid = make_signal("squats", [("base", 100)])
    values[[25, 40, 65], :2] = 80
    result = run("squats", signal=(values, times, valid))
    assert result.repetitions == 0


def test_invalid_feature_resets_cycle_without_interpolation():
    values, times, valid = make_signal("squats", [("base", 15), ("target", 15), ("base", 15)])
    values[22, 0] = np.nan; valid[22, 0] = False
    result = run("squats", signal=(values, times, valid))
    assert result.repetitions is None and result.observed_complete_cycles == 0
    assert np.isnan(result.diagnostics["smoothed_signals"][22]).all()


def test_missing_data_does_not_erase_completed_cycles_elsewhere():
    values, times, valid = make_signal("squats", [("base", 15), ("target", 15), ("base", 15), ("target", 15), ("base", 15)])
    valid[52, 0] = False
    result = run("squats", signal=(values, times, valid))
    assert result.repetitions is None and result.observed_complete_cycles == 1
    assert len(result.events) == 1


@pytest.mark.parametrize("kind", ["time_gap", "frame_gap", "landmark_pair"])
def test_no_cycle_crosses_a_temporal_interruption(kind):
    values, times, valid = make_signal("squats", [("base", 15), ("target", 15), ("base", 15)])
    frames = np.arange(len(times)); temporal = np.ones_like(valid)
    if kind == "time_gap": times[22:] += 1000
    elif kind == "frame_gap": frames[22:] += 3
    else: temporal[22, 0] = False
    result = run("squats", signal=(values, times, valid), frame_index=frames, temporal_valid=temporal)
    assert result.repetitions is None and result.observed_complete_cycles == 0


def test_landmark_temporal_mask_only_uses_points_required_by_each_feature():
    mask = np.ones((20, 33), bool); mask[5, 15] = False
    features = temporal_feature_mask(mask)
    assert not features[5, 2] and features[5, 4] and features[5, 0]


def test_curl_unilateral_requires_explicit_side_and_bilateral_not_double_counted():
    values, times, valid = make_signal("bicep_curls", [("base", 15), ("target", 15), ("base", 15)])
    values[:, 3] = 170
    bilateral = run("bicep_curls", signal=(values, times, valid))
    assert bilateral.repetitions is None
    left = run("bicep_curls", signal=(values, times, valid), config=CounterConfig(curl_mode="left"))
    right = run("bicep_curls", signal=(values, times, valid), config=CounterConfig(curl_mode="right"))
    assert left.repetitions == 1 and right.repetitions == 0
    with pytest.raises(ValueError): CounterConfig(curl_mode="alternating")


def test_jumping_jack_needs_both_shoulders_and_ankles_but_not_wrists():
    values, times, valid = make_signal("jumping_jacks", [("base", 15), ("target", 15), ("base", 15)])
    valid[:, 2:4] = False; values[:, 2:4] = np.nan  # Cotovelos derivados dos punhos não são requisito.
    assert run("jumping_jacks", signal=(values, times, valid)).repetitions == 1
    valid[22, 6] = False
    assert run("jumping_jacks", signal=(values, times, valid)).repetitions is None


def test_jumping_jack_does_not_count_arms_only_as_full_cycle():
    values, times, valid = make_signal("jumping_jacks", [("base", 15), ("target", 15), ("base", 15)])
    values[:, 6] = .2
    assert run("jumping_jacks", signal=(values, times, valid)).repetitions == 0


def test_too_fast_cycles_are_not_counted():
    result = run("squats", [("base", 20), ("target", 5), ("base", 20)])
    assert result.repetitions == 0


def test_minimum_between_repetitions_prevents_duplicate_close_events():
    result = run("squats", [("base", 15), ("target", 15), ("base", 15), ("target", 15), ("base", 15)],
                 config=CounterConfig(minimum_between_reps_seconds=2.))
    assert result.repetitions == 1


def test_nonfinite_or_impossible_angles_do_not_become_observed_cycles():
    with pytest.raises(ValueError): CounterConfig(jack_open_ankles_body=float("inf"))
    values, times, valid = make_signal("squats", [("base", 60)])
    values[:, 0] = -10
    assert run("squats", signal=(values, times, valid)).repetitions is None


def test_unsupported_exercise_and_feature_order_are_programming_errors():
    signal = make_signal("squats", [("base", 60)])
    with pytest.raises(ValueError): run("pushups", signal=signal)
    with pytest.raises(ValueError):
        count_repetitions("squats", *signal[:2], signal[2], feature_names=FEATURE_NAMES[::-1])


def test_non_monotonic_timestamps_rejected():
    values, times, valid = make_signal("squats", [("base", 60)])
    times[10] = times[9]
    with pytest.raises(ValueError): run("squats", signal=(values, times, valid))


def test_empty_input_is_inconclusive():
    result = run("squats", signal=(np.empty((0, 9)), np.empty(0), np.empty((0, 9), bool)))
    assert result.repetitions is None and result.events == []


def template():
    return {"schema_version": 1, "config_sha256": "c" * 64, "segments": [{"segment_id": "x", "exercise": "squats",
        "video_frames": {"start": 10, "end": 129}, "feature_npz_sha256": "f" * 64,
        "status": "pendente", "reference_complete_cycles": None}]}


def test_reference_requires_exact_clip_scope_human_origin_and_true_integer():
    t = template(); review = deepcopy(t); review["template_sha256"] = "t" * 64
    assert validate_reference_review(review, t, "t" * 64)
    r = review["segments"][0]
    r.update(status="referencia_confirmada", reference_complete_cycles=0, reviewer="user", reason="reviewed", recorded_at="2026-11-17T12:00:00-03:00",
        decision_origin="explicit_human_review", count_scope="complete_cycles_wholly_inside_exact_clip")
    assert validate_reference_review(review, t, "t" * 64)
    r["reference_complete_cycles"] = True
    with pytest.raises(ValueError): validate_reference_review(review, t, "t" * 64)
    r["reference_complete_cycles"] = 10; r["count_scope"] = "original_full_series"
    with pytest.raises(ValueError): validate_reference_review(review, t, "t" * 64)


def test_metrics_are_null_without_reference_and_report_abstentions():
    result = evaluate_counts({}, template()["segments"])
    assert result["mae"] is None and result["exact_match_fraction_on_conclusive"] is None
    refs = [{"segment_id": sid, "status": "referencia_confirmada", "reference_complete_cycles": target,
             "decision_origin": "explicit_human_review", "count_scope": "complete_cycles_wholly_inside_exact_clip"}
            for sid, target in [("a", 2), ("b", 2), ("c", 1)]]
    metrics = evaluate_counts({"a": {"repetitions": 2}, "b": {"repetitions": 3}, "c": {"repetitions": None}}, refs)
    assert metrics["mae"] == .5 and metrics["exact_match_fraction_on_conclusive"] == .5
    assert metrics["inconclusive_predictions_with_reference"] == 1


def test_local_development_loader_never_loads_test_participant_arrays(monkeypatch):
    from src.counting import audit
    root = Path(__file__).resolve().parents[1]
    if not (root / audit.INVENTORY).is_file():
        pytest.skip("Requer features científicas locais; não acompanham o clone.")
    original = audit.read_npz
    people_loaded = set()
    def guarded(path):
        data = original(path)
        people = set(data["participant_id"].tolist())
        assert not people & {4, 7, 9}
        people_loaded.update(people)
        return data
    monkeypatch.setattr(audit, "read_npz", guarded)
    entries = audit.load_development(root)
    assert len(entries) == 57 and people_loaded == {0, 1, 2, 3, 5, 6, 8}
