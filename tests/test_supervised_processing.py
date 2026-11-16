"""Novas garantias multissessão, reúso e separação entre score e rótulo humano."""

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.data.processing_run import reuse_segment, run_segments
from src.data.processing_dataset import grouped_counts, missing_feature_causes, model_input
from src.data.supervised_processing import (FEATURE_NAMES, WINDOW_NAMES, MotionReviewPolicy, check_participant_split,
                                          combine_tables, derive_features, motion_review, plan_session, validate_feature_table)
from src.pose.extraction import extract_segment, sha256
from src.pose.quality import load_extracted_segment

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def sequence():
    n = 90
    lm = np.full((n, 33, 5), .5)
    lm[..., 2] = 0
    lm[..., 3:] = .99
    for j, xy in {11: (.4, .3), 12: (.6, .3), 23: (.4, .6), 24: (.6, .6),
                  25: (.4, .75), 26: (.6, .75), 27: (.4, .9), 28: (.6, .9),
                  13: (.3, .3), 14: (.7, .3), 15: (.3, .5), 16: (.7, .5)}.items():
        lm[:, j, :2] = xy
    return {"landmarks": lm, "world_landmarks": lm.copy(), "pose_detected": np.ones(n, bool),
            "frame_index": np.arange(1000, 1000 + n), "timestamp_msec_raw": np.arange(1000, 1000 + n) * 1000 / 30,
            "timestamp_ms": np.round(np.arange(1000, 1000 + n) * 1000 / 30).astype(np.int64)}


@pytest.fixture
def plan():
    return {"segment": {"id": "example-row001", "session": "example", "exercise": "squats",
                        "video_frames": {"start": 1000, "end": 1089}, "repetitions": None},
            "participant_id": 2, "split": "train", "source_csv_record": 1}


def test_plan_uses_all_v3_and_excludes_four_rejections():
    registry_path = ROOT / "data/processed/training_preparation/stage4_1/human_review_round2_v1/selection_inventory.json"
    if not registry_path.is_file():
        pytest.skip("Requer inventário científico local da Etapa 4.1; dados não acompanham o clone.")
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    selected = []
    before = {}
    for version in registry["manifest_versions"]:
        p = ROOT / version["path"]
        before[p] = p.read_bytes()
        manifest = json.loads(before[p])
        row = next(s for s in registry["approved_segments"] if s["session"] == manifest["session"])
        selected += plan_session(manifest, row["participant_id"], row["split_proposal"])
    assert len(selected) == 69
    assert sum(p["segment"]["video_frames"]["end"] - p["segment"]["video_frames"]["start"] + 1 for p in selected) == 8302
    assert not {"w17-row031", "w18-row029", "w18-row030", "w16-row030"} & {p["segment"]["id"] for p in selected}
    assert {p["segment"]["id"] for p in selected if p["human_motion_interruption"]} == {"w17-row034", "w18-row028"}
    assert all(p.read_bytes() == data for p, data in before.items())


def test_features_keep_schema_and_do_not_cross_window_boundaries(sequence, plan):
    result = derive_features(sequence, 1280, 720, plan)
    assert result["frames"]["values"].shape == (90, 9)
    assert result["windows"]["values"].shape == (3, 36)
    assert tuple(result["windows"]["feature_names"]) == WINDOW_NAMES
    assert result["windows"]["frame_start"].tolist() == [1000, 1030, 1060]
    assert np.isnan(result["frames"]["values"][0, 7:]).all()
    assert result["uncovered_frames"] == []
    validate_feature_table(result["windows"], True)


def test_missing_joint_preserves_nan_without_removing_window(sequence, plan):
    sequence["landmarks"][:30, 15, 3] = .1
    result = derive_features(sequence, 1280, 720, plan)
    assert np.isnan(result["frames"]["values"][:30, 2]).all()
    assert np.isnan(result["windows"]["values"][0, 8:12]).all()
    assert not result["windows"]["valid"][0, 8:12].any()
    assert len(result["windows"]["values"]) == 3
    assert result["windows"]["valid"][0, :4].all()


def test_partial_tail_is_recorded_not_padded(sequence, plan):
    arrays = {k: np.concatenate([v, v[-1:].repeat(22, axis=0)]) for k, v in sequence.items()}
    arrays["frame_index"] = np.arange(1000, 1112)
    arrays["timestamp_msec_raw"] = arrays["frame_index"] * 1000 / 30
    arrays["timestamp_ms"] = np.round(arrays["timestamp_msec_raw"]).astype(np.int64)
    result = derive_features(arrays, 1280, 720, plan)
    assert len(result["windows"]["values"]) == 3
    assert result["uncovered_frames"] == list(range(1090, 1112))
    assert len(result["frames"]["values"]) == 112


def test_pause_alerts_are_not_automatic_rest_labels(sequence, plan):
    d = derive_features(sequence, 1280, 720, plan)
    result = motion_review(sequence, d["masks"], d["frames"]["timestamp_msec"], d["normalization"], 1280, 720, d["windows"])
    assert all(w["low_motion_fraction"] == 1 for w in result["windows"])
    assert all(w["label_status"] == "needs_review" and w["original_segment_label_unchanged"] for w in result["windows"])
    assert all("low_motion_candidate_not_confirmed_pause" in w["reasons"] for w in result["windows"])
    assert "rest" not in d["windows"]["exercise"]


def test_human_interruption_keeps_all_windows_uncertain_without_invented_boundary(sequence, plan):
    d = derive_features(sequence, 1280, 720, plan)
    result = motion_review(sequence, d["masks"], d["frames"]["timestamp_msec"], d["normalization"], 1280, 720,
                           d["windows"], human_interruption=True)
    assert len(result["windows"]) == 3
    assert all("human_reported_pause_or_transition_unlocalized" in w["reasons"] for w in result["windows"])


def test_missing_wrists_do_not_confirm_stillness(sequence, plan):
    sequence["landmarks"][:, (15, 16), 3] = .1
    d = derive_features(sequence, 1280, 720, plan)
    result = motion_review(sequence, d["masks"], d["frames"]["timestamp_msec"], d["normalization"], 1280, 720, d["windows"])
    assert all(w["low_motion_fraction"] is None for w in result["windows"])
    assert all(w["reasons"] == ["insufficient_motion_observability"] for w in result["windows"])


def test_feature_order_and_split_leakage_are_rejected(sequence, plan):
    table = derive_features(sequence, 1280, 720, plan)["windows"]
    assert combine_tables([table, table], True)["values"].shape == (6, 36)
    bad = deepcopy(table)
    bad["feature_names"] = bad["feature_names"][::-1]
    with pytest.raises(ValueError, match="Ordem"):
        combine_tables([table, bad], True)
    with pytest.raises(ValueError, match="Vazamento"):
        check_participant_split({"participant_id": np.array([2, 2]), "split": np.array(["train", "test"])})


def test_existing_output_is_preserved_without_execution(tmp_path):
    output = tmp_path / "data/processed/existing"
    output.mkdir(parents=True)
    marker = output / "marker.txt"
    marker.write_text("preserve")
    with pytest.raises(FileExistsError):
        run_segments(tmp_path, "data/processed/existing")
    assert marker.read_text() == "preserve"


@dataclass
class EmptyPose:
    pose_landmarks: list
    pose_world_landmarks: list
    segmentation_masks: None = None


def test_new_pose_schema_adds_participant_and_webm_without_imputation(tmp_path):
    source = tmp_path / "tiny.avi"
    w = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"MJPG"), 30, (96, 64))
    assert w.isOpened()
    for _ in range(5):
        w.write(np.full((64, 96, 3), 70, np.uint8))
    w.release()
    before = sha256(source)
    @contextmanager
    def fake(_):
        yield lambda rgb, timestamp: EmptyPose([], [])
    s = {"id": "example-row001", "session": "example", "exercise": "squats", "video_frames": {"start": 1, "end": 3}, "repetitions": None}
    out = tmp_path / "poses"
    metadata = extract_segment(source, s, out, 30, fake, None, [], participant_id=7, preview_container="webm")
    arrays = load_extracted_segment(out, s)
    assert arrays["participant_id"].tolist() == [7, 7, 7]
    assert np.isnan(arrays["landmarks"]).all() and not arrays["pose_detected"].any()
    assert metadata["preview_review_status"] == "pending_human" and (out / "overlay.webm").is_file()
    assert all(json.loads(line)["participant_id"] == 7 for line in (out / "raw_results.jsonl").read_text().splitlines())
    assert sha256(source) == before


def test_reuse_preserves_numeric_results_and_rejects_changed_interval():
    m = json.loads((ROOT / "docs/manifests/w16_selection_v3.json").read_text(encoding="utf-8"))
    p = next(p for p in plan_session(m, 5, "train") if p["segment"]["id"] == "w16-row001")
    source = ROOT / "data/processed/poses/w16/mediapipe_full_run03/w16-row001/landmarks.npz"
    if not source.is_file():
        pytest.skip("Requer landmarks científicos locais de w16; dados não acompanham o clone.")
    before = sha256(source)
    arrays, d, _, _ = reuse_segment(ROOT, p)
    assert len(arrays["frame_index"]) == 120 and d["windows"]["values"].shape == (4, 36)
    assert sha256(source) == before
    p["segment"]["video_frames"]["end"] -= 1
    with pytest.raises(ValueError, match="seleção"):
        reuse_segment(ROOT, p)


def test_missing_cause_counts_explain_every_nan(sequence, plan):
    sequence["landmarks"][:30, 15, 3] = .1
    d = derive_features(sequence, 1280, 720, plan)
    causes = missing_feature_causes(sequence, d["masks"], d["frames"], d["normalization"])
    assert sum(x["nan_frames"] for x in causes) == np.isnan(d["frames"]["values"]).sum()
    assert all(sum(x["primary_causes"].values()) == x["nan_frames"] for x in causes)
    assert causes[2]["primary_causes"] == {"landmark_mask_rejected_required_point": 30}
    assert causes[7]["primary_causes"]["no_previous_frame_at_segment_start"] == 1


def test_model_input_keeps_ids_target_and_uncertainty_outside_x(sequence, plan):
    table = derive_features(sequence, 1280, 720, plan)["windows"]
    table.update(split=np.full(3, "train"), window_id=np.asarray(["a", "b", "c"]),
                 label_status=np.full(3, "needs_review"), pose_visual_review_status=np.full(3, "pending_human"))
    result = model_input(table, np.array([True, False, True]))
    np.testing.assert_array_equal(result["X"], table["values"][[0, 2]])
    assert result["X"].shape == (2, 36) and result["X"].dtype.kind == "f"
    assert result["y"].tolist() == ["squats", "squats"] and result["participant_id"].tolist() == [2, 2]
    assert result["source_window_index"].tolist() == [0, 2] and result["label_status"].tolist() == ["needs_review"] * 2
    with pytest.raises(ValueError, match="booleana"):
        model_input(table, np.array([0, 2]))


def test_group_counts_report_absent_classes_instead_of_inventing_windows(sequence, plan):
    table = derive_features(sequence, 1280, 720, plan)["windows"]
    table["split"] = np.array(["train", "train", "test"])
    result = grouped_counts(table)
    assert result["train"]["squats"] == 2 and result["test"]["squats"] == 1
    assert all(n == 0 for n in result["validation"].values())
    assert result["train"]["jumping_jacks"] == 0
