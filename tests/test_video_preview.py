"""Regressão da reprodução: MP4V legível não é uma prévia HTML compatível."""

import hashlib
from pathlib import Path
import tempfile

import cv2
import numpy as np
import pytest

from app.video_preview import prepare_video_preview
from src.reporting.review_media import inspect_preview


def test_mp4v_preview_is_webm_with_same_frames_and_original_preserved(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"mp4v"), 30, (160, 120))
    assert writer.isOpened()
    for index in range(12):
        writer.write(np.full((120, 160, 3), index * 15, dtype=np.uint8))
    writer.release()
    data = source.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    temporary_root = tmp_path / "temporary"
    temporary_root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary_root))

    preview, mime, converted = prepare_video_preview(data)

    assert converted and mime == "video/webm" and preview[:4] == b"\x1aE\xdf\xa3"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    assert list(temporary_root.iterdir()) == []
    target = tmp_path / "result.webm"
    target.write_bytes(preview)
    info = inspect_preview(target)
    assert info["codec"] == "VP80" and info["frames_decoded"] == 12
    assert info["fps"] == pytest.approx(30)
    assert (info["width"], info["height"]) == (160, 120)


def test_h264_keeps_original_bytes_and_audio(monkeypatch):
    class Capture:
        def isOpened(self): return True
        def get(self, prop): return cv2.VideoWriter_fourcc(*"avc1")
        def release(self): pass
    monkeypatch.setattr(cv2, "VideoCapture", lambda path: Capture())
    data = b"h264 fixture: no conversion expected"
    assert prepare_video_preview(data) == (data, "video/mp4", False)


def test_invalid_preview_cleans_temporary_files(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    with pytest.raises(ValueError, match="decodificar"):
        prepare_video_preview(b"invalid video")
    assert list(tmp_path.iterdir()) == []
