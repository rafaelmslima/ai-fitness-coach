"""RA-17: grade de 30 Hz a partir dos PTS, antes de qualquer inferência."""

import numpy as np
import pytest

from src.models.temporal_grid import GridError, detector_timestamps, plan_grid


def cfr(fps, n=301, origin=0.0):
    return origin + np.arange(n) * 1000 / fps


@pytest.mark.parametrize("fps,kind", [
    (29.97, "interp"), (25, "interp"), (24, "interp"), (20, "interp"),
    (15, "interp"), (60, "snap"), (59.94, "nearest"),
])
def test_regular_sources(fps, kind):
    pts = cfr(fps)
    plan = plan_grid(pts)
    assert plan.measured_fps == pytest.approx(fps)
    assert plan.constant
    assert plan.counts[kind] > 0
    assert plan.counts["empty"] == 0
    assert plan.slot_times_ms[-1] <= pts[-1] + 1e-9
    if fps >= 59:
        assert len(plan.needed_frames) == len(plan.slot_kind)
    assert np.all(np.diff(detector_timestamps(pts, plan.needed_frames)) > 0)


@pytest.mark.parametrize("last_quantization", [0, -.25, .25])
def test_30_cfr_preserves_every_timestamp_including_final_snap(last_quantization):
    pts = cfr(30, origin=250)
    pts[-1] += last_quantization
    plan = plan_grid(pts)
    assert plan.counts == {"snap": len(pts), "nearest": 0, "interp": 0, "empty": 0}
    np.testing.assert_array_equal(plan.needed_frames, np.arange(len(pts)))
    np.testing.assert_array_equal(plan.timestamps_msec_raw, pts)


def test_jitter_and_missing_frame_use_interpolation():
    pts = cfr(30, n=61)
    pts[1::2] += 5
    pts[2::2] -= 5
    jitter = plan_grid(pts)
    assert not jitter.constant and jitter.counts["interp"] > 0
    assert np.all(np.diff(jitter.timestamps_msec_raw) > 0)
    missing = plan_grid(np.delete(cfr(30, n=61), 15))
    assert missing.slot_kind[15] == "interp"
    assert missing.weight[15] == pytest.approx(.5)
    assert missing.src_lo[15] == 14 and missing.src_hi[15] == 15


def test_gap_is_empty_without_extrapolation():
    plan = plan_grid(np.delete(cfr(30, n=61), np.arange(15, 20)))
    assert plan.max_gap_ms == pytest.approx(200)
    assert plan.slot_kind[15:20].tolist() == ["empty"] * 5
    assert plan.src_lo[15:20].tolist() == [-1] * 5


@pytest.mark.parametrize("pts", [[0, 33, 33], [0, 33, 20], [0, np.nan], [-1, 20], [0, np.inf], [0]])
def test_unreliable_pts(pts):
    with pytest.raises(GridError, match="PTS") as error:
        plan_grid(pts)
    assert error.value.code == "UNRELIABLE_TIMESTAMPS"


def test_under_minimum_is_rejected_using_measured_fps():
    with pytest.raises(GridError, match="12.0") as error:
        plan_grid(cfr(12))
    assert error.value.code == "UNSUPPORTED_FPS"


def test_detector_timestamps_keep_elapsed_origin_and_guard_rounding_collisions():
    assert detector_timestamps(np.array([900., 900.4, 900.49, 935.]), np.arange(4)).tolist() == [0, 1, 2, 35]
