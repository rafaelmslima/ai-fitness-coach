"""Testes de vídeo minúsculo sintético; não representam dados do MM-Fit."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np
import pytest

from scripts.inspect_video import (
    annotation_intervals,
    annotation_to_video_index,
    frame_to_seconds,
    generate_previews,
    inspect_video,
    main,
    open_video,
    preview_indices,
    read_frame,
    sample_indices,
    scan_video,
)


@pytest.fixture
def small_video(tmp_path):
    path = tmp_path / "tiny.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (96, 64))
    assert writer.isOpened(), "Codec MJPG necessário para os testes locais."
    try:
        for index in range(20):
            image = np.zeros((64, 96, 3), dtype=np.uint8)
            image[:, :, 1] = index * 10
            cv2.rectangle(image, (index * 3, 8), (index * 3 + 15, 40), (255, 0, 0), -1)
            writer.write(image)
    finally:
        writer.release()
    return path


@pytest.fixture
def small_labels(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_bytes(b"0,9,5,squats\n10,19,5,bicep_curls\n")
    return path


def test_metadata_and_sequential_decode(small_video):
    before = hashlib.sha256(small_video.read_bytes()).hexdigest()
    metadata = inspect_video(small_video)
    assert metadata["fps_reported"] == pytest.approx(10)
    assert metadata["frame_count_reported"] == 20
    assert (metadata["width"], metadata["height"]) == (96, 64)
    assert metadata["duration_nominal_seconds"] == pytest.approx(2)
    assert metadata["last_frame_nominal_seconds"] == pytest.approx(1.9)
    scan = scan_video(small_video, [5])
    assert scan["decoded_frame_count"] == 20
    assert scan["matches_reported_frame_count"] is True
    assert scan["backwards_timestamp_steps"] == 0
    assert scan["duplicate_timestamp_steps"] == 0
    assert scan["max_nominal_timestamp_residual_msec"] < 1e-5
    assert [item["video_index"] for item in scan["samples"]] == [0, 5, 19]
    assert hashlib.sha256(small_video.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("index, fps, seconds", [(0, 30, 0), (30, 30, 1), (45, 30, 1.5)])
def test_video_frame_time(index, fps, seconds):
    assert frame_to_seconds(index, fps) == pytest.approx(seconds)


@pytest.mark.parametrize("index, fps", [(-1, 30), (1.5, 30), (1, 0), (1, -1), (1, float("nan")), (1, float("inf"))])
def test_frame_time_rejects_invalid_inputs(index, fps):
    with pytest.raises(ValueError):
        frame_to_seconds(index, fps)


def test_explicit_origins_offsets_and_interval_bounds(small_video, small_labels):
    assert annotation_to_video_index(1, origin=1) == 0
    assert annotation_to_video_index(1, origin=0) == 1
    assert annotation_to_video_index(12, origin=1, offset_frames=-3) == 8
    with pytest.raises(ValueError):
        annotation_to_video_index(1, origin=2)
    metadata = inspect_video(small_video)
    unknown = annotation_intervals(small_labels, metadata)
    assert unknown[0]["mapping_status"] == "not_mapped"
    assert "video_start_index" not in unknown[0]
    mapped = annotation_intervals(small_labels, metadata, origin=0)
    assert mapped[0]["video_start_index"] == 0
    assert mapped[1]["video_end_index"] == 19
    assert all(item["within_video_bounds"] for item in mapped)
    assert all(item["mapping_status"] == "unverified_hypothesis" for item in mapped)
    shifted = annotation_intervals(small_labels, metadata, origin=1)
    assert shifted[0]["within_video_bounds"] is False
    assert shifted[0]["nominal_start_seconds"] is None
    with pytest.raises(ValueError, match="origem"):
        annotation_intervals(small_labels, metadata, offset_frames=1)


def test_random_access_matches_sequential_frames(small_video):
    scan = scan_video(small_video, [4, 5])
    expected = {item["video_index"]: item["decoded_sha256"] for item in scan["samples"]}
    with open_video(small_video) as capture:
        for index in (19, 0, 5, 4):
            frame, report = read_frame(capture, index)
            assert report["decoded_sha256"] == expected[index]
            assert frame.shape == (64, 96, 3)
        assert expected[4] != expected[5]
        for index in (-1, 20):
            with pytest.raises(ValueError):
                read_frame(capture, index)


def test_inclusive_sampling():
    assert sample_indices(10, 14) == [10, 11, 12, 13, 14]
    assert sample_indices(10, 10) == [10]
    with pytest.raises(ValueError):
        sample_indices(14, 10)
    assert preview_indices(10, 14, 5, 30) == [5, 10, 11, 12, 13, 14, 19]
    assert preview_indices(0, 4, 5, 5) == [0, 1, 2, 3, 4]
    with pytest.raises(ValueError):
        preview_indices(0, 5, 5, 5)


def test_previews_preserve_original_and_are_decodable(small_video, small_labels, tmp_path):
    before = small_video.read_bytes()
    intervals = annotation_intervals(small_labels, inspect_video(small_video), origin=0)
    indices = [index for item in intervals for index in sample_indices(item["video_start_index"], item["video_end_index"])]
    scan = scan_video(small_video, indices)
    output = tmp_path / "derived"
    report = generate_previews(small_video, intervals, output, scan=scan, tile_width=96)
    assert len(report["artifacts"]) == 4  # Duas classes, com imagem e clipe cada.
    assert all(item["matches_sequential_decode"] for item in report["random_access_samples"])
    for item in report["artifacts"]:
        path = Path(item["path"])
        assert path.stat().st_size > 0
        if item["kind"] == "contact_sheet":
            assert cv2.imread(str(path)) is not None
        else:
            assert inspect_video(path)["frame_count_reported"] == item["frame_count"]
    assert small_video.read_bytes() == before
    with pytest.raises(ValueError, match="já existe"):
        generate_previews(small_video, intervals, output)


def test_previews_require_mapping_and_safe_duration(small_video, small_labels, tmp_path):
    intervals = annotation_intervals(small_labels, inspect_video(small_video))
    with pytest.raises(ValueError, match="mapeados"):
        generate_previews(small_video, intervals, tmp_path / "unknown")
    with pytest.raises(ValueError, match="cinco segundos"):
        generate_previews(small_video, intervals, tmp_path / "long", clip_seconds=10)


def test_bad_video_and_cli_errors(tmp_path, capsys):
    path = tmp_path / "broken.mp4"
    path.write_bytes(b"invalid video")
    with pytest.raises(ValueError):
        inspect_video(path)
    assert main([str(path)]) == 2
    assert "error" in json.loads(capsys.readouterr().err)
    assert main([str(path), "--annotation-origin", "0"]) == 2
    assert "error" in json.loads(capsys.readouterr().err)


def test_cli_runs_directly_without_assuming_alignment(small_video, small_labels, tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts/inspect_video.py"
    report_path = tmp_path / "report.json"
    process = subprocess.run(
        [sys.executable, str(script), str(small_video), "--labels", str(small_labels), "--scan", "--report", str(report_path)],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert process.returncode == 0, process.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["alignment_status"] == "not_established"
    assert report["target_intervals"][0]["mapping_status"] == "not_mapped"
    assert report["sequential_scan"]["decoded_frame_count"] == 20
