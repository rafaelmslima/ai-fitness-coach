"""Etapa 4.3.1: aquisição cumulativa autorizada e candidatos pendentes, sem ML."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import json
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.acquisition import BudgetHTTP, digest, save_json, utcnow
from src.data.targeted_expansion import carry_forward_budget, select_new_people, split_alternatives
from src.data.training_inventory import participant_mapping, session_inventory
from src.data.parallel_acquisition import download_parallel

OLD = Path("data/raw/mmfit_acquisition/stage4_1")
ACQ = Path("data/raw/mmfit_acquisition/stage4_3_1")
OUT = Path("data/processed/dataset_expansion/stage4_3_1/v1")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class ExpansionHTTP(BudgetHTTP):
    def __init__(self, root, carry):
        self.root = Path(root)
        self.old_ledger_path = self.root / OLD / "budget.json"
        self.old_ledger_sha256 = carry["previous_budget_sha256"]
        super().__init__(self.root / ACQ, limit=carry["new_ledger_limit_bytes"], margin=carry["single_global_margin_bytes"])

    def reserve(self, *args, **kwargs):
        if digest(self.old_ledger_path) != self.old_ledger_sha256:
            raise ValueError("Contador anterior mudou; interromper antes de iniciar outro GET.")
        return super().reserve(*args, **kwargs)


def initialize(root):
    folder = root / ACQ
    baseline_path = folder / "budget_carry_forward.json"
    if baseline_path.exists():
        carry = read_json(baseline_path)
        if digest(root / OLD / "budget.json") != carry["previous_budget_sha256"]:
            raise ValueError("Histórico de transferência mudou; não retomar.")
        return carry
    free = shutil.disk_usage(root).free
    if free < 14_000_000_000:
        raise ValueError("Necessários 14 GB livres para admissão desta ampliação.")
    previous_path = root / OLD / "budget.json"
    previous = read_json(previous_path)
    carry = {**carry_forward_budget(previous), "created_at_utc": utcnow(),
             "previous_budget_path": previous_path.relative_to(root).as_posix(), "previous_budget_sha256": digest(previous_path),
             "baseline_scope": "The prior 10 GB expansion ledger. w16 and 21 CSVs were already verified before that expansion. Later pose/review stages recorded zero downloads.",
             "old_error_and_reservation_history": previous["errors"]}
    folder.mkdir(exist_ok=False)
    save_json(baseline_path, carry, exclusive=True)
    save_json(folder / "storage_reservation.json", {"checked_at_utc": utcnow(), "free_bytes": free,
        "logical_reservation_bytes": 14_000_000_000,
        "allocation": {"additional_downloads_and_metadata_ceiling": 6_200_000_000,
                       "temporary_and_resume_space": 1_800_000_000, "future_landmarks_features_and_reports": 2_000_000_000,
                       "free_safety_floor": 4_000_000_000},
        "note": "Logical reservation, no large placeholder file. Partial MP4 renamed after checksum; no second full copy. Free disk checked before each chunk."}, exclusive=True)
    return carry


def discover(root, client, carry):
    path = root / ACQ / "download_plan.json"
    if path.exists():
        return read_json(path)
    old_plan = read_json(root / OLD / "download_plan.json")
    old_inventory = {s["session"]: s for s in old_plan["inventory"]}
    historical = {p.relative_to(root).as_posix(): digest(p) for top in (root / "docs/manifests", root / "docs/reports", root / "data/processed", root / OLD)
                  for p in top.rglob("*") if p.is_file() and not p.is_relative_to(root / OUT)}
    verified = []
    for sid in ("w05", "w11", "w14", "w16", "w17", "w18", "w19", "w20"):
        p = root / f"data/raw/mm-fit/{sid}/{sid}_rgb.mp4"
        info = old_inventory[sid]
        sha = old_plan["existing_video"]["sha256"] if sid == "w16" else read_json(root / OLD / f"{sid}_video_receipt.json")["sha256"]
        if p.stat().st_size != info["video_size_bytes"] or digest(p, "md5") != info["video_checksum"].removeprefix("md5:") or digest(p) != sha:
            raise ValueError(f"Vídeo anterior não pode ser excluído como verificado: {sid}")
        verified.append(sid)
        historical[p.relative_to(root).as_posix()] = sha
    fresh_path = root / ACQ / "zenodo_7672767.json"
    if fresh_path.exists():
        zenodo = read_json(fresh_path)
    else:
        data = client.small_get("https://zenodo.org/api/records/7672767", 2_000_000)
        with fresh_path.open("xb") as stream:
            stream.write(data)
        zenodo = json.loads(data)
    notebook_path = root / OLD / "official/EDA.ipynb"
    if digest(notebook_path) != old_plan["official_notebook_sha256"]:
        raise ValueError("Notebook oficial local divergente.")
    mapping = participant_mapping(read_json(notebook_path))
    inventory = session_inventory(root, zenodo, mapping)
    for session in inventory:
        labels = root / session["labels_path"]
        if digest(labels) != old_inventory[session["session"]]["labels_sha256"]:
            raise ValueError("CSV original foi alterado.")
        session["labels_sha256"] = digest(labels)
        historical[labels.relative_to(root).as_posix()] = digest(labels)
    # Reserva de 50 MB para sondagens e falhas; a margem global de 100 MB é única.
    available = client.state["limit_bytes"] - client.state["protocol_margin_bytes"] - client.state["charged_body_bytes"] - 50_000_000
    selection = select_new_people(inventory, set(verified), available)
    current = {int(p): group for p, group in read_json(root / "data/processed/supervised_preparation/stage4_3/v1/dataset_report.json")["participants"].items()}
    selected = [s for s in inventory if s["session"] in selection["selected_sessions"]]
    for session in selected:
        target = root / f"data/raw/mm-fit/{session['session']}/{session['video_name']}"
        if target.exists():
            raise ValueError("Arquivo apareceu fora do inventário; preservar e reconciliar antes de baixar.")
        headers = client.head(session["video_url"])
        if int(headers.get("Content-Length", -1)) != session["video_size_bytes"]:
            raise ValueError("Tamanho HTTP diverge do Zenodo.")
        session["head_headers"] = headers
    plan = {"schema_version": 1, "created_at_utc": utcnow(), "carry_forward": carry,
            "zenodo_record_id": 7672767, "zenodo_version": zenodo["metadata"].get("version"),
            "zenodo_license": zenodo["metadata"].get("license"), "zenodo_metadata_sha256": digest(fresh_path),
            "official_notebook_sha256": digest(notebook_path), "participant_mapping": mapping,
            "all_21_csv_inventory": inventory, "verified_existing_sessions": verified,
            "existing_participants": sorted({mapping[s] for s in verified}), "selection": selection,
            "selected": selected, "split_proposals": split_alternatives(current), "protected_previous_files": historical,
            "no_new_candidate_may_enter_approved_training_before_human_review": True,
            "no_framing_quality_assumed_from_labels_or_bytes": True}
    save_json(path, plan, exclusive=True)
    print("Selected sessions:", selection, flush=True)
    return plan


def acquire(root, client, plan):
    def one(session):
        sid = session["session"]
        receipt_path = root / ACQ / f"{sid}_video_receipt.json"
        if receipt_path.exists():
            receipt = read_json(receipt_path)
            p = root / receipt["path"]
            if p.stat().st_size != receipt["size_bytes"] or digest(p) != receipt["sha256"] or digest(p, "md5") != receipt["md5"]:
                raise ValueError("Vídeo já recebido diverge de seu recibo.")
            return
        receipt = download_parallel(client, root, session["video_url"], f"data/raw/mm-fit/{sid}/{session['video_name']}",
                                    object_size=session["video_size_bytes"], etag=session["head_headers"].get("ETag"),
                                    expected_md5=session["video_checksum"].removeprefix("md5:"), free_floor=8_000_000_000)
        save_json(receipt_path, {**receipt, "session": sid, "participant_id": session["participant_id"],
                                "license": plan["zenodo_license"], "record": 7672767,
                                "source_metadata_sha256": plan["zenodo_metadata_sha256"]}, exclusive=True)
        print(f"Verified publisher MD5 and local SHA-256: {sid}", flush=True)
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(one, s) for s in plan["selected"]]
        for future in as_completed(futures):
            future.result()


def cumulative_status(carry, ledger):
    observed = carry["previous_observed_bytes"] + ledger["observed_body_bytes"]
    charged = carry["previous_charged_bytes"] + ledger["charged_body_bytes"]
    within = charged + carry["single_global_margin_bytes"] <= carry["cumulative_limit_bytes"]
    if not within:
        raise ValueError("Contador cumulativo excedeu o teto; nenhuma continuação permitida.")
    return {"new_stage_observed_bytes": ledger["observed_body_bytes"], "cumulative_observed_bytes": observed,
            "cumulative_charged_bytes": charged, "single_global_margin_bytes": carry["single_global_margin_bytes"],
            "cumulative_limit_bytes": carry["cumulative_limit_bytes"], "remaining_observed_bytes": carry["cumulative_limit_bytes"] - observed,
            "remaining_conservative_headroom_bytes": carry["cumulative_limit_bytes"] - charged - carry["single_global_margin_bytes"],
            "within_cumulative_limit": within, "new_stage_errors": ledger["errors"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("plan", "acquire", "prepare", "all", "status", "validate-review", "finalize"))
    parser.add_argument("--response", type=Path)
    args = parser.parse_args()
    if args.phase == "finalize":
        from src.data.expansion_report import finalize_expansion
        finalize_expansion(ROOT)
        return
    if args.phase == "validate-review":
        if args.response is None:
            parser.error("--response é obrigatório para validar uma revisão.")
        from src.data.expansion_review import validate_expansion_response
        print(json.dumps(validate_expansion_response(ROOT, read_json(args.response)), indent=2))
        return
    if args.phase == "status":
        carry = read_json(ROOT / ACQ / "budget_carry_forward.json")
        print(json.dumps(cumulative_status(carry, read_json(ROOT / ACQ / "budget.json")), indent=2))
        return
    if args.phase in ("plan", "acquire", "all"):
        carry = initialize(ROOT)
        client = ExpansionHTTP(ROOT, carry)
        try:
            plan = discover(ROOT, client, carry)
            if args.phase in ("acquire", "all"):
                acquire(ROOT, client, plan)
            save_json(ROOT / ACQ / "cumulative_status.json", cumulative_status(carry, client.state))
        finally:
            client.close()
    if args.phase in ("prepare", "all"):
        from src.data.expansion_review import prepare_expansion_review
        prepare_expansion_review(ROOT)


if __name__ == "__main__":
    main()
