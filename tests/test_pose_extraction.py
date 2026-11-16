"""Testes pequenos e controlados; não substituem a execução real nem a revisão visual."""

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.pose.extraction import (
    VideoClock, draw_overlay, extract_segment, plan_segments, quality_masks, result_arrays,
    run_extraction, segment_frames, sha256, to_rgb, validate_arrays,
)
from scripts.inspect_video import open_video

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Point:
    x: float = .4
    y: float = .6
    z: float = -.1
    visibility: float | None = .9
    presence: float | None = .95


@dataclass
class Result:
    pose_landmarks: list
    pose_world_landmarks: list
    segmentation_masks: None = None


def pose():
    return Result([[Point() for _ in range(33)]], [[Point(z=2.7) for _ in range(33)]])


def test_plan_respects_real_human_decisions_and_partial_windows():
    manifest_path = ROOT / "docs/manifests/w16_selection_v2.json"
    original = manifest_path.read_bytes()
    m = json.loads(original)
    before = deepcopy(m)
    segments = plan_segments(m)
    assert len(segments) == 3
    assert sum(s["video_frames"]["end"] - s["video_frames"]["start"] + 1 for s in segments) == 360
    assert [s["id"] for s in segments] == ["w16-row001", "w16-row024", "w16-row031"]
    assert all(s["repetitions"] is None for s in segments)
    assert before == m and manifest_path.read_bytes() == original


def test_v1_and_missing_approval_cannot_start_extraction():
    m = json.loads((ROOT / "docs/manifests/w16_selection_v1.json").read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="exatamente"):
        plan_segments(m)
    m = json.loads((ROOT / "docs/manifests/w16_selection_v2.json").read_text(encoding="utf-8"))
    entry = m["entries"][0]
    entry.update(status="pending_human", assessment="candidate_interior", usable_for_pose=False)
    with pytest.raises(ValueError):
        plan_segments(m)


@pytest.mark.parametrize("fps", [0, -1, float("nan"), float("inf")])
def test_clock_rejects_invalid_fps(fps):
    with pytest.raises(ValueError):
        VideoClock(fps)


def test_clock_keeps_absolute_pts_and_rounds_monotonically():
    clock = VideoClock(30)
    results = [clock.next(i, i * 1000 / 30) for i in range(61052, 61172)]
    assert results[0] == (2035067, "opencv_pos_msec", None)
    assert results[-1][0] == 2039033
    assert all(a[0] < b[0] for a, b in zip(results, results[1:]))


@pytest.mark.parametrize("bad", [float("nan"), -1, 100, 99, 20000])
def test_clock_records_invalid_duplicate_regressive_or_shifted_pts(bad):
    clock = VideoClock(30)
    assert clock.next(3, 100)[0] == 100
    used, source, reason = clock.next(4, bad)
    assert used == 133 and source == "frame_index_fps" and reason
    assert clock.next(5, 166.666)[1] == "frame_index_fps"  # não alterna referências


def test_clock_explicit_guard_for_millisecond_collision():
    clock = VideoClock(2000)
    assert clock.next(0, 0)[0] == 0
    assert clock.next(1, .5) == (1, "opencv_pos_msec+monotonic_guard", "millisecond_rounding_collision")


def test_bgr_to_rgb_without_mutating_original():
    bgr = np.array([[[10, 20, 30]]], dtype=np.uint8)
    assert to_rgb(bgr).tolist() == [[[30, 20, 10]]]
    assert bgr.tolist() == [[[10, 20, 30]]]
    with pytest.raises(ValueError):
        to_rgb(bgr.astype(float))


def test_preview_captions_do_not_cover_the_video_image():
    bgr = np.full((64, 96, 3), (33, 44, 55), dtype=np.uint8)
    original = bgr.copy()
    preview = draw_overlay(bgr, np.full((33, 5), np.nan), False, [], "test")
    assert preview.shape == (408, 640, 3)
    np.testing.assert_array_equal(preview[48:], cv2.resize(bgr, (640, 360)))
    np.testing.assert_array_equal(bgr, original)


def test_absence_is_distinct_from_low_visibility_and_optional_presence():
    found, normalized, world = result_arrays(Result([], []))
    assert not found and np.isnan(normalized).all() and np.isnan(world).all()
    result = pose()
    result.pose_landmarks[0][15] = Point(x=1.12, visibility=.07, presence=None)
    found, normalized, world = result_arrays(result)
    assert found
    assert normalized[15, 0] == 1.12 and normalized[15, 3] == .07
    assert np.isnan(normalized[15, 4]) and world[15, 2] == 2.7
    original = normalized.copy()
    masks = quality_masks(normalized, found)
    assert masks["low_visibility"][15] and not masks["in_frame_xy"][15]
    assert not masks["score_available"][15, 1]
    np.testing.assert_array_equal(normalized, original)


@pytest.mark.parametrize("result", [Result([[Point()]], []), Result([[], []], []), Result([], [[Point() for _ in range(33)]])])
def test_unexpected_result_shape_is_rejected(result):
    with pytest.raises(ValueError):
        result_arrays(result)


@pytest.fixture
def tiny_video(tmp_path):
    path = tmp_path / "original.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (96, 64))
    assert writer.isOpened(), "Codec MJPG necessário para teste local."
    try:
        for i in range(12):
            writer.write(np.full((64, 96, 3), (i * 10, 30, 90), dtype=np.uint8))
    finally:
        writer.release()
    return path


@pytest.mark.parametrize("start,end", [(0, 0), (3, 6), (11, 11)])
def test_inclusive_limits_without_extra_frame(tiny_video, start, end):
    before = sha256(tiny_video)
    with open_video(tiny_video) as capture:
        frames = list(segment_frames(capture, start, end))
        assert int(capture.get(cv2.CAP_PROP_POS_FRAMES)) == end + 1
    assert [f[0] for f in frames] == list(range(start, end + 1))
    assert before == sha256(tiny_video)


@pytest.mark.parametrize("start,end", [(-1, 2), (3, 2), (1, 12)])
def test_out_of_range_segment_rejected(tiny_video, start, end):
    with open_video(tiny_video) as capture, pytest.raises(ValueError):
        list(segment_frames(capture, start, end))


def test_tiny_video_pipeline_schema_raw_outputs_absence_and_preservation(tiny_video, tmp_path):
    before = sha256(tiny_video)
    calls = []

    @contextmanager
    def fake_factory(model):
        def detect(rgb, timestamp):
            calls.append((timestamp, rgb.shape, rgb.flags.c_contiguous))
            if len(calls) == 2:
                return Result([], [])
            result = pose()
            result.pose_landmarks[0][15] = Point(x=1.12, visibility=.07, presence=None)
            return result
        yield detect

    segment = {"id": "test-row001", "session": "test", "exercise": "squats",
               "video_frames": {"start": 3, "end": 6}, "repetitions": None}
    output = tmp_path / "derived"
    metadata = extract_segment(tiny_video, segment, output, 10, fake_factory, None, [(11, 13)])
    assert [c[0] for c in calls] == [300, 400, 500, 600]
    assert all(c[1:] == ((64, 96, 3), True) for c in calls)
    assert metadata["quality"]["frames_processed"] == 4
    assert metadata["quality"]["frames_with_pose"] == 3
    assert metadata["quality"]["detection_percent"] == 75
    assert metadata["preview_decoded_frames"] == 4
    assert metadata["preview_review_status"] == "pending_human"
    assert metadata["selection_repetitions"] is None
    with np.load(output / "landmarks.npz", allow_pickle=False) as archive:
        arrays = dict(archive)
    validate_arrays(arrays, 3, 6)
    assert arrays["landmarks"].shape == (4, 33, 5)
    assert np.isnan(arrays["landmarks"][1]).all()
    assert arrays["landmarks"][0, 15, 0] == 1.12
    assert arrays["session"].tolist() == ["test"] * 4
    raw = [json.loads(line) for line in (output / "raw_results.jsonl").read_text().splitlines()]
    assert raw[1]["result"]["pose_landmarks"] == [] and not raw[1]["pose_detected"]
    assert raw[0]["result"]["pose_landmarks"][0][15]["presence"] is None
    assert raw[0]["frame_index"] == 3 and raw[-1]["frame_index"] == 6
    assert sha256(tiny_video) == before
    assert (output / "review.jpg").is_file()
    assert (output / "temporal_review.jpg").is_file()
    with pytest.raises(FileExistsError):
        extract_segment(tiny_video, segment, output, 10, fake_factory, None, [])
    broken = dict(arrays, timestamp_ms=np.array([300, 400, 400, 600]))
    with pytest.raises(ValueError, match="Timestamps"):
        validate_arrays(broken, 3, 6)
    broken = {k: v.copy() for k, v in arrays.items()}
    broken["landmarks"][1] = 0
    with pytest.raises(ValueError, match="indevidamente"):
        validate_arrays(broken, 3, 6)


@pytest.mark.parametrize("output", ["data/raw/new", "docs/new", "../outside", "data/processed"])
def test_cli_output_cannot_overwrite_protected_paths(tmp_path, output):
    with pytest.raises(ValueError):
        run_extraction(tmp_path, "not-opened.json", "not-opened.json", output)


def test_existing_output_is_preserved(tmp_path):
    output = tmp_path / "data/processed/existing"
    output.mkdir(parents=True)
    marker = output / "keep.txt"
    marker.write_bytes(b"preserve")
    with pytest.raises(ValueError, match="NOVA"):
        run_extraction(tmp_path, "not-opened.json", "not-opened.json", "data/processed/existing")
    assert marker.read_bytes() == b"preserve"
