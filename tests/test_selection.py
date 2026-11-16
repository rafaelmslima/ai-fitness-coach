"""Validação estrutural não aprova visualmente os exercícios."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np
import pytest

from src.data.selection import (
    approved_segments, build_manifest, central_candidate,
    validate_annotations, validate_manifest,
)
from scripts.review_alignment import boundary_indices, hashes, prepare, render_report, validate_sources


@pytest.fixture
def rows():
    return [
        {"csv_record": 1, "start_frame": 0, "end_frame": 19, "repetitions": 5, "activity": "squats"},
        {"csv_record": 2, "start_frame": 20, "end_frame": 39, "repetitions": 5, "activity": "bicep_curls"},
        {"csv_record": 3, "start_frame": 40, "end_frame": 42, "repetitions": 1, "activity": "jumping_jacks"},
    ]


@pytest.fixture
def manifest(rows):
    video = {"path": "data/raw/tiny.avi", "sha256": "a"*64, "md5": "b"*32, "fps": 10, "frame_count": 60}
    labels = {"path": "data/raw/labels.csv", "sha256": "c"*64}
    return build_manifest("test", video, labels, rows, window_frames=5, context_frames=2, step_frames=1)


def test_candidates_are_partial_and_never_approved(manifest):
    summary = validate_manifest(manifest)
    assert summary == {"entries": 3, "pending_human": 3, "approved_human": 0, "rejected_human": 0, "candidates": 2}
    assert central_candidate(0, 19, 5) == {"start": 7, "end": 11}
    assert central_candidate(40, 42, 5) is None
    assert approved_segments(manifest) == []
    assert all(item["selection_repetitions"] is None for item in manifest["entries"])
    assert all(item["revised_video_frames"] is None for item in manifest["entries"])


def test_human_decision_is_required_and_respected(manifest):
    item = manifest["entries"][0]
    item.update(status="approved_human", assessment="reliable_interior", usable_for_pose=True)
    with pytest.raises(ValueError, match="revisor"):
        validate_manifest(manifest)
    item["human_review"] = {"reviewer": "Reviewer in unit test", "reviewed_at": "2026-11-15T12:00:00-03:00", "reason": "Synthetic test decision, not MM-Fit approval."}
    selected = approved_segments(manifest)
    assert len(selected) == 1 and selected[0]["video_frames"] == {"start": 7, "end": 11}
    assert selected[0]["repetitions"] is None
    item.update(status="rejected_human", assessment="needs_review", usable_for_pose=False)
    assert approved_segments(manifest) == []


@pytest.mark.parametrize("field, value", [
    ("selection_repetitions", 5),
    ("selection_repetitions", 0),
    ("selection_is_complete_series", True),
    ("usable_for_pose", True),
    ("assessment", "reliable_interior"),
    ("status", "approved_by_algorithm"),
    ("candidate_video_frames", {"start": -1, "end": 4}),
    ("candidate_video_frames", {"start": 0, "end": 19}),
    ("candidate_video_frames", {"start": 15, "end": 60}),
    ("candidate_video_frames", {"start": 10, "end": 9}),
    ("candidate_video_frames", {"start": True, "end": 9}),
    ("revised_video_frames", {"start": 6, "end": 10}),
    ("exercise", "invented_class"),
    ("session", "another_session"),
    ("justification", ""),
])
def test_unsafe_manifest_edits_fail(manifest, field, value):
    manifest["entries"][0][field] = value
    with pytest.raises(ValueError):
        validate_manifest(manifest)


def test_revised_frames_need_a_justified_human_decision(manifest):
    item = manifest["entries"][0]
    item.update(status="approved_human", assessment="reliable_interior", usable_for_pose=True,
                revised_video_frames={"start": 6, "end": 10})
    item["human_review"] = {"reviewer": "Test reviewer", "reviewed_at": "2026-11-15T12:00:00Z", "reason": "Test only."}
    with pytest.raises(ValueError, match="justificativa"):
        validate_manifest(manifest)
    item["revision_justification"] = "Synthetic boundary review, no correction to originals."
    assert approved_segments(manifest)[0]["video_frames"] == {"start": 6, "end": 10}
    item["human_review"]["reviewed_at"] = "2026-11-15T12:00:00"
    with pytest.raises(ValueError, match="fuso"):
        validate_manifest(manifest)


def test_original_annotations_cannot_be_changed_or_omitted(manifest, rows):
    validate_annotations(manifest, rows)
    changed = deepcopy(manifest)
    changed["entries"][0]["original_repetitions"] = 99
    with pytest.raises(ValueError, match="diverge"):
        validate_annotations(changed, rows)
    changed = deepcopy(manifest)
    changed["entries"].pop()
    with pytest.raises(ValueError, match="exatamente"):
        validate_annotations(changed, rows)
    changed = deepcopy(manifest)
    changed["entries"][1]["id"] = changed["entries"][0]["id"]
    with pytest.raises(ValueError, match="duplicado"):
        validate_manifest(changed)


@pytest.mark.parametrize("key, value", [("offset_frames", -80), ("scale", 0.999), ("csv_origin", 0)])
def test_no_global_correction_is_silently_assumed(manifest, key, value):
    manifest["mapping"][key] = value
    with pytest.raises(ValueError, match="calibração"):
        validate_manifest(manifest)


def test_paths_and_boundary_sampling(manifest):
    assert boundary_indices(10, 4, 2, 30) == [6, 8, 9, 10, 11, 12, 14]
    assert boundary_indices(0, 4, 2, 5) == [0, 1, 2, 4]
    with pytest.raises(ValueError):
        boundary_indices(30, 4, 2, 30)
    manifest["sources"]["video"]["path"] = "../outside.mp4"
    with pytest.raises(ValueError, match="travessia"):
        validate_manifest(manifest)


@pytest.mark.parametrize("session", ["../raw", "unsafe/name"])
def test_session_cannot_escape_generated_evidence_paths(manifest, session):
    manifest["session"] = session
    with pytest.raises(ValueError, match="Sessão"):
        validate_manifest(manifest)


@pytest.fixture
def real_files(tmp_path):
    raw = tmp_path / "data/raw"
    raw.mkdir(parents=True)
    video = raw / "tiny.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (96, 64))
    assert writer.isOpened()
    try:
        for index in range(60):
            frame = np.full((64, 96, 3), (index*3) % 256, np.uint8)
            writer.write(frame)
    finally:
        writer.release()
    labels = raw / "labels.csv"
    labels.write_bytes(b"0,19,5,squats\n20,39,5,bicep_curls\n40,42,1,jumping_jacks\n")
    return tmp_path, video, labels


def test_prepare_report_and_source_validation_are_read_only(real_files):
    root, video, labels = real_files
    before = hashes(video), hashes(labels)
    result = prepare(root, Path("data/raw/tiny.avi"), Path("data/raw/labels.csv"), Path("data/processed/review"), Path("docs/manifest.json"),
                     session="test", window_seconds=0.5, context_seconds=0.2, step_frames=2, tile_width=96,
                     expected_md5=before[0]["md5"])
    assert validate_sources(result, root)["approved_segments"] == []
    result["entries"][0]["assistant_observation"] = "<script>unsafe</script>"
    render_report(result, root, Path("data/processed/review/index.html"))
    html = (root / "data/processed/review/index.html").read_text(encoding="utf-8")
    assert "&lt;script&gt;unsafe&lt;/script&gt;" in html
    assert "0 aprovadas" in html
    assert before == (hashes(video), hashes(labels))
    with pytest.raises(ValueError, match="já existe"):
        render_report(result, root, Path("data/processed/review/index.html"))
    with pytest.raises(ValueError, match="data/raw"):
        render_report(result, root, Path("data/raw/new.html"))
    labels.write_bytes(labels.read_bytes()+b"\n")
    with pytest.raises(ValueError, match="CSV"):
        validate_sources(result, root)


def test_cli_validation_preserves_pending_decisions(real_files):
    root, _, _ = real_files
    result = prepare(root, Path("data/raw/tiny.avi"), Path("data/raw/labels.csv"), Path("data/processed/review"), Path("docs/manifest.json"),
                     session="test", window_seconds=0.5, context_seconds=0.2, step_frames=2, tile_width=96)
    script = Path(__file__).resolve().parents[1] / "scripts/review_alignment.py"
    process = subprocess.run([sys.executable, str(script), "--project-root", str(root), "validate", "--manifest", "docs/manifest.json"],
                             capture_output=True, text=True, encoding="utf-8", check=False)
    assert process.returncode == 0, process.stderr
    summary = json.loads(process.stdout)
    assert summary["pending_human"] == 3 and summary["approved_segments"] == []
    assert result["entries"][0]["human_review"]["reviewer"] is None
