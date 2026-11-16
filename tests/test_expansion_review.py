"""Novas filas não promovem dados e não confundem a origem de decisões humanas."""

import json

import cv2
import numpy as np
import pytest

from scripts.prepare_review_round2 import render_page
from src.data.acquisition import digest
from src.data.expansion_review import OUT, session_materials, validate_expansion_response


def test_expansion_page_uses_own_title_reports_and_export_name(tmp_path):
    item = {"segment_id": "w13-row028", "session": "w13", "participant_id": 4, "exercise": "jumping_jacks",
            "display_video_frames": {"start": 10, "end": 129}, "proposed_video_frames": {"start": 10, "end": 129},
            "original_frames": {"start": 0, "end": 300}, "requires_manual_frame_selection": False,
            "fps": 30, "reason": "Pending", "preview": {"path": "clips/new.webm", "poster_path": "clips/new.jpg"},
            "temporal_sheet": "clips/temporal.jpg"}
    queue = {"entries": [item], "round_id": "expansion", "queue_manifest_sha256": "a" * 64,
             "page_title": "Expansion <safe>", "heading": "New people", "export_filename": "new_decisions.json",
             "session_reports": {"w13": "alignment/review.html"}}
    html = render_page(queue, tmp_path, tmp_path)
    assert "<title>Expansion &lt;safe&gt;</title>" in html and "New people" in html
    assert "new_decisions.json" in html and "alignment/review.html" in html and "clips/temporal.jpg" in html
    assert "w16-row030" not in html and "w18-row028" not in html


def test_export_validation_is_bound_to_new_queue_without_writing_approval(tmp_path):
    folder = tmp_path / OUT
    folder.mkdir(parents=True)
    path = folder / "review_manifest.json"
    entry = {"segment_id": "x-row001", "requires_manual_frame_selection": False,
             "proposed_video_frames": {"start": 20, "end": 139}, "display_video_frames": {"start": 20, "end": 139},
             "original_frames": {"start": 0, "end": 300}}
    path.write_text(json.dumps({"round_id": "new-round", "entries": [entry]}))
    before = path.read_bytes()
    response = {"round_id": "new-round", "queue_manifest_sha256": digest(path),
                "decisions": [{"segment_id": "x-row001", "status": "pendente"}]}
    assert validate_expansion_response(tmp_path, response)["manifest_approvals_written"] == 0
    assert path.read_bytes() == before
    response["round_id"] = "old-round"
    with pytest.raises(ValueError, match="versão"):
        validate_expansion_response(tmp_path, response)


def test_small_video_generates_only_pending_materials_and_preserves_originals(tmp_path):
    video = tmp_path / "data/raw/tiny.avi"
    video.parent.mkdir(parents=True)
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (96, 64))
    assert writer.isOpened()
    for i in range(100):
        writer.write(np.full((64, 96, 3), i, dtype=np.uint8))
    writer.release()
    labels = video.with_suffix(".csv")
    labels.write_text("0,89,7,squats\n")
    output = tmp_path / "new_review"
    output.mkdir()
    before = {video: digest(video), labels: digest(labels)}
    receipt = {"path": "data/raw/tiny.avi", "md5": digest(video, "md5"), "sha256": digest(video)}
    state = session_materials(tmp_path, {"session": "tiny", "participant_id": 4, "labels_path": "data/raw/tiny.csv"}, receipt, output)
    assert state["summary"]["approved_human"] == 0 and state["status"] == "pending_human"
    assert len(state["entries"]) == 1 and state["entries"][0]["selection_repetitions"] is None
    assert state["entries"][0]["preview"]["frames_decoded"] == 40
    assert (tmp_path / state["entries"][0]["temporal_sheet"]).is_file()
    assert all(digest(p) == sha for p, sha in before.items())
    manifest = json.loads((tmp_path / state["manifest_path"]).read_text(encoding="utf-8"))
    assert manifest["entries"][0]["original_repetitions"] == 7
    assert manifest["entries"][0]["human_review"]["reviewer"] is None
