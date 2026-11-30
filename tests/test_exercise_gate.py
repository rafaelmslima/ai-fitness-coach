"""Travas de dados e denominadores do experimento offline."""

import numpy as np
import pytest

from scripts.evaluate_exercise_gate import Candidate, Span, decision, labeled_span, metrics, pick_tau
from scripts.extract_full_workouts import claim_workout, input_path


def candidate(start, stop, exercise="squats", repetitions=2):
    return Candidate(start, stop, exercise, repetitions, {exercise: 3}, np.ones((3, 36)))


@pytest.mark.parametrize("workout", ["w13", "w18", "w20", "../w05"])
def test_disallowed_workout_stops_before_building_input_path(tmp_path, workout):
    with pytest.raises(ValueError, match="reservado"):
        input_path(tmp_path, workout, "rgb.mp4")


def test_concurrent_worker_skips_claimed_workout_and_can_resume_later(tmp_path):
    claim = tmp_path / "w16.lock"
    with claim.open("ab") as active, claim.open("ab") as queued:
        assert claim_workout(active)
        assert not claim_workout(queued)
    with claim.open("ab") as queued:
        assert claim_workout(queued)


def test_label_uses_half_of_the_candidate_in_frames():
    labels = [Span(20, 30, "squats", 2)]
    assert labeled_span(candidate(10, 30), labels) == (0, 10)
    assert labeled_span(candidate(9, 30), labels) == (None, 0)


def test_metrics_count_the_label_once_and_choose_largest_overlap_for_error():
    labels = [Span(0, 90, "squats", 2), Span(150, 210, "situps", 3)]
    rows = [candidate(0, 30, repetitions=1), candidate(30, 90), candidate(150, 210), candidate(220, 270)]
    output = metrics(rows, [.9, .9, .1, .1], labels, .5)
    assert output["F0"]["listed"] == 4
    assert output["F0"]["false_other"] == output["F0"]["false_interval"] == 1
    assert output["D"]["product_kept"] == output["D"]["correct"] == output["D"]["count_exact"] == 1
    assert output["D"]["extra_correct_fragments"] == 1
    assert decision(output)["recommend_D"]


def test_leave_one_workout_rule_does_not_choose_threshold_below_required_retention():
    selection = pick_tau([.4, .6] + [.8] * 18, [.2, .3, .5, .7])
    assert selection["tau"] == .6
    assert selection["tpr"] == .95
