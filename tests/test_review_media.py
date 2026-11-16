"""Regressão: MP4 legível pelo OpenCV não garante vídeo compatível com HTML."""

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from scripts.repair_review_videos import repair
from src.reporting.review_media import browser_writer, render_review_index


@pytest.fixture
def review_fixture(tmp_path):
    output = tmp_path / "data/processed/training_preparation/stage4_1"
    output.mkdir(parents=True)
    source = output / "old clip.mp4"
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"mp4v"), 30, (160, 120))
    assert writer.isOpened()
    for i in range(6):
        writer.write(np.full((120, 160, 3), i * 35, dtype=np.uint8))
    writer.release()
    clip = {"segment_id": "w05-row001", "exercise_hypothesis_from_csv": "squats",
            "frames": {"start": 3033, "end": 3038}, "frames_decoded": 6, "status": "pending_human",
            "path": source.relative_to(tmp_path).as_posix(), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
    inventory = output / "consolidated_inventory.json"
    inventory.write_text(json.dumps({"review_preparations": [{"session": "w05", "participant_id": 2,
                                                             "priority_clips": [clip]}]}), encoding="utf-8")
    (output / "review_index.html").write_text("<html>old mp4 player</html>", encoding="utf-8")
    return tmp_path, output, source, inventory


def test_repair_preserves_originals_and_encodes_same_frames_in_vp8(review_fixture):
    root, output, source, inventory = review_fixture
    before = {p: p.read_bytes() for p in (source, inventory, output / "review_index.html")}
    result = repair(root)
    clip = result["clips"][0]
    assert clip["codec"] == "VP80" and clip["frames_decoded"] == 6
    assert clip["fps"] == pytest.approx(30)
    assert (clip["width"], clip["height"]) == (160, 120)
    assert clip["frames"] == {"start": 3033, "end": 3038}
    assert clip["status"] == "pending_human" and clip["repetitions"] is None
    assert source.read_bytes() == before[source] and inventory.read_bytes() == before[inventory]
    assert (output / "review_index_v1_mp4v.html").read_bytes() == before[output / "review_index.html"]
    html = (output / "review_index.html").read_text(encoding="utf-8")
    assert "video/webm; codecs=&quot;vp8&quot;" in html and "poster=" in html and "Abrir clipe" in html
    assert (root / clip["poster_path"]).is_file() and result["new_download_bytes"] == 0
    with pytest.raises(FileExistsError):
        repair(root)


def test_repair_rejects_changed_source_and_keeps_page(review_fixture):
    root, output, source, _ = review_fixture
    original_html = (output / "review_index.html").read_bytes()
    with source.open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="comprovante"):
        repair(root)
    assert (output / "review_index.html").read_bytes() == original_html


@pytest.mark.parametrize("fps", [0, float("nan"), float("inf")])
def test_browser_writer_rejects_invalid_fps(tmp_path, fps):
    with pytest.raises(ValueError):
        browser_writer(tmp_path / "preview.webm", fps, (160, 120))
    assert not (tmp_path / "preview.webm").exists()


def test_index_rejects_mp4_and_escapes_labels(tmp_path):
    state = {"session": "w05", "priority_clips": [{"segment_id": "<unsafe>",
             "exercise_hypothesis_from_csv": "squats", "frames": {"start": 1, "end": 2}, "path": "old.mp4"}]}
    with pytest.raises(ValueError, match="WebM"):
        render_review_index([state], tmp_path, tmp_path)
    state["priority_clips"][0]["path"] = "new clip.webm"
    html = render_review_index([state], tmp_path, tmp_path)
    assert "&lt;unsafe&gt;" in html and "new%20clip.webm" in html and "<unsafe>" not in html
