"""Materiais locais da ampliação: sugestões e propostas, sem aprovar ou treinar."""

from collections import Counter
import csv
import json
from pathlib import Path

import cv2
import numpy as np

from scripts.inspect_video import open_video, read_frame
from scripts.prepare_review_round2 import extract_preview, render_page
from scripts.review_alignment import prepare, render_report, validate_sources
from src.data.acquisition import digest, save_json, utcnow
from src.data.review_queue import pending_review_items, validate_response_item
from src.data.selection import approved_segments, validate_manifest
from src.pose.extraction import temporal_sheet

ACQ = Path("data/raw/mmfit_acquisition/stage4_3_1")
OUT = Path("data/processed/dataset_expansion/stage4_3_1/v1")
MANIFESTS = Path("docs/manifests/stage4_3_1")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def session_materials(root, session, receipt, output):
    sid = session["session"]
    destination = output / sid
    state_path = output / f"{sid}_preparation.json"
    if state_path.exists():
        state = read_json(state_path)
        if digest(root / state["manifest_path"]) != state["manifest_sha256"]:
            raise ValueError("Manifesto novo foi alterado depois da preparação.")
        validate_sources(read_json(root / state["manifest_path"]), root)
        for item in state["entries"]:
            if digest(root / item["preview"]["path"]) != item["preview"]["sha256"]:
                raise ValueError("Clipe já preparado diverge de seu recibo.")
        return state
    if destination.exists():
        raise ValueError("Material parcial existente deve ser preservado/investigado.")
    manifest_path = root / MANIFESTS / f"{sid}_selection_pending_v1.json"
    print(f"Preparing human review: {sid}", flush=True)
    manifest = prepare(root, Path(receipt["path"]), Path(session["labels_path"]), destination / "alignment",
                       manifest_path, session=sid, window_seconds=4, context_seconds=2, step_frames=30,
                       tile_width=224, expected_md5=receipt["md5"])
    if manifest["sources"]["video"]["sha256"] != receipt["sha256"]:
        raise ValueError("Vídeo adquirido diverge do manifesto de revisão.")
    validate_sources(manifest, root)
    if approved_segments(manifest):
        raise ValueError("Não pode haver aprovação nova nesta etapa.")
    report_path = destination / "alignment/review.html"
    render_report(manifest, root, report_path)
    html = report_path.read_text(encoding="utf-8").replace("revisão temporal w16</title>", f"revisão temporal {sid}</title>")
    report_path.write_text(html, encoding="utf-8")
    clips = destination / "clips"
    clips.mkdir()
    items = pending_review_items(manifest, participant_id=session["participant_id"],
                                 source_manifest=manifest_path.relative_to(root).as_posix(), source_sha256=digest(manifest_path))
    items.sort(key=lambda item: (item["exercise"] != "jumping_jacks", item["segment_id"]))
    for item in items:
        item["preview"] = extract_preview(root, item, clips)
        with open_video(root / item["preview"]["path"]) as capture:
            offsets = np.linspace(0, item["preview"]["frames_decoded"] - 1, 6, dtype=int)
            images = [read_frame(capture, int(i))[0] for i in offsets]
        indices = [item["display_video_frames"]["start"] + int(i) for i in offsets]
        timestamps = [item["preview"]["source_frame_timestamps"][i]["opencv_pos_msec"] for i in offsets]
        timestamps = [round(t) if t is not None else None for t in timestamps]  # Apenas legenda; PTS bruto permanece no recibo.
        path = clips / f"{item['segment_id']}_temporal.jpg"
        if not cv2.imwrite(str(path), temporal_sheet(images, indices, timestamps)):
            raise ValueError("Falha ao salvar amostras temporais.")
        item["temporal_sheet"] = path.relative_to(root).as_posix()
        item["temporal_sheet_sha256"] = digest(path)
        print(f"Preview verified, still pending: {item['segment_id']}", flush=True)
    state = {"session": sid, "participant_id": session["participant_id"], "manifest_path": manifest_path.relative_to(root).as_posix(),
             "manifest_sha256": digest(manifest_path), "report_path": report_path.relative_to(root).as_posix(),
             "summary": validate_manifest(manifest), "entries": items,
             "no_pose_or_feature_extraction": True, "status": "pending_human"}
    save_json(state_path, state, exclusive=True)
    return state


def prepare_expansion_review(root):
    root = Path(root).resolve()
    plan = read_json(root / ACQ / "download_plan.json")
    output = root / OUT
    output.mkdir(parents=True, exist_ok=True)
    if (output / "review_manifest.json").exists():
        return read_json(output / "review_manifest.json")
    states, awaiting, errors = [], [], []
    for session in sorted(plan["selected"], key=lambda s: -int(s["series_by_class"]["jumping_jacks"] > 0)):
        receipt_path = root / ACQ / f"{session['session']}_video_receipt.json"
        if not receipt_path.exists():
            awaiting.append(session["session"])
            continue
        try:
            states.append(session_materials(root, session, read_json(receipt_path), output))
        except (ValueError, OSError, KeyError, TypeError, cv2.error) as error:
            errors.append({"session": session["session"], "error": f"{type(error).__name__}: {error}"})
    if awaiting or errors:
        save_json(output / "preparation_progress.json", {"at_utc": utcnow(), "awaiting_download": awaiting, "errors": errors,
                                                       "sessions_prepared": [s["session"] for s in states]})
        print(f"Prepared available sessions; awaiting={awaiting}, errors={errors}", flush=True)
        return None
    entries = [item for state in states for item in state["entries"]]
    queue = {"schema_version": 1, "round_id": "mmfit-stage4_3_1-new-participants-v1", "created_at_utc": utcnow(),
             "page_title": "MM-Fit — ampliação direcionada", "heading": "Ampliação direcionada — novos participantes",
             "intro_text": "Priorize os três polichinelos de w13 (participante 4), apresentados primeiro. Atente para mãos/punhos na borda superior nas fases de braços elevados. w12 (participante 3) tem agachamentos e uma rosca anotados; não há clipes de polichinelo nessa sessão. Nenhum novo grupo de treino/validação/teste foi ativado.",
             "export_filename": "mmfit_expansion_4_3_1_decisions.json", "download_plan_sha256": digest(root / ACQ / "download_plan.json"),
             "entries": entries, "session_reports": {s["session"]: s["report_path"] for s in states},
             "counts": {"candidates": len(entries), "by_class": dict(Counter(e["exercise"] for e in entries)),
                        "by_participant": dict(Counter(e["participant_id"] for e in entries))},
             "human_review_status": "pending_human", "human_approved_new_segments": 0,
             "labels_original_preserved": True, "global_alignment_calibrated": False,
             "no_mediapipe_or_features_run": True, "no_classifier_trained": True}
    save_json(output / "review_manifest.json", queue, exclusive=True)
    queue["queue_manifest_sha256"] = digest(output / "review_manifest.json")
    with (output / "review.html").open("x", encoding="utf-8") as stream:
        stream.write(render_page(queue, root, output))
    files = []
    selected_sids = {s["session"] for s in plan["selected"]}
    for session in plan["all_21_csv_inventory"]:
        path = root / session["labels_path"]
        files.append({"path": path.relative_to(root).as_posix(), "size_bytes": path.stat().st_size,
                      "sha256": digest(path), "kind": "csv", "new_download": False})
    for session in plan["selected"]:
        receipt = read_json(root / ACQ / f"{session['session']}_video_receipt.json")
        files.append({**receipt, "kind": "mp4", "new_download": True})
    save_json(output / "file_inventory.json", files, exclusive=True)
    save_json(output / "split_proposals.json", plan["split_proposals"], exclusive=True)
    current = plan["split_proposals"]["current_unchanged"]
    recommended = plan["split_proposals"]["recommended_proposal_only"]
    inventory = []
    existing = set(plan["verified_existing_sessions"])
    for session in plan["all_21_csv_inventory"]:
        person = str(session["participant_id"])
        inventory.append({"session": session["session"], "participant_id": session["participant_id"],
                          "video_local": session["session"] in existing | selected_sids,
                          "new_video": session["session"] in selected_sids,
                          "current_split": current.get(person, "not_assigned"),
                          "recommended_split_proposal_only": recommended[person],
                          "squats_series": session["series_by_class"]["squats"],
                          "bicep_curls_series": session["series_by_class"]["bicep_curls"],
                          "jumping_jacks_series": session["series_by_class"]["jumping_jacks"]})
    save_json(output / "session_inventory.json", inventory, exclusive=True)
    with (output / "session_inventory.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=tuple(inventory[0]))
        writer.writeheader(); writer.writerows(inventory)
    print(f"Review ready: {output / 'review.html'} ({len(entries)} pending candidates)", flush=True)
    return queue


def validate_expansion_response(root, response):
    path = Path(root) / OUT / "review_manifest.json"
    queue = read_json(path)
    if response.get("round_id") != queue["round_id"] or response.get("queue_manifest_sha256") != digest(path):
        raise ValueError("Resposta não corresponde a esta versão da ampliação.")
    expected = {e["segment_id"]: e for e in queue["entries"]}
    rows = response.get("decisions", [])
    if len(rows) != len(expected) or {d["segment_id"] for d in rows} != set(expected):
        raise ValueError("IDs faltantes, duplicados ou não exibidos na fila.")
    for decision in rows:
        validate_response_item(expected[decision["segment_id"]], decision)
    return {"response_valid": True, "statuses": dict(Counter(d["status"] for d in rows)),
            "manifest_approvals_written": 0, "previous_manifests_changed": False}
