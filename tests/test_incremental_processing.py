"""Reúso da revisão mais recente e divisão por pessoa sem promover overlays."""

from copy import deepcopy
import numpy as np
import pytest

from src.data.incremental_processing import (GROUPS, expanded_groups, restore_latest_labels,
                                             validate_new_selection, window_counts)
from src.data.selection import build_manifest
from src.reporting.incremental_report import wrist_audit


def test_expanded_split_preserves_all_old_people_and_is_explicit():
    before = dict(GROUPS)
    after = expanded_groups({str(k): v for k, v in before.items()})
    assert all(after[k] == v for k, v in before.items())
    assert after[3] == "validation" and after[4] == "test"
    assert GROUPS == before
    before[9] = "train"
    with pytest.raises(ValueError, match="divisão"):
        expanded_groups(before)


def old_data():
    table = {"window_id": np.array(["a", "b", "c"]), "values": np.array([[1.], [2.], [np.nan]]),
             "valid": np.array([[True], [True], [False]]), "exercise": np.array(["squats"] * 3),
             "participant_id": np.array([2] * 3), "split": np.array(["train"] * 3),
             "label_status": np.array(["segment_label_candidate"] * 3)}
    def subset(indices):
        return {"window_id": table["window_id"][indices].copy(), "X": table["values"][indices].copy(),
                "X_valid": table["valid"][indices].copy(), "y": table["exercise"][indices].copy(),
                "participant_id": table["participant_id"][indices].copy(), "split": table["split"][indices].copy()}
    return table, {"candidates_with_missing": subset([0]), "candidates_complete_case": subset([0]),
                   "uncertain_windows": subset([1, 2])}


def test_latest_human_uncertainty_survives_consolidation_without_recalculation():
    table, subsets = old_data()
    before = deepcopy(table)
    restored = restore_latest_labels(table, subsets)
    assert restored["label_status"].tolist() == ["segment_label_candidate", "needs_review", "needs_review"]
    assert np.array_equal(restored["values"], before["values"], equal_nan=True)
    assert np.array_equal(table["label_status"], before["label_status"])


@pytest.mark.parametrize("problem", ["changed_value", "overlap", "missing_window", "wrong_complete"])
def test_reuse_rejects_conflicting_or_corrupt_previous_subsets(problem):
    table, subsets = old_data()
    if problem == "changed_value":
        subsets["uncertain_windows"]["X"][0, 0] = 999
    elif problem == "overlap":
        subsets["uncertain_windows"]["window_id"][0] = "a"
    elif problem == "missing_window":
        table["window_id"][2] = "d"
    else:
        subsets["candidates_complete_case"]["window_id"][0] = "b"
        subsets["candidates_complete_case"]["X"][0, 0] = 2
    with pytest.raises(ValueError):
        restore_latest_labels(table, subsets)


def test_numeric_completeness_and_uncertain_label_are_separate_axes():
    table = {"valid": np.array([[True, True], [True, False], [True, True], [False, False]]),
             "label_status": np.array(["segment_label_candidate", "segment_label_candidate", "needs_review", "needs_review"])}
    masks, counts = window_counts(table)
    assert counts["candidates_complete_case"] == 1
    assert counts["incomplete_candidates"] == 1
    assert counts["uncertain_windows"] == 2
    assert counts["no_eligible_features"] == 1
    assert not (masks["candidates_with_missing"] & masks["uncertain_windows"]).any()


def test_exact_human_intervals_and_identity_are_required():
    video = {"path": "data/raw/v.mp4", "md5": "a" * 32, "sha256": "a" * 64, "frame_count": 1000, "fps": 30}
    labels = {"path": "data/raw/l.csv", "sha256": "b" * 64}
    manifest = build_manifest("w12", video, labels, [{"activity": "squats", "csv_record": 1, "start_frame": 100,
                  "end_frame": 499, "repetitions": 10}], window_frames=120, context_frames=60, step_frames=30)
    entry = manifest["entries"][0]
    decision = {"segment_id": entry["id"], "session": "w12", "participant_id": 3, "exercise": "squats",
                "user_status": "aprovado", "accepted_video_frames": deepcopy(entry["candidate_video_frames"])}
    with pytest.raises(ValueError, match="Seleção"):
        validate_new_selection(manifest, [decision], 3)
    entry.update(status="approved_human", usable_for_pose=True, assessment="reliable_interior")
    entry["human_review"] = {"reviewer": "user", "reviewed_at": "2026-11-17T00:00:00+00:00", "reason": "approved"}
    plans = validate_new_selection(manifest, [decision], 3)
    assert len(plans) == 1 and plans[0]["human_review"] == entry["human_review"]
    decision["accepted_video_frames"]["end"] -= 1
    with pytest.raises(ValueError, match="Frames"):
        validate_new_selection(manifest, [decision], 3)


@pytest.mark.parametrize("problem", ["outside", "low_score", "temporal_alert"])
def test_wrist_diagnostics_separate_crop_confidence_and_tracking_candidates(problem):
    lm = np.full((3, 33, 5), .9)
    lm[..., :2] = .5
    masks = {"valid_landmark": np.ones((3, 33), bool)}
    motion = {"candidate_jump_xy": np.zeros((3, 33), bool), "candidate_jump_z": np.zeros((3, 33), bool)}
    if problem == "outside":
        lm[1, 15, 1] = -.05
        masks["valid_landmark"][1, 15] = False
    elif problem == "low_score":
        lm[1, 15, 3] = .1
        masks["valid_landmark"][1, 15] = False
    else:
        motion["candidate_jump_xy"][1, 15] = True
    arrays = {"landmarks": lm, "frame_index": np.arange(100, 103)}
    before = lm.copy()
    audit = wrist_audit(arrays, masks, motion)[0]
    assert audit["outside_image_estimated"] == int(problem == "outside")
    assert audit["low_visibility"] == int(problem == "low_score")
    assert audit["candidate_xy_transitions"] == int(problem == "temporal_alert")
    assert audit["problem_examples"] == [101]
    assert audit["human_overlay_review"] == "pending_human"
    assert not audit["tracking_error_confirmed"]
    assert np.array_equal(lm, before)
