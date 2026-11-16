"""A segunda fila não pode aprovar, repetir aprovados ou inventar recortes humanos."""

from copy import deepcopy
import json

import cv2
import numpy as np
import pytest

from scripts.prepare_review_round2 import BASE, extract_preview, render_page, validate_response
from src.data.acquisition import digest
from src.data.review_queue import pending_review_items, validate_response_item
from src.data.selection import build_manifest


@pytest.fixture
def manifest():
    rows = [{"csv_record": i, "start_frame": start, "end_frame": end, "repetitions": 10, "activity": activity}
            for i, (start, end, activity) in enumerate([
                (100, 699, "squats"), (700, 1299, "bicep_curls"),
                (1300, 1500, "jumping_jacks"), (1600, 1639, "jumping_jacks"),
                (1700, 2023, "jumping_jacks")], 1)]
    video = {"path": "data/raw/x.mp4", "sha256": "a" * 64, "md5": "b" * 32,
             "fps": 30, "frame_count": 2300}
    labels = {"path": "data/raw/x.csv", "sha256": "c" * 64}
    m = build_manifest("x", video, labels, rows, window_frames=120, context_frames=60, step_frames=30)
    e = m["entries"][0]
    e.update(status="approved_human", usable_for_pose=True, assessment="reliable_interior")
    e["human_review"] = {"reviewer": "Synthetic reviewer", "reviewed_at": "2026-11-16T10:00:00Z", "reason": "Synthetic test only"}
    m["entries"][-1]["human_review"]["outcome"] = "requires_reselection"
    return m


def queue(manifest):
    return pending_review_items(manifest, participant_id=2, source_manifest="docs/source.json", source_sha256="d" * 64)


def test_queue_skips_approved_and_does_not_mutate_sources(manifest):
    before = deepcopy(manifest)
    rows = queue(manifest)
    assert len(rows) == 4 and "x-row001" not in {e["segment_id"] for e in rows}
    assert manifest == before
    assert all(e["status"] == "pending_human" and not e["usable_for_pose"]
               and e["selection_repetitions"] is None for e in rows)
    assert rows[0]["proposed_video_frames"] == manifest["entries"][1]["candidate_video_frames"]


def test_shorter_candidates_and_context_are_distinct(manifest):
    rows = queue(manifest)
    assert rows[1]["mode"] == "shorter_candidate"
    assert rows[1]["proposed_video_frames"] == {"start": 1355, "end": 1444}
    assert rows[2]["mode"] == "context_short_annotation"
    assert rows[2]["proposed_video_frames"] is None
    assert rows[2]["display_video_frames"] == {"start": 1540, "end": 1699}
    assert rows[3]["mode"] == "context_reselection"
    assert rows[3]["proposed_video_frames"] is None
    assert rows[3]["display_video_frames"] == {"start": 1640, "end": 2083}


def test_approval_uses_only_displayed_partial_interval(manifest):
    row = queue(manifest)[0]
    assert validate_response_item(row, {"segment_id": row["segment_id"], "status": "aprovado"}) == row["proposed_video_frames"]
    context = queue(manifest)[-1]
    decision = {"segment_id": context["segment_id"], "status": "aprovado"}
    with pytest.raises(ValueError, match="explícita"):
        validate_response_item(context, decision)
    decision["selected_video_frames"] = {"start": 1710, "end": 1829}
    assert validate_response_item(context, decision) == {"start": 1710, "end": 1829}


@pytest.mark.parametrize("selected", [{"start": 0, "end": 10}, {"start": 1640, "end": 2083},
                                      {"start": True, "end": 1720}, {"start": 1800, "end": 1700}])
def test_response_rejects_unseen_full_or_invalid_frames(manifest, selected):
    row = queue(manifest)[-1]
    with pytest.raises(ValueError):
        validate_response_item(row, {"segment_id": row["segment_id"], "status": "aprovado",
                                     "selected_video_frames": selected})


def test_pending_remains_unselected_and_caveats_require_notes(manifest):
    row = queue(manifest)[0]
    assert validate_response_item(row, {"segment_id": row["segment_id"], "status": "pendente"}) is None
    with pytest.raises(ValueError, match="observação"):
        validate_response_item(row, {"segment_id": row["segment_id"], "status": "aprovado_com_ressalvas"})


def test_preview_preserves_absolute_frames_and_source_bytes(tmp_path):
    source = tmp_path / "tiny.avi"
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 36))
    assert writer.isOpened()
    for i in range(10):
        writer.write(np.full((36, 64, 3), 15 * i, dtype=np.uint8))
    writer.release()
    before = source.read_bytes()
    folder = tmp_path / "clips"
    folder.mkdir()
    item = {"segment_id": "synthetic-row001", "video_path": "tiny.avi", "fps": 10,
            "display_video_frames": {"start": 2, "end": 6}, "exercise": "squats",
            "requires_manual_frame_selection": False}
    result = extract_preview(tmp_path, item, folder)
    assert result["frames_decoded"] == 5 and result["codec"] == "VP80"
    assert result["fps"] == pytest.approx(10)
    assert [e["video_frame"] for e in result["source_frame_timestamps"]] == [2, 3, 4, 5, 6]
    assert source.read_bytes() == before and (tmp_path / result["poster_path"]).is_file()


def test_page_has_pending_forms_and_context_requires_explicit_selection(manifest, tmp_path):
    entries = queue(manifest)
    for item in entries:
        item["preview"] = {"path": "clips/new clip.webm", "poster_path": "clips/first.jpg"}
    html = render_page({"entries": entries, "round_id": "synthetic", "queue_manifest_sha256": "f" * 64}, tmp_path, tmp_path)
    assert "4 registros pendentes" in html and "new%20clip.webm" in html
    assert html.count("<video ") == 4 and html.count("<option value='pendente'>") == 4
    assert html.count("class='start'") == 2 and "Baixar revisão (JSON)" in html
    assert "Nenhum clique nesta página altera os manifestos" in html


def test_export_validation_does_not_modify_queue_or_approve(manifest, tmp_path):
    folder = tmp_path / BASE / "review_round2_v1"
    folder.mkdir(parents=True)
    path = folder / "queue_manifest.json"
    entries = queue(manifest)
    path.write_text(json.dumps({"round_id": "synthetic", "entries": entries}), encoding="utf-8")
    before = path.read_bytes()
    response = {"round_id": "synthetic", "queue_manifest_sha256": digest(path),
                "decisions": [{"segment_id": e["segment_id"], "status": "pendente", "notes": ""} for e in entries]}
    result = validate_response(tmp_path, response)
    assert result["statuses"] == {"pendente": 4} and result["human_approvals_written"] == 0
    assert path.read_bytes() == before
    response["queue_manifest_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="versão"):
        validate_response(tmp_path, response)
