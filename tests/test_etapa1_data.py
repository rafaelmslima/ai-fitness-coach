"""Protege a divisão, o cache reservado e a concorrência da preparação de dados."""

from pathlib import Path

import numpy as np
import pytest

from scripts import prepare_mendeley_v2 as prep
from scripts.download_mendeley_v2 import checked_path
from scripts.report_etapa1_dados import selection


def test_split_is_deterministic_and_non_overlapping():
    subjects = [f"subject_{i:03}" for i in range(1, 27)]
    split = prep.roles_for(reversed(subjects))
    assert split == prep.roles_for(subjects)
    assert tuple(len(split[key]) for key in ("train", "validation", "test")) == (16, 4, 6)
    assert sorted(split["train"] + split["validation"] + split["test"]) == subjects


def test_paths_preserve_catalog_root(tmp_path):
    with pytest.raises(ValueError, match="inválido"):
        checked_path(tmp_path, "Dataset Subject-wise/../video.mp4")


def test_reserved_pose_is_published_without_quality(tmp_path, monkeypatch):
    row = {
        "path": "Dataset Subject-wise/subject_002/squat/good/front/sample.mp4",
        "subject_id": "subject_002", "exercise": "squat", "form": "good", "view": "front", "split": "test",
    }
    monkeypatch.setattr(prep, "extract_video", lambda *_: (
        {"frame_index": np.array([0])}, {"frames_decoded": 1, "extraction_seconds": .5},
    ))
    monkeypatch.setattr(prep, "quality", lambda *_: pytest.fail("Qualidade calculada para pessoa de teste"))
    prep.prepare_one(tmp_path, row, Path("ffprobe"), {"sha256": "example"})
    pose, receipt = prep.cache_paths(tmp_path, row)
    assert (tmp_path / prep.TEST) in pose.parents
    with np.load(pose, allow_pickle=False) as data:
        assert str(data["video_path"]) == row["path"]
    assert '"quality_status": "reservado"' in receipt.read_text(encoding="utf-8")


def test_review_excludes_test_and_prioritizes_front_view():
    row = {"subject_id": "subject_001", "exercise": "squat", "split": "train",
           "pose_fraction": .92, "median_visibility_12": .9, "full_body_fraction": .91}
    front = dict(row, path="front", view="front")
    side = dict(row, path="side", view="side", full_body_fraction=.4)
    reserved = dict(front, path="test", subject_id="subject_002", split="test")
    assert selection([side, reserved, front]) == [front]


def test_slots_move_from_mmfit_to_mendeley_and_pause_when_ram_is_low(tmp_path, monkeypatch):
    folder = tmp_path / prep.MM_OUTPUT / "landmarks"
    folder.mkdir(parents=True)
    monkeypatch.setattr(prep, "free_memory", lambda: 2 * 1024**3)
    assert prep.active_slots(tmp_path, 6) == 3
    (folder / "w13.npz").touch()
    assert prep.active_slots(tmp_path, 6) == 4
    monkeypatch.setattr(prep, "free_memory", lambda: 1024**3 - 1)
    assert prep.active_slots(tmp_path, 6) == 0
