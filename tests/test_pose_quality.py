"""Política de qualidade e auditoria em dados pequenos; nenhum rótulo de erro real inventado."""

from copy import deepcopy
import json
from pathlib import Path

import numpy as np
import pytest

from src.pose.quality import (
    QualityPolicy, REASON_BITS, analyze_arrays, finite_stats, landmark_masks,
    load_extracted_segment, robust_motion_threshold, temporal_analysis, validate_review,
)
from src.pose.quality_report import plot_segment, render_report, run_quality


def arrays(n=50):
    lm = np.broadcast_to(np.array([.5, .5, -.1, .9, .95]), (n, 33, 5)).copy()
    return {"frame_index": np.arange(300, 300 + n), "timestamp_ms": np.round(np.arange(n) * 1000 / 30 + 10000).astype(np.int64),
            "timestamp_msec_raw": np.arange(n) * 1000 / 30 + 10000,
            "timestamp_source": np.full(n, "opencv_pos_msec"), "timestamp_fallback_reason": np.full(n, ""),
            "session": np.full(n, "test"), "segment_id": np.full(n, "test-row001"), "exercise": np.full(n, "squats"),
            "pose_detected": np.ones(n, dtype=bool), "landmarks": lm, "world_landmarks": lm.copy(),
            "in_frame_xy": np.ones((n, 33), dtype=bool), "score_available": np.ones((n, 33, 2), dtype=bool),
            "low_visibility": np.zeros((n, 33), dtype=bool), "low_presence": np.zeros((n, 33), dtype=bool),
            "usable_for_overlay": np.ones((n, 33), dtype=bool)}


def segment(a):
    return {"id": "test-row001", "session": "test", "exercise": "squats", "repetitions": None,
            "video_frames": {"start": int(a["frame_index"][0]), "end": int(a["frame_index"][-1])}}


def write_inputs(path, a):
    np.savez_compressed(path / "landmarks.npz", **a)
    with (path / "raw_results.jsonl").open("w", encoding="utf-8") as f:
        for i in range(len(a["frame_index"])):
            row = {key: str(a[key][i]) for key in ("session", "segment_id", "exercise", "timestamp_source")}
            row.update(frame_index=int(a["frame_index"][i]), timestamp_ms=int(a["timestamp_ms"][i]),
                       timestamp_msec_raw=float(a["timestamp_msec_raw"][i]), timestamp_fallback_reason=None,
                       pose_detected=bool(a["pose_detected"][i]))
            row["result"] = {}
            for key, src in (("pose_landmarks", "landmarks"), ("pose_world_landmarks", "world_landmarks")):
                points = [{k: (float(v) if np.isfinite(v) else None) for k, v in zip(("x", "y", "z", "visibility", "presence"), p)} for p in a[src][i]]
                row["result"][key] = [points] if row["pose_detected"] else []
            f.write(json.dumps(row) + "\n")


@pytest.mark.parametrize("kwargs", [{"visibility_min": -1}, {"presence_min": 2}, {"mad_multiplier": 0},
                                         {"xy_speed_floor": float("nan")}, {"z_speed_floor": -1}, {"min_motion_samples": 1}])
def test_invalid_policy_rejected(kwargs):
    with pytest.raises(ValueError):
        QualityPolicy(**kwargs)


def test_masks_preserve_values_distinguish_absence_and_do_not_constrain_z():
    a = arrays(6)
    lm = a["landmarks"]
    lm[0, 0, :3] = [0, 1, -99]  # X/Y nas bordas são válidos; Z não é limitado a [0,1].
    lm[1, 0, 0] = 1.01
    lm[2, 0, 3] = .49
    lm[3, 0, 4] = np.nan
    lm[4, 0, 3] = 1.1
    lm[5] = np.nan
    a["pose_detected"][5] = False
    original = lm.copy()
    m = landmark_masks(lm, a["pose_detected"])
    assert m["valid_landmark"][0, 0]
    assert m["reason_bits"][1, 0] == REASON_BITS["outside_image"]
    assert m["reason_bits"][2, 0] == REASON_BITS["low_visibility"]
    assert m["missing_score"][3, 0] and not m["low_presence"][3, 0]
    assert m["score_out_of_range"][4, 0]
    assert m["no_pose"][5].all() and not m["valid_landmark"][5].any()
    np.testing.assert_array_equal(original, lm)
    assert m["valid_landmark"][1, 1]  # ponto ruim não elimina outros pontos/frames


def test_missing_xyz_and_low_presence_are_separate_reasons():
    a = arrays(2)
    a["landmarks"][0, 0, 2] = np.nan
    a["landmarks"][1, 0, 4] = .49
    m = landmark_masks(a["landmarks"], a["pose_detected"])
    assert m["nonfinite_xyz"][0, 0] and not m["outside_image"][0, 0]
    assert m["low_presence"][1, 0]


def test_optional_scores_and_absent_pose_round_trip_raw_schema(tmp_path):
    a = arrays(4)
    a["landmarks"][0, 15, 4] = np.nan
    a["landmarks"][1] = np.nan
    a["world_landmarks"][1] = np.nan
    a["pose_detected"][1] = False
    write_inputs(tmp_path, a)
    loaded = load_extracted_segment(tmp_path, segment(a))
    np.testing.assert_array_equal(loaded["landmarks"], a["landmarks"])


@pytest.mark.parametrize("tamper", ["coordinate", "frame", "count", "shape", "missing_field", "identity", "timestamp_type", "mask_shape"])
def test_schema_or_raw_mismatch_is_rejected(tmp_path, tamper):
    a = arrays(4)
    write_inputs(tmp_path, a)
    expected = segment(a)
    if tamper == "coordinate":
        a["landmarks"][0, 0, 0] += .1
    elif tamper == "frame":
        a["frame_index"][0] += 1
    elif tamper == "count":
        p = tmp_path / "raw_results.jsonl"
        p.write_text(p.read_text().splitlines()[0] + "\n")
    elif tamper == "shape":
        a["world_landmarks"] = a["world_landmarks"][:, :32]
    elif tamper == "missing_field":
        del a["landmarks"]
    elif tamper == "identity":
        a["session"] = np.full(4, "other")
    elif tamper == "timestamp_type":
        a["timestamp_ms"] = a["timestamp_ms"].astype(float)
    else:
        a["score_available"] = np.ones((4, 33), dtype=bool)
    np.savez_compressed(tmp_path / "landmarks.npz", **a)
    with pytest.raises(ValueError):
        load_extracted_segment(tmp_path, expected)


def test_isolated_jump_is_candidate_not_point_rejection():
    a = arrays()
    a["landmarks"][25, 15, 0] = .9
    before = {k: v.copy() for k, v in a.items()}
    q, masks, motion = analyze_arrays(a, 1280, 720)
    assert motion["candidate_jump_xy"][25, 15] and motion["candidate_jump_xy"][26, 15]
    assert masks["valid_landmark"][25, 15]  # alerta temporal não remove coordenada estática
    assert not masks["valid_temporal_pair"][25, 15] and not masks["valid_temporal_pair"][26, 15]
    assert masks["valid_temporal_pair"][24, 15]
    assert all(e["status"] == "candidate_requires_visual_review" for e in q["temporal_candidates"])
    assert q["temporal_candidates"][0]["from_frame"] == 324
    for key in a:
        np.testing.assert_array_equal(a[key], before[key])


def test_constant_fast_motion_is_not_automatically_a_jump():
    a = arrays(40)
    a["timestamp_msec_raw"] = np.arange(40) * 1000 / 256
    a["timestamp_ms"] = np.round(a["timestamp_msec_raw"]).astype(np.int64)
    a["landmarks"][:, :, 0] = (.25 + np.arange(40) / 128)[:, None]
    motion = temporal_analysis(a, 1280, 720)
    assert np.nanmin(motion["xy_speed"]) > QualityPolicy().xy_speed_floor
    assert not motion["candidate_jump_xy"].any()


def test_z_spike_reported_separately_without_meter_claim():
    a = arrays()
    a["landmarks"][20, 0, 2] = .4
    motion = temporal_analysis(a, 1280, 720)
    assert motion["candidate_jump_z"][20, 0]
    assert not motion["candidate_jump_xy"].any()
    _, masks, _ = analyze_arrays(a, 1280, 720)
    assert masks["valid_temporal_pair_xy"][20, 0]
    assert not masks["valid_temporal_pair"][20, 0]


def test_absence_gap_and_first_frame_do_not_create_derivatives():
    a = arrays(6)
    a["pose_detected"][2] = False
    a["landmarks"][2] = np.nan
    a["world_landmarks"][2] = np.nan
    a["frame_index"][4:] += 1  # lacuna entre frames não vira velocidade consecutiva
    q, masks, motion = analyze_arrays(a, 1280, 720)
    assert not motion["observed_pair"][[0, 2, 3, 4]].any()
    assert np.isnan(motion["xy_speed"][[0, 2, 3, 4]]).all()
    assert not masks["valid_temporal_pair"][[0, 2, 3, 4]].any()
    assert q["frames_with_pose"] == 5


def test_pts_fallback_and_invalid_timestamps():
    a = arrays(4)
    a["timestamp_msec_raw"][1] = a["timestamp_msec_raw"][0]
    assert temporal_analysis(a, 1280, 720)["time_source"] == "mediapipe_timestamp_ms"
    a["timestamp_ms"][1] = a["timestamp_ms"][0]
    with pytest.raises(ValueError, match="Timestamps"):
        temporal_analysis(a, 1280, 720)


def test_empty_stats_short_baseline_and_world_missing():
    assert finite_stats([np.nan, np.inf])["mean"] is None
    assert robust_motion_threshold([np.nan], 1, QualityPolicy())["threshold"] == 1
    a = arrays(1)
    a["world_landmarks"][0, 0, 0] = np.nan
    q, masks, motion = analyze_arrays(a, 1280, 720)
    assert not motion["candidate_jump_xy"].any()
    assert masks["valid_landmark"][0, 0] and not masks["valid_world_coordinates"][0, 0]
    assert q["candidate_transitions"] == 0


def review_fixture():
    report = {"segments": [{"segment": {"id": "test"}}]}
    review = {"schema_version": 1, "quality_report_sha256": "a" * 64,
              "segments": [{"segment_id": "test", "status": "pendente"}]}
    return report, review


def test_review_starts_pending_and_requires_explicit_human_decision():
    report, review = review_fixture()
    assert validate_review(review, report, "a" * 64)
    entry = review["segments"][0]
    entry["status"] = "aprovado"
    with pytest.raises(ValueError, match="humana"):
        validate_review(review, report, "a" * 64)
    entry.update(decision_origin="explicit_human_review", reviewer="Reviewer in unit test", reason="Synthetic decision", recorded_at="2026-11-15T20:00:00-03:00")
    for status in ("aprovado", "aprovado_com_ressalvas", "reprovado", "pendente"):
        entry["status"] = status
        assert validate_review(review, report, "a" * 64)


@pytest.mark.parametrize("change", ["status", "date", "timezone", "reviewer", "hash", "duplicate"])
def test_invalid_manual_review_rejected(change):
    report, review = review_fixture()
    entry = review["segments"][0]
    entry.update(status="aprovado", decision_origin="explicit_human_review", reviewer="Unit test reviewer", reason="Synthetic review", recorded_at="2026-11-15T20:00:00-03:00")
    if change == "status": entry["status"] = "automatic_approval"
    elif change == "date": entry["recorded_at"] = "unknown"
    elif change == "timezone": entry["recorded_at"] = "2026-11-15T20:00:00"
    elif change == "reviewer": entry["reviewer"] = ""
    elif change == "hash": review["quality_report_sha256"] = "b" * 64
    else: review["segments"].append(deepcopy(entry))
    with pytest.raises(ValueError):
        validate_review(review, report, "a" * 64)


def test_plot_and_report_are_created_without_human_approval(tmp_path, monkeypatch):
    from src.pose.quality import JOINT_GROUPS
    monkeypatch.setitem(JOINT_GROUPS, "squats", ("hip",))
    a = arrays()
    q, masks, motion = analyze_arrays(a, 1280, 720)
    s = segment(a)
    destination = tmp_path / s["id"]
    destination.mkdir()
    plots = plot_segment(a, masks, motion, s, destination)
    assert plots == ["hip.png"] and (destination / "hip.png").stat().st_size > 2000
    report = {"segments": [{"segment": s, "quality": q, "plots": plots,
                            "prior_overlay_review": {"assessment_pt": "Pendente", "human_assessment": "<script>test</script>"}}]}
    render_report(report, tmp_path / "report.html")
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "&lt;script&gt;" in html and "política: pendente" in html
    with pytest.raises(FileExistsError):
        render_report(report, tmp_path / "report.html")


@pytest.mark.parametrize("output", ["data/raw/new", "docs/new", "../outside", "data/processed"])
def test_analysis_cannot_write_protected_destinations(tmp_path, output):
    with pytest.raises(ValueError):
        run_quality(tmp_path, "not-opened", "not-opened", "not-opened", output)


def test_existing_output_cannot_be_overwritten(tmp_path):
    output = tmp_path / "data/processed/existing"
    output.mkdir(parents=True)
    with pytest.raises(ValueError, match="nova"):
        run_quality(tmp_path, "not-opened", "not-opened", "not-opened", "data/processed/existing")
