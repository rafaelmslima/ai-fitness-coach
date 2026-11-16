"""Aquisição Etapa 4.1 com orçamento compartilhado e arquivos oficiais preservados."""

import argparse
import json
from pathlib import Path
import shutil
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from src.data.acquisition import BudgetHTTP, acquire_npy_member, digest, download_interval, save_json, utcnow, zip_catalog
from src.data.training_inventory import participant_mapping, proposed_split, select_sessions, session_inventory
from scripts.inspect_dataset import inspect_npy

ACQUISITION = ROOT / "data/raw/mmfit_acquisition/stage4_1"
COMMIT = "e4b6b7e1fff68e3d93130ed087d23593c9016c94"


def get_once(client, url, path, limit):
    if path.exists(): return path.read_bytes()
    data = client.small_get(url, limit)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream: stream.write(data)
    return data


def discover(client):
    space = shutil.disk_usage(ROOT)
    if space.free < 20_000_000_000: raise ValueError("Etapa exige pelo menos 20 GB livres antes de adquirir dados.")
    storage = ACQUISITION / "storage_reservation.json"
    if not storage.exists():
        save_json(storage, {"checked_at_utc": utcnow(), "free_bytes": space.free, "total_bytes": space.total,
                            "logical_reservation_bytes": 20_000_000_000,
                            "allocation": {"downloads_max": 10_000_000_000, "temporaries": 2_000_000_000,
                                           "processed_results": 3_000_000_000, "free_safety_floor": 5_000_000_000},
                            "note": "Logical reservation; free space rechecked before each data chunk; no huge placeholder file allocated."}, exclusive=True)
    official = ACQUISITION / "official"
    zenodo_path = official / "zenodo_7672767.json"
    zenodo = json.loads(get_once(client, "https://zenodo.org/api/records/7672767", zenodo_path, 2_000_000))
    notebook_path = official / "EDA.ipynb"
    notebook = json.loads(get_once(client, f"https://raw.githubusercontent.com/KDMStromback/mm-fit/{COMMIT}/EDA.ipynb", notebook_path, 2_000_000))
    for filename in ("utils/plotting.py", "utils/utils.py", "README.md", "LICENCE.txt"):
        get_once(client, f"https://raw.githubusercontent.com/KDMStromback/mm-fit/{COMMIT}/{filename}", official / filename, 100_000)
    mapping = participant_mapping(notebook)
    inventory = session_inventory(ROOT, zenodo, mapping)
    catalog_path = ACQUISITION / "remote_zip_catalog.json"
    if catalog_path.exists(): catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    else:
        catalog = zip_catalog(client, "https://s3.eu-west-2.amazonaws.com/vradu.uk/mm-fit.zip")
        save_json(catalog_path, catalog, exclusive=True)
    members = {e["name"]: e for e in catalog["entries"]}
    old = json.loads((ROOT / "data/raw/mmfit_acquisition/2026-11-14/acquisition_manifest.json").read_text(encoding="utf-8"))
    # CRC/tamanho contra o índice remoto atual; nenhuma regravação dos CSVs.
    for session in inventory:
        path = ROOT / session["labels_path"]
        entry = members[path.relative_to(ROOT / "data/raw").as_posix()]
        content = path.read_bytes()
        if len(content) != entry["size_bytes"] or f"{zlib.crc32(content)&0xffffffff:08x}" != entry["crc32"]:
            raise ValueError("CSV local diverge do snapshot ZIP atual; não misturar versões.")
        session["labels_sha256"] = digest(path)
    existing = next(s for s in inventory if s["session"] == "w16")
    video = ROOT / "data/raw/mm-fit/w16/w16_rgb.mp4"
    if video.stat().st_size != existing["video_size_bytes"] or digest(video, "md5") != existing["video_checksum"].removeprefix("md5:"):
        raise ValueError("w16 não pode ser excluído do orçamento sem validação do original.")
    plan_path = ACQUISITION / "download_plan.json"
    if plan_path.exists(): return json.loads(plan_path.read_text(encoding="utf-8"))
    # Reserva de 100 MB para sondagem NPY e 200 MB para respostas/retries iniciais.
    video_budget = min(9_600_000_000, client.state["limit_bytes"] - client.state["protocol_margin_bytes"] - client.state["charged_body_bytes"] - 300_000_000)
    selection = select_sessions(inventory, {"w16"}, video_budget)
    selected = [s for s in inventory if s["session"] in {"w16", *selection["selected_sessions"]}]
    plan = {"schema_version": 1, "created_at_utc": utcnow(), "zenodo_record_id": 7672767, "zenodo_metadata_sha256": digest(zenodo_path),
            "zenodo_version": zenodo["metadata"].get("version"), "zenodo_license": zenodo["metadata"].get("license"),
            "official_notebook_commit": COMMIT, "official_notebook_sha256": digest(notebook_path),
            "participant_mapping": mapping, "inventory": inventory, "selection": selection, "proposed_split": proposed_split(selected),
            "existing_video": {"path": video.relative_to(ROOT).as_posix(), "size_bytes": video.stat().st_size, "sha256": digest(video), "md5_verified": True},
            "all_csvs_current_zip_crc_verified": True, "network_budget_limit_bytes": client.state["limit_bytes"],
            "no_pending_segment_may_enter_approved_training_data": True}
    save_json(plan_path, plan, exclusive=True)
    print(json.dumps({"selection": selection, "split": plan["proposed_split"]}, indent=2), flush=True)
    return plan


def probe_npy(client):
    report_path = ACQUISITION / "npy_compatibility.json"
    if report_path.exists(): return json.loads(report_path.read_text(encoding="utf-8"))
    catalog = json.loads((ACQUISITION / "remote_zip_catalog.json").read_text(encoding="utf-8"))
    receipts = []
    for mode in ("2d", "3d"):
        name = f"mm-fit/w16/w16_pose_{mode}.npy"
        r = acquire_npy_member(client, ROOT, catalog, name, f"data/raw/mmfit_acquisition/stage4_1/compressed/w16_pose_{mode}.deflate")
        r["inspection"] = inspect_npy(ROOT / r["path"])
        receipts.append(r)
    report = {"created_at_utc": utcnow(), "files": receipts, "compatible_with_current_mediapipe_features": False,
              "reason": "Official NPY pose layout/joint set is not the 33 MediaPipe landmarks with visibility/presence. No equivalence or conversion validated. Keep representations separate.",
              "decision": "Use official MP4 and the existing MediaPipe pipeline after temporal review; NPY only as inspected evidence, not training input.",
              "license_scope": "NPY comes from original S3 ZIP; specific data terms remain unconfirmed. MIT code license and Zenodo video CC BY 4.0 not automatically extended to NPY."}
    save_json(report_path, report, exclusive=True)
    print(json.dumps({"NPY": [{"path":r["path"],"shape":r["inspection"]["shape"]} for r in receipts], "compatible": False}, indent=2), flush=True)
    return report


def download_videos(client, plan):
    inventory = {s["session"]: s for s in plan["inventory"]}
    def one(sid):
        session = inventory[sid]
        receipt_path = ACQUISITION / f"{sid}_video_receipt.json"
        if receipt_path.exists():
            old = json.loads(receipt_path.read_text(encoding="utf-8"))
            path = ROOT / old["path"]
            if path.stat().st_size != old["size_bytes"] or digest(path) != old["sha256"]:
                raise ValueError("Arquivo já adquirido diverge de seu recibo.")
            print(f"{sid}: reusing verified original", flush=True)
            return old
        head = client.head(session["video_url"])
        if int(head["Content-Length"]) != session["video_size_bytes"]: raise ValueError("Tamanho remoto diverge do Zenodo.")
        receipt = download_interval(client, ROOT, session["video_url"], f"data/raw/mm-fit/{sid}/{sid}_rgb.mp4",
                                    object_size=session["video_size_bytes"], etag=head.get("ETag"),
                                    expected_md5=session["video_checksum"].removeprefix("md5:"))
        receipt.update(session=sid, participant_id=session["participant_id"], official_checksum=session["video_checksum"],
                       zenodo_record=7672767, license=plan["zenodo_license"], head_headers=head)
        save_json(receipt_path, receipt, exclusive=True)
        print(f'{sid}: VERIFIED MD5; SHA256 {receipt["sha256"]}', flush=True)
        return receipt
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(one, sid): sid for sid in plan["selection"]["selected_sessions"]}
        for future in as_completed(futures): future.result()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("discover", "probe", "download", "all", "status"))
    args = parser.parse_args(argv)
    if args.command == "status":
        state = json.loads((ACQUISITION / "budget.json").read_text(encoding="utf-8"))
        print(json.dumps({k: v for k, v in state.items() if k != "requests"}, indent=2))
        return
    client = BudgetHTTP(ACQUISITION)
    plan = discover(client)
    if args.command in ("probe", "all"): probe_npy(client)
    if args.command in ("download", "all"): download_videos(client, plan)
    print(json.dumps({"observed_body_bytes":client.state["observed_body_bytes"],"charged_body_bytes":client.state["charged_body_bytes"],"protocol_margin_bytes":client.state["protocol_margin_bytes"]}), flush=True)


if __name__ == "__main__": main()
