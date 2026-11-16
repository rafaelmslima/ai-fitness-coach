"""Recria apenas prévias de revisão em WebM, preservando MP4s e comprovantes."""

import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.acquisition import digest, save_json, utcnow
from src.reporting.review_media import render_review_index, transcode_preview


def repair(root=ROOT):
    root = Path(root)
    output = root / "data/processed/training_preparation/stage4_1"
    destination = output / "browser_previews_v1"
    index = output / "review_index.html"
    backup = output / "review_index_v1_mp4v.html"
    if destination.exists() or backup.exists():
        raise FileExistsError("Conversão já iniciada/executada; preservar os materiais existentes.")
    inventory_path = output / "consolidated_inventory.json"
    inventory_hash = digest(inventory_path)
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    states = copy.deepcopy(inventory["review_preparations"])
    old_html = index.read_bytes()
    destination.mkdir()
    receipts = []
    for state in states:
        for clip in state.get("priority_clips", []):
            source = root / clip["path"]
            source_hash = digest(source)
            if source_hash != clip["sha256"] or clip["status"] != "pending_human":
                raise ValueError("Clipe não corresponde ao comprovante pendente original.")
            target = destination / f"{clip['segment_id']}.webm"
            poster = target.with_suffix(".jpg")
            metadata = transcode_preview(source, target, poster)
            if metadata["frames_decoded"] != clip["frames_decoded"] or digest(source) != source_hash:
                raise ValueError("Frames divergentes ou clipe original alterado.")
            receipts.append({"segment_id": clip["segment_id"], "frames": clip["frames"],
                             "source_path": clip["path"], "source_sha256": source_hash,
                             "path": target.relative_to(root).as_posix(), "sha256": digest(target),
                             "poster_path": poster.relative_to(root).as_posix(), "poster_sha256": digest(poster),
                             **metadata, "status": "pending_human", "repetitions": None})
            clip["path"] = target.relative_to(root).as_posix()
            clip["poster_path"] = poster.relative_to(root).as_posix()
            print(f"WebM verified: {clip['segment_id']} ({metadata['frames_decoded']} frames)", flush=True)
    new_html = render_review_index(states, root, output)
    if digest(inventory_path) != inventory_hash or index.read_bytes() != old_html:
        raise ValueError("Inventário/HTML alterado durante a conversão; não substituir.")
    with backup.open("xb") as stream:
        stream.write(old_html)
    staged = output / "review_index.browser.checkpoint"
    staged.write_text(new_html, encoding="utf-8")
    staged.replace(index)
    report = {"created_at_utc": utcnow(), "reason": "MP4 MPEG-4 Part 2 (FMP4/mp4v) previews lack browser compatibility",
              "format": "WebM/VP8", "original_index_backup": backup.relative_to(root).as_posix(),
              "index_path": index.relative_to(root).as_posix(), "index_sha256": digest(index),
              "source_inventory_sha256": inventory_hash, "clips": receipts,
              "original_clips_preserved": True, "original_inventory_preserved": True,
              "new_download_bytes": 0, "new_human_approvals": 0,
              "verification": "All preview frames decoded with OpenCV; browser UI unavailable in this session."}
    save_json(destination / "conversion_manifest.json", report, exclusive=True)
    return report


if __name__ == "__main__":
    report = repair()
    print(f"Updated review_index.html; {len(report['clips'])} WebM clips, no downloads.")
