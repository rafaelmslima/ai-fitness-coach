"""Inventário, materiais pendentes e subconjunto aprovado; nunca treina/aprova novos trechos."""

import argparse
import csv
import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from src.data.acquisition import digest, save_json, utcnow
from src.data.training_inventory import CLASSES
from src.data.selection import approved_segments, validate_manifest
from scripts.inspect_video import inspect_video, open_video
from src.pose.extraction import segment_frames
from scripts.review_alignment import prepare, render_report, validate_sources
from src.reporting.review_media import browser_writer, render_review_index

ACQ = ROOT / "data/raw/mmfit_acquisition/stage4_1"
OUT = ROOT / "data/processed/training_preparation/stage4_1"
MANIFESTS = ROOT / "docs/manifests/stage4_1"


def protect_history():
    path = OUT / "history_before.json"
    if path.exists(): return
    protected = set()
    for folder in (ROOT / "docs", ROOT / "models", ROOT / "data/processed"):
        protected.update(p for p in folder.rglob("*") if p.is_file() and not p.is_relative_to(OUT) and not p.is_relative_to(MANIFESTS))
    protected.update((ROOT / "data/raw/mm-fit").glob("*/*_labels.csv"))
    protected.add(ROOT / "data/raw/mm-fit/w16/w16_rgb.mp4")
    for folder in (ROOT / "data/raw/mmfit_acquisition/2026-11-14", ROOT / "data/raw/mmfit_acquisition/2026-11-15"):
        protected.update(p for p in folder.rglob("*") if p.is_file())
    snapshots = {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(protected)}
    OUT.mkdir(parents=True, exist_ok=True)
    save_json(path, snapshots, exclusive=True)


def npy_analysis():
    target = OUT / "npy_observed_analysis.json"
    if target.exists(): return
    data = []
    for mode in ("2d", "3d"):
        path = ROOT / f"data/raw/mm-fit/w16/w16_pose_{mode}.npy"
        array = np.load(path, mmap_mode="r", allow_pickle=False)
        frames = array[0, :, 0]
        data.append({"path": path.relative_to(ROOT).as_posix(), "shape": list(array.shape), "dtype": str(array.dtype),
                     "joint_coordinate_columns": array.shape[2] - 1, "reference_frame_first": float(frames[0]),
                     "reference_frame_last": float(frames[-1]), "reference_frame_integer": bool((frames == np.floor(frames)).all()),
                     "reference_frame_strictly_consecutive": bool((np.diff(frames) == 1).all()),
                     "reference_frame_repeated_across_coordinate_axes": bool(all(np.array_equal(frames, array[i, :, 0]) for i in range(array.shape[0]))),
                     "sha256": digest(path), "finite_values": int(np.isfinite(array).sum()), "total_values": int(array.size)})
        del array
    save_json(target, {"files": data, "official_description": {"pose_2d": "18 joints, described as COCO in EDA", "pose_3d": "17 joints, Human3.6M in EDA"},
                       "not_equivalent_to_mediapipe": True,
                       "no_offset_inferred": True, "reason": "Frame reference is a column, not NPY row index. Joint sets and scores differ. No pose representation conversion or global temporal correction performed."}, exclusive=True)


def priority_clips(manifest, video_path, output):
    destination = output / "priority_clips"
    destination.mkdir(exist_ok=False)
    selected = []
    for exercise in CLASSES:
        entry = next((e for e in manifest["entries"] if e["exercise"] == exercise and e["candidate_video_frames"] is not None), None)
        if entry is None: continue
        start, end = entry["candidate_video_frames"]["start"], entry["candidate_video_frames"]["end"]
        path = destination / f'{entry["id"]}.webm'
        fps = manifest["sources"]["video"]["fps"]
        writer = browser_writer(path, fps, (640, 408))
        count = 0
        try:
            with open_video(video_path) as capture:
                for index, frame, pts in segment_frames(capture, start, end):
                    image = np.zeros((408, 640, 3), dtype=np.uint8)
                    image[48:] = cv2.resize(frame, (640, 360))
                    cv2.putText(image, f'PENDING HUMAN {entry["id"]} | CSV hypothesis: {exercise}', (6, 18), cv2.FONT_HERSHEY_SIMPLEX, .43, (255,255,255), 1)
                    cv2.putText(image, f'video frame {index} | PTS {pts:.3f}ms | partial clip, no repetition target', (6, 36), cv2.FONT_HERSHEY_SIMPLEX, .4, (255,255,255), 1)
                    writer.write(image)
                    count += 1
        finally:
            writer.release()
        if count != end - start + 1: raise ValueError("Contagem da prévia divergente.")
        decoded = 0
        with open_video(path) as capture:
            while capture.read()[0]: decoded += 1
        if decoded != count: raise ValueError("Prévia não decodificou todos os frames.")
        selected.append({"segment_id": entry["id"], "exercise_hypothesis_from_csv": exercise, "frames": {"start": start, "end": end},
                         "path": path.relative_to(ROOT).as_posix(), "frames_decoded": decoded, "sha256": digest(path),
                         "status": "pending_human", "selection_is_complete_series": False, "selection_repetitions": None})
    save_json(destination / "clips_manifest.json", {"session": manifest["session"], "status": "pending_human", "clips": selected,
                                                   "no_alignment_correction": True, "mediapipe_extraction_performed": False}, exclusive=True)
    return selected


def prepare_session(session, receipt):
    sid = session["session"]
    state_path = OUT / f"{sid}_preparation.json"
    if state_path.exists(): return json.loads(state_path.read_text(encoding="utf-8"))
    video_path = ROOT / receipt["path"]
    if digest(video_path) != receipt["sha256"] or digest(video_path, "md5") != receipt["official_checksum"].removeprefix("md5:"):
        raise ValueError("Vídeo adquirido falhou na revalidação antes da revisão.")
    metadata = inspect_video(video_path)
    target_rows = [r for r in session["annotations"] if r["activity"] in CLASSES]
    beyond = [r["csv_record"] for r in target_rows if r["end_frame"] >= metadata["frame_count_reported"]]
    if beyond:
        result = {"session": sid, "status": "pending_alignment_investigation", "metadata": metadata,
                  "rows_beyond_video": beyond, "pending_records": len(target_rows), "approved_records": 0,
                  "note": "No clamping/offset applied; annotations preserved."}
        save_json(state_path, result, exclusive=True)
        return result
    output = OUT / "review" / sid
    manifest_path = MANIFESTS / f"{sid}_selection_pending_v1.json"
    if output.exists() or manifest_path.exists():
        raise ValueError("Material parcial já existe sem recibo final; preservar e investigar.")
    print(f"Preparing temporal review {sid}", flush=True)
    manifest = prepare(ROOT, video_path, ROOT / session["labels_path"], output, manifest_path,
                       session=sid, window_seconds=4, context_seconds=2, step_frames=30, tile_width=224,
                       expected_md5=receipt["official_checksum"].removeprefix("md5:"))
    render_report(manifest, ROOT, output / "review.html")
    clips = priority_clips(manifest, video_path, output)
    summary = validate_manifest(manifest)
    if approved_segments(manifest): raise ValueError("Nenhum trecho novo pode ser humanamente aprovado nesta etapa.")
    result = {"session": sid, "participant_id": session["participant_id"], "status": "pending_human",
              "manifest_path": manifest_path.relative_to(ROOT).as_posix(), "manifest_sha256": digest(manifest_path),
              "report_path": (output / "review.html").relative_to(ROOT).as_posix(), "metadata": metadata,
              "summary": summary, "pending_records": len(target_rows), "approved_records": 0,
              "candidate_segments": sum(e["candidate_video_frames"] is not None for e in manifest["entries"]), "priority_clips": clips,
              "alignment_status": "unresolved; identity only used for inspection neighborhoods", "pose_features_generated": False}
    save_json(state_path, result, exclusive=True)
    return result


def approved_dataset(split):
    destination = OUT / "approved"
    if destination.exists(): return json.loads((destination / "provenance.json").read_text(encoding="utf-8"))
    manifest_path = ROOT / "docs/manifests/w16_selection_v2.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    validate_sources(manifest, ROOT)
    approved = {s["id"]: s for s in approved_segments(manifest)}
    human = json.loads((ROOT / "docs/reports/w16_features_human_review_v1.json").read_text(encoding="utf-8"))
    source = ROOT / "data/processed/features/w16/v2/window_features.npz"
    if digest(source) != human["source"]["window_features_npz_sha256"] or not human["scope"]["exploratory_classification_experiments_authorized"]:
        raise ValueError("Atributos aprovados não correspondem à revisão explícita.")
    with np.load(source, allow_pickle=False) as z: data = dict(z)
    if set(data["segment_id"]) != set(approved) or not np.all(data["participant_id"] == 5):
        raise ValueError("Dataset aprovado contém segmento/participante não autorizado.")
    for i, sid in enumerate(data["segment_id"]):
        s = approved[str(sid)]
        if not s["video_frames"]["start"] <= data["frame_start"][i] <= data["frame_end"][i] <= s["video_frames"]["end"]:
            raise ValueError("Janela fora da seleção humana.")
        if data["exercise"][i] != s["exercise"]: raise ValueError("Classe difere do manifesto aprovado.")
    complete = data["valid"].all(axis=1) & np.isfinite(data["values"]).all(axis=1)
    destination.mkdir(parents=True, exist_ok=False)
    def save_subset(filename, rows):
        table = {k: (v.copy() if k == "feature_names" else v[rows].copy()) for k, v in data.items()}
        table["split"] = np.asarray([split["session_split"][str(s)] for s in table["session"]])
        with (destination / filename).open("xb") as stream: np.savez_compressed(stream, **table)
        return {"rows": len(table["values"]), "class_counts": {c: int((table["exercise"] == c).sum()) for c in CLASSES},
                "sha256": digest(destination / filename), "path": (destination / filename).relative_to(ROOT).as_posix()}
    all_rows = save_subset("approved_windows_with_missing.npz", np.ones(len(complete), dtype=bool))
    complete_rows = save_subset("approved_complete_windows.npz", complete)
    report = {"approved_segments": len(approved), "approved_frames": 360, "participant_ids": [5], "session_ids": ["w16"],
              "all_approved_windows": all_rows, "complete_case_subset": complete_rows,
              "pending_segments_included": 0, "raw_values_imputed": False, "training_performed": False,
              "validation_and_test_have_no_approved_windows_yet": True,
              "source_window_features_sha256": digest(source), "source_manifest_sha256": digest(manifest_path),
              "note": "Reuses previously generated MediaPipe/XY features; no redundant inference. Complete-case subset is explicitly derived, not an overwrite or imputation."}
    save_json(destination / "provenance.json", report, exclusive=True)
    return report


def consolidate(plan, states):
    if (OUT / "consolidated_inventory.json").exists(): return
    inventory = plan["inventory"]
    selected = set(plan["selection"]["selected_sessions"]) | {"w16"}
    people_split = plan["proposed_split"]["participants"]
    for s in inventory:
        s["selected_video"] = s["session"] in selected
        s["proposed_split"] = next((key for key, people in people_split.items() if s["participant_id"] in people), "not_selected")
    files = []
    for path in sorted((ROOT / "data/raw/mm-fit").glob("*/*")):
        if path.suffix not in (".csv", ".mp4", ".npy"): continue
        files.append({"path": path.relative_to(ROOT).as_posix(), "size_bytes": path.stat().st_size, "sha256": digest(path),
                      "session": path.parent.name, "kind": path.suffix.removeprefix(".")})
    approved = approved_dataset(plan["proposed_split"])
    old_manifest = json.loads((ROOT / "docs/manifests/w16_selection_v2.json").read_text(encoding="utf-8"))
    pending_old = [e for e in old_manifest["entries"] if e["status"] == "pending_human"]
    new_pending = sum(s["pending_records"] for s in states)
    candidate_new = sum(s.get("candidate_segments", 0) for s in states)
    body_budget = json.loads((ACQ / "budget.json").read_text(encoding="utf-8"))
    existing_hashes = json.loads((OUT / "history_before.json").read_text(encoding="utf-8"))
    changed = [name for name, sha in existing_hashes.items() if digest(ROOT / name) != sha]
    if changed: raise ValueError(f"Arquivo histórico alterado: {changed}")
    totals = {c: sum(s["series_by_class"][c] for s in inventory if s["session"] in selected) for c in CLASSES}
    report = {"schema_version": 1, "created_at_utc": utcnow(), "all_sessions": inventory, "files": files,
              "selected_sessions": sorted(selected), "selected_participants": sorted({s["participant_id"] for s in inventory if s["session"] in selected}),
              "all_csv_sessions": len(inventory), "all_csv_series": sum(s["series_count"] for s in inventory),
              "selected_mvp_series_by_class": totals, "selected_mvp_series": sum(totals.values()),
              "proposed_split": plan["proposed_split"], "review_preparations": states, "approved_dataset": approved,
              "new_pending_records": new_pending, "existing_w16_pending_records": len(pending_old), "pending_records_total": new_pending + len(pending_old),
              "new_pending_candidate_segments": candidate_new,
              "existing_w16_pending_candidates": sum((e["candidate_video_frames"] is not None) for e in pending_old),
              "priority_review_clips": sum(len(s.get("priority_clips", [])) for s in states),
              "network": {k: body_budget[k] for k in ("limit_bytes", "protocol_margin_bytes", "observed_body_bytes", "charged_body_bytes", "errors")},
              "history_files_unchanged": len(existing_hashes), "no_new_human_approvals": True,
              "no_new_pending_pose_extraction": True, "mediapipe_processing_policy": "Reuse verified w16; new sessions withheld until explicit temporal/visual review; existing approved manifests unchanged."}
    save_json(OUT / "consolidated_inventory.json", report, exclusive=True)
    with (OUT / "sessions.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["session", "participant_id", "selected_video", "proposed_split", "video_bytes", "squats_series", "bicep_curls_series", "jumping_jacks_series"])
        writer.writerows([s["session"], s["participant_id"], s["selected_video"], s["proposed_split"], s["video_size_bytes"], *[s["series_by_class"][c] for c in CLASSES]] for s in inventory)
    with (OUT / "files.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["path", "size_bytes", "sha256", "session", "kind"])
        writer.writeheader(); writer.writerows(files)
    with (OUT / "review_index.html").open("x", encoding="utf-8") as stream:
        stream.write(render_review_index(states, ROOT, OUT))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Aguardar recibos dos downloads em andamento.")
    args = parser.parse_args(argv)
    plan = json.loads((ACQ / "download_plan.json").read_text(encoding="utf-8"))
    protect_history(); npy_analysis()
    inventory = {s["session"]: s for s in plan["inventory"]}
    remaining = list(plan["selection"]["selected_sessions"])
    states = []
    while remaining:
        progress = False
        for sid in list(remaining):
            receipt_path = ACQ / f"{sid}_video_receipt.json"
            if not receipt_path.exists(): continue
            try:
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                state = prepare_session(inventory[sid], receipt)
                states.append(state); remaining.remove(sid); progress = True
                print(f'{sid}: review prepared, {state["pending_records"]} records pending', flush=True)
            except Exception as error:
                save_json(OUT / f"{sid}_preparation_error.json", {"at_utc": utcnow(), "error": f"{type(error).__name__}: {error}"})
                raise
        if remaining:
            if not args.watch:
                print(f"Downloads not complete: {remaining}", flush=True)
                return
            time.sleep(5)
    consolidate(plan, sorted(states, key=lambda s: s["session"]))
    print("Consolidation completed; no training performed.", flush=True)


if __name__ == "__main__": main()
