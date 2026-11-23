"""Etapa 4.3.2: somente w12/w13; reúso imutável e divisão proposta explícita."""

from collections import Counter
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
import platform
import shutil

import numpy as np

from scripts.review_alignment import project_path, validate_sources
from src.data.acquisition import digest, save_json, utcnow
from src.data.processing_run import (check_model, process_one, protected_hashes, read_json,
                                     read_npz, save_npz)
from src.data.processing_dataset import grouped_counts, model_input, write_dicts
from src.data.supervised_processing import (MotionReviewPolicy, check_participant_split,
    combine_tables, plan_session, validate_feature_table)
from src.data.training_inventory import participant_mapping
from src.features.extraction import FEATURE_NAMES, GeometryPolicy
from src.features.pipeline import write_table
from src.pose.quality import QualityPolicy

OLD = Path("data/processed/supervised_preparation/stage4_3/v1")
REVIEWED = Path("data/processed/supervised_preparation/stage4_3/human_overlay_review_v1")
HUMAN = Path("docs/reports/stage4_3_1_human_review_v1.json")
DEFAULT = "data/processed/supervised_preparation/stage4_3_2/v1"
GROUPS = {0: "train", 1: "train", 2: "train", 5: "train", 8: "train",
          6: "validation", 7: "test", 9: "test"}
PROPOSED = {**GROUPS, 3: "validation", 4: "test"}


def expanded_groups(previous):
    if {int(k): v for k, v in previous.items()} != GROUPS:
        raise ValueError("A divisão anterior diverge da base documentada.")
    return dict(PROPOSED)


def validate_new_selection(manifest, decisions, participant):
    plans = plan_session(manifest, participant, PROPOSED[participant])
    expected = {d["segment_id"]: d for d in decisions if d["session"] == manifest["session"]}
    if {p["segment"]["id"] for p in plans} != set(expected):
        raise ValueError("Seleção diverge das decisões humanas.")
    for plan in plans:
        decision = expected[plan["segment"]["id"]]
        if (decision["user_status"] not in ("aprovado", "aprovado_com_ressalvas")
                or decision["accepted_video_frames"] != plan["segment"]["video_frames"]
                or decision["participant_id"] != participant
                or decision["exercise"] != plan["segment"]["exercise"]):
            raise ValueError("Frames, classe, participante ou aprovação divergentes.")
    return plans


def restore_latest_labels(windows, subsets):
    """Transporta a revisão posterior de 30 janelas, sem refazer features antigas."""
    result = {k: v.copy() for k, v in windows.items()}
    identifiers = result["window_id"].tolist()
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("IDs antigos duplicados.")
    lookup = {wid: i for i, wid in enumerate(identifiers)}
    candidate_ids = set(subsets["candidates_with_missing"]["window_id"].tolist())
    uncertain_ids = set(subsets["uncertain_windows"]["window_id"].tolist())
    if candidate_ids & uncertain_ids or candidate_ids | uncertain_ids != set(identifiers):
        raise ValueError("Subconjuntos antigos não formam partição válida.")
    for subset in subsets.values():
        for row, wid in enumerate(subset["window_id"]):
            if str(wid) not in lookup:
                raise ValueError("Janela revisada desconhecida.")
            i = lookup[str(wid)]
            for key, old_key in (("X", "values"), ("X_valid", "valid"), ("y", "exercise"),
                                 ("participant_id", "participant_id"), ("split", "split")):
                a, b = np.asarray(subset[key][row]), np.asarray(result[old_key][i])
                equal = np.array_equal(a, b, equal_nan=True) if a.dtype.kind == "f" else np.array_equal(a, b)
                if not equal:
                    raise ValueError("Subconjunto revisado altera valores ou identidade antigos.")
    result["label_status"] = np.asarray(["needs_review" if w in uncertain_ids else "segment_label_candidate" for w in identifiers])
    expected_complete = set(subsets["candidates_complete_case"]["window_id"].tolist())
    actual_complete = set(result["window_id"][(result["label_status"] != "needs_review") & result["valid"].all(axis=1)].tolist())
    if actual_complete != expected_complete:
        raise ValueError("Elegibilidade antiga não foi preservada.")
    return result


def window_counts(table):
    uncertain = table["label_status"] == "needs_review"
    complete = table["valid"].all(axis=1)
    any_valid = table["valid"].any(axis=1)
    masks = {"all_windows": np.ones(len(complete), bool),
             "candidates_complete_case": ~uncertain & complete,
             "candidates_with_missing": ~uncertain & any_valid,
             "uncertain_windows": uncertain,
             "incomplete_candidates": ~uncertain & ~complete & any_valid,
             "no_eligible_features": ~any_valid}
    return masks, {k: int(v.sum()) for k, v in masks.items()}


def prepare_incremental(root):
    human = read_json(root / HUMAN)
    response = human["source_response"]
    if digest(root / response["path"]) != response["sha256"]:
        raise ValueError("Resposta humana alterada.")
    old_report = read_json(root / OLD / "dataset_report.json")
    groups = expanded_groups(old_report["participants"])
    for relative, receipt in read_json(root / OLD / "output_manifest.json").items():
        path = root / OLD / relative
        if path.stat().st_size != receipt["size_bytes"] or digest(path) != receipt["sha256"]:
            raise ValueError(f"Resultado histórico diverge de seu recibo: {relative}")
    old_started = read_json(root / OLD / "started.json")
    if (old_started["quality_policy"] != asdict(QualityPolicy())
            or old_started["geometry_policy"] != asdict(GeometryPolicy())
            or old_started["motion_review_policy"] != asdict(MotionReviewPolicy())
            or old_started["window_policy"] != {"frames": 30, "stride": 30, "minimum_feature_coverage": .8}):
        raise ValueError("Políticas atuais divergem das políticas anteriores.")
    notebook = root / "data/raw/mmfit_acquisition/stage4_1/official/EDA.ipynb"
    if digest(notebook) != "0cdfcc877803d202478ca11ac61c7915088d07b0ba60bffe45c4dd1a5ea73cf7":
        raise ValueError("Mapeamento oficial divergente.")
    people = participant_mapping(read_json(notebook))
    plans, validations = [], []
    for receipt in human["new_manifests"]:
        path = project_path(root, receipt["path"])
        if digest(path) != receipt["sha256"]:
            raise ValueError("Manifesto v2 diverge da revisão humana.")
        manifest = read_json(path)
        sid = manifest["session"]
        if sid not in ("w12", "w13") or people[sid] != {"w12": 3, "w13": 4}[sid]:
            raise ValueError("Sessão/participante inesperados.")
        print(f"Validating new sources: {sid}", flush=True)
        validations.append({"manifest_path": receipt["path"], "manifest_sha256": receipt["sha256"],
                            "validation": validate_sources(manifest, root)})
        for plan in validate_new_selection(manifest, human["decisions"], people[sid]):
            plan.update(manifest_path=receipt["path"], manifest_sha256=receipt["sha256"], video=manifest["sources"]["video"])
            plans.append(plan)
    if len(plans) != 13 or Counter(p["segment"]["session"] for p in plans) != {"w12": 4, "w13": 9}:
        raise ValueError("Esperados quatro segmentos w12 e nove w13.")
    return {"plans": sorted(plans, key=lambda p: p["segment"]["id"]), "source_validations": validations,
            "human_report_path": HUMAN.as_posix(), "human_report_sha256": digest(root / HUMAN),
            "context_correction": "Manifestos e resposta: w12=4, w13=9; contexto 6/7 não corresponde aos IDs aprovados.",
            "proposed_groups": groups, "split_status": "explicit_proposal_for_this_version_only; previous_dataset_unchanged; no_training_activation"}


def run_incremental(root, output_path=DEFAULT, resume=False):
    root = Path(root).resolve()
    output = project_path(root, output_path)
    if not output.is_relative_to(root / "data/processed") or output == root / "data/processed":
        raise ValueError("Use uma pasta própria dentro de data/processed.")
    if output.exists() and not resume:
        raise FileExistsError("Saída já existe; preservar e retomar explicitamente.")
    receipt, model = check_model(root)
    if shutil.disk_usage(root).free < 3_000_000_000:
        raise ValueError("Menos de 3 GB livres.")
    if resume:
        started = read_json(output / "started.json")
        plan = started["plan"]
        before = started["protected_inputs_before"]
        if any(digest(root / p) != sha for p, sha in before.items()):
            raise ValueError("Histórico protegido mudou; retomada recusada.")
    else:
        plan = prepare_incremental(root)
        print("Hashing protected historical files; no recomputation of old poses/features.", flush=True)
        before = protected_hashes(root, output)
        output.mkdir(parents=True, exist_ok=False)
        started = {"started_at_utc": utcnow(), "plan": plan, "protected_inputs_before": before,
            "model_receipt": receipt, "quality_policy": asdict(QualityPolicy()),
            "geometry_policy": asdict(GeometryPolicy()), "motion_review_policy": asdict(MotionReviewPolicy()),
            "window_policy": {"frames": 30, "stride": 30, "minimum_feature_coverage": .8},
            "settings": {"running_mode": "VIDEO", "num_poses": 1, "delegate": "CPU", "tracking_reset_per_segment": True,
                         "detection_confidence": .5, "presence_confidence": .5, "tracking_confidence": .5, "segmentation_masks": False},
            "free_disk_bytes": shutil.disk_usage(root).free,
            "environment": {"python": platform.python_version(), "packages": {p: version(p) for p in ("mediapipe", "numpy", "opencv-contrib-python", "matplotlib")}},
            "code_sha256": {p: digest(root / p) for p in ("src/data/incremental_processing.py", "src/data/processing_run.py", "src/pose/extraction.py", "src/pose/quality.py", "src/features/extraction.py", "src/features/geometry.py")}}
        save_json(output / "started.json", started, exclusive=True)
    from mediapipe.tasks.python.vision import PoseLandmarksConnections
    connections = [(c.start, c.end) for c in PoseLandmarksConnections.POSE_LANDMARKS]
    results = []
    for item in plan["plans"]:
        sid = item["segment"]["id"]
        path = output / "segments" / sid
        if (path / "segment_result.json").exists():
            result = read_json(path / "segment_result.json")
            if result["segment"] != item["segment"] or any(digest(path / p) != r["sha256"] for p, r in result["files"].items()):
                raise ValueError("Resultado parcial diverge; preservar para investigação.")
        elif path.exists():
            raise ValueError("Pasta parcial sem recibo; não sobrescrever.")
        else:
            print(f"Processing new segment {len(results)+1}/13: {sid}", flush=True)
            result = process_one(root, output, item, model, connections)
        results.append(result)
        print(f"Completed {sid}: {result['pose_detected_frames']}/{result['frames']} poses, {result['windows']} windows", flush=True)
        save_json(output / "progress.json", {"completed": len(results), "new_frames": sum(r["frames"] for r in results), "at_utc": utcnow()})
    if any(digest(root / p) != sha for p, sha in before.items()):
        raise ValueError("Histórico protegido alterado.")
    summary = {"segments": results, "errors": [], "new_segments": len(results), "new_frames": sum(r["frames"] for r in results),
               "protected_inputs_unchanged": True, "new_visual_approvals": 0, "training_performed": False, "new_downloads": 0,
               "completed_at_utc": utcnow()}
    save_json(output / "processing_summary.json", summary, exclusive=True)
    return summary


def consolidate_incremental(root, output_path=DEFAULT):
    root = Path(root).resolve()
    output = project_path(root, output_path)
    destination = output / "dataset"
    if destination.exists():
        raise FileExistsError("Consolidado já existe; não sobrescrever.")
    summary, started = read_json(output / "processing_summary.json"), read_json(output / "started.json")
    if len(summary["segments"]) != 13 or summary["new_frames"] != 1560 or not summary["protected_inputs_unchanged"]:
        raise ValueError("Processamento novo incompleto.")
    validation = read_json(root / REVIEWED / "validation.json")
    old_human_path = root / validation["report_path"]
    if digest(old_human_path) != validation["report_sha256"]:
        raise ValueError("Revisão anterior alterada.")
    if digest(root / OLD / "dataset_report.json") != read_json(old_human_path)["dataset_report_sha256"]:
        raise ValueError("Relatório histórico diverge da revisão dos overlays.")
    subsets = {}
    for name, receipt in validation["new_subset_files"].items():
        path = root / REVIEWED / name
        if digest(path) != receipt["sha256"]:
            raise ValueError("Subconjunto anterior alterado.")
        subsets[path.stem] = read_npz(path)
    update = read_json(root / REVIEWED / "label_eligibility_update.json")
    if digest(root / update["source_window_features_path"]) != update["source_window_features_sha256"]:
        raise ValueError("Tabela anterior alterada.")
    original = read_npz(root / OLD / "dataset/window_features.npz")
    old_windows = restore_latest_labels(original, subsets)
    reviews = {r["segment_id"]: r["status"] for r in read_json(old_human_path)["new_overlays"]}
    old_windows["pose_visual_review_status"] = np.asarray([reviews.get(str(s), str(previous)) for s, previous in zip(old_windows["segment_id"], old_windows["pose_visual_review_status"])])
    frames_list = [read_npz(root / OLD / "dataset/frame_features.npz")]
    windows_list = [old_windows]
    old_summary = read_json(root / OLD / "processing_summary.json")
    inventory = read_json(root / OLD / "dataset/segment_inventory.json")
    for item in inventory:
        item["source_result_path"] = (OLD / "segments" / item["segment_id"] / "segment_result.json").as_posix()
        item["reused_without_recalculation"] = True
        item["pose_visual_review_status"] = reviews.get(item["segment_id"], item["pose_visual_review_status"])
    events = read_json(root / OLD / "dataset/window_eligibility.json")
    extra = {e["window_id"]: e for e in read_json(root / REVIEWED / "additional_window_review.json")}
    for event in events:
        if event["window_id"] in extra:
            event["label_status"] = "needs_review"
            event["reasons"].append(extra[event["window_id"]]["reason"])
    for result in summary["segments"]:
        s, sid = result["segment"], result["segment"]["id"]
        folder = output / "segments" / sid
        if read_json(folder / "segment_result.json") != result or any(digest(folder / p) != r["sha256"] for p, r in result["files"].items()):
            raise ValueError("Derivado novo alterado.")
        if digest(root / result["manifest_path"]) != result["manifest_sha256"]:
            raise ValueError("Manifesto aprovado alterado.")
        frames, windows = read_npz(folder / "features/frame_features.npz"), read_npz(folder / "features/window_features.npz")
        label_events = read_json(folder / "quality/window_label_review.json")["windows"]
        for table in (frames, windows):
            table["split"] = np.full(len(table["values"]), result["split"])
        windows["window_id"] = np.asarray([f"{sid}:{a}-{b}" for a, b in zip(windows["frame_start"], windows["frame_end"])])
        windows["label_status"] = np.asarray([e["label_status"] for e in label_events])
        windows["pose_visual_review_status"] = np.full(len(label_events), "pending_human")
        for i, event in enumerate(label_events):
            events.append({**event, "window_id": str(windows["window_id"][i]), "segment_id": sid,
                "session": s["session"], "exercise": s["exercise"], "participant_id": result["participant_id"], "split": result["split"]})
        frames_list.append(frames); windows_list.append(windows)
        inventory.append({"segment_id": sid, "session": s["session"], "exercise": s["exercise"], "participant_id": result["participant_id"],
            "split": result["split"], "frames": result["frames"], "windows": result["windows"], "pose_visual_review_status": "pending_human",
            "source_result_path": (folder / "segment_result.json").relative_to(root).as_posix(), "reused_without_recalculation": False})
    frames, windows = combine_tables(frames_list), combine_tables(windows_list, True)
    people = check_participant_split(windows)
    if people != PROPOSED or len(set(windows["window_id"])) != len(windows["window_id"]) or len(inventory) != 82:
        raise ValueError("Divisão, duplicatas ou contagem consolidadas inválidas.")
    # Os números antigos permanecem idênticos e na mesma ordem.
    for key in original:
        if key in ("label_status", "pose_visual_review_status", "feature_names"):
            continue
        a, b = windows[key][:len(original["values"])], original[key]
        if not (np.array_equal(a, b, equal_nan=True) if a.dtype.kind == "f" else np.array_equal(a, b)):
            raise ValueError("Reúso alterou coluna histórica.")
    masks, counts = window_counts(windows)
    destination.mkdir()
    for name, table, window in (("frame_features", frames, False), ("window_features", windows, True)):
        save_npz(destination / f"{name}.npz", table)
        write_table(destination / f"{name}.csv", table, table["feature_names"].tolist(), window=window)
    for name, rows in masks.items():
        save_npz(destination / f"{name}.npz", model_input(windows, rows))
    # Pendência de revisão dos overlays é um eixo separado da completude numérica.
    save_npz(destination / "new_overlay_pending.npz", model_input(windows, np.isin(windows["session"], ["w12", "w13"])))
    save_json(destination / "window_eligibility.json", events, exclusive=True)
    save_json(destination / "segment_inventory.json", inventory, exclusive=True)
    rows = []
    for person, split in sorted(people.items()):
        for exercise in ("squats", "bicep_curls", "jumping_jacks"):
            selected = (windows["participant_id"] == person) & (windows["exercise"] == exercise)
            rows.append({"participant_id": person, "split_proposal": split, "exercise": exercise,
                "segments": len(set(windows["segment_id"][selected])),
                **{k: int((v & selected).sum()) for k, v in masks.items()}})
    write_dicts(destination / "participant_class_inventory.csv", rows, tuple(rows[0]))
    save_json(destination / "participant_class_inventory.json", rows, exclusive=True)
    coverage = {scope: {name: float(frames["valid"][select, j].mean()) for j, name in enumerate(FEATURE_NAMES)}
                for scope, select in {"all": np.ones(len(frames["values"]), bool), "new": np.isin(frames["session"], ["w12", "w13"]),
                                      **{g: frames["split"] == g for g in ("train", "validation", "test")}}.items()}
    baseline_masks, baseline_counts = window_counts(old_windows)
    report = {"schema_version": 1, "created_at_utc": utcnow(), "segments": 82, "reused_segments": 69,
        "new_segments": 13, "new_frames": summary["new_frames"], "frames": len(frames["values"]),
        "new_detected_pose_frames": sum(r["pose_detected_frames"] for r in summary["segments"]),
        "new_pose_inference_seconds": sum(r["inference_seconds"] for r in summary["segments"]),
        "counts": counts, "before_counts": baseline_counts,
        "complete_numerical_windows_all_labels": int(windows["valid"].all(axis=1).sum()),
        "incomplete_numerical_windows_all_labels": int((~windows["valid"].all(axis=1)).sum()),
        "coverage_by_split_class": {k: grouped_counts(windows, v) for k, v in masks.items()},
        "before_by_split_class": {k: grouped_counts(old_windows, v) for k, v in baseline_masks.items()},
        "participants": people, "split_decision": started["plan"]["split_status"],
        "old_groups_preserved": True, "participant_overlap": False,
        "participant_class_inventory": rows, "frame_feature_coverage": coverage,
        "new_overlay_review": "pending_human", "new_overlay_review_windows": 52,
        "historical_overlay_reviews_preserved": True, "historical_uncertain_windows_preserved": 30,
        "new_uncertain_windows": int((masks["uncertain_windows"] & np.isin(windows["session"], ["w12", "w13"])).sum()),
        "new_review_reasons": dict(Counter(reason for e in events if e["session"] in ("w12", "w13") for reason in e["reasons"])),
        "remainder_frames": {r["segment"]["id"]: r["uncovered_frames"] for r in old_summary["segments"] + summary["segments"] if r["uncovered_frames"]},
        "notes": "Complete-case candidates are computational subsets, not new human approvals. New overlays require directed review. No imputation/scaling/classifier fitted.",
        "model": started["model_receipt"], "new_download_bytes": 0, "classifier_trained": False}
    save_json(output / "dataset_report.json", report, exclusive=True)
    return report
