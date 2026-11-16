"""Execução auditável da Etapa 4.3; as CLIs antigas continuam restritas ao escopo original."""

from collections import Counter
from dataclasses import asdict
from importlib.metadata import version
import json
from pathlib import Path
import platform
import shutil
from time import perf_counter

import numpy as np

from scripts.review_alignment import project_path, validate_sources
from src.data.acquisition import digest, save_json, utcnow
from src.data.supervised_processing import (WINDOW_NAMES, MotionReviewPolicy, derive_features, motion_review,
                                          plan_session, validate_feature_table)
from src.data.training_inventory import participant_mapping
from src.features.extraction import FEATURE_NAMES, GeometryPolicy
from src.features.pipeline import validate_masks
from src.pose.extraction import APPROVED_W16, extract_segment, mediapipe_detector
from src.pose.quality import QualityPolicy, load_extracted_segment
from src.reporting.review_media import transcode_preview

REGISTRY = "data/processed/training_preparation/stage4_1/human_review_round2_v1/selection_inventory.json"
OLD_RUN = "data/processed/poses/w16/mediapipe_full_run03"
OLD_QUALITY = "data/processed/pose_quality/w16/v2"
OLD_FEATURES = "data/processed/features/w16/v2"
MODEL_RECEIPT = "docs/models/pose_landmarker_full_official.json"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_npz(path):
    with np.load(path, allow_pickle=False) as z:
        return dict(z)


def save_npz(path, data):
    with Path(path).open("xb") as stream:
        np.savez_compressed(stream, **data)


def protected_hashes(root, output):
    files = set()
    for name in ("data/raw", "data/processed", "docs/manifests", "docs/reports", "docs/models", "models/pretrained"):
        files.update(p for p in (root / name).rglob("*") if p.is_file() and not p.is_relative_to(output))
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(files)}


def prepare_plan(root, registry_path=REGISTRY):
    registry = read_json(root / registry_path)
    review_path = project_path(root, registry["human_review_report"])
    if digest(review_path) != registry["human_review_report_sha256"]:
        raise ValueError("Inventário não corresponde ao relatório humano atual.")
    review = read_json(review_path)
    if registry["manifest_versions"] != review["manifest_versions"]:
        raise ValueError("Versões do inventário e da revisão divergem.")
    notebook = root / "data/raw/mmfit_acquisition/stage4_1/official/EDA.ipynb"
    if digest(notebook) != "0cdfcc877803d202478ca11ac61c7915088d07b0ba60bffe45c4dd1a5ea73cf7":
        raise ValueError("Mapeamento oficial de participantes divergente.")
    people = participant_mapping(read_json(notebook))
    group_for_person = {0: "train", 1: "train", 2: "train", 5: "train", 8: "train",
                        6: "validation", 7: "test", 9: "test"}
    expected = {e["segment_id"]: e for e in registry["approved_segments"]}
    if (len(expected) != 69 or len(registry["approved_segments"]) != 69
            or sum(e["frames"] for e in expected.values()) != 8302
            or Counter(e["exercise"] for e in expected.values()) != {"squats": 25, "bicep_curls": 25, "jumping_jacks": 19}):
        raise ValueError("Esta etapa exige o inventário atual de 69 segmentos / 8302 frames.")
    plans, errors, validations = [], [], []
    for entry in registry["manifest_versions"]:
        session = entry["session"]
        try:
            path = project_path(root, entry["path"])
            if not path.name.endswith("_selection_v3.json") or digest(path) != entry["sha256"]:
                raise ValueError("Manifesto v3 não corresponde ao hash aprovado.")
            manifest = read_json(path)
            if manifest["session"] != session:
                raise ValueError("Sessão do manifesto divergente.")
            print(f"Validating v3 sources: {session}", flush=True)
            verified = validate_sources(manifest, root)
            items = plan_session(manifest, people[session], group_for_person[people[session]])
            ids = {p["segment"]["id"] for p in items}
            if ids != {e["segment_id"] for e in expected.values() if e["session"] == session}:
                raise ValueError("IDs aprovados divergem do inventário humano.")
            for item in items:
                s = item["segment"]
                original = expected[s["id"]]
                if (s["video_frames"] != original["video_frames"] or s["exercise"] != original["exercise"]
                        or item["participant_id"] != original["participant_id"] or item["split"] != original["split_proposal"]):
                    raise ValueError("Frames, classe, pessoa ou grupo divergem da seleção humana.")
                item.update(manifest_path=entry["path"], manifest_sha256=entry["sha256"], video=manifest["sources"]["video"])
            plans.extend(items)
            validations.append({"session": session, "manifest_path": entry["path"], "manifest_sha256": entry["sha256"], "result": verified})
        except (ValueError, OSError, KeyError, TypeError) as error:
            errors.append({"session": session, "stage": "source_validation", "error": f"{type(error).__name__}: {error}",
                           "affected_segments": [e["segment_id"] for e in expected.values() if e["session"] == session]})
    return {"registry_path": registry_path, "registry_sha256": digest(root / registry_path),
            "human_report_path": registry["human_review_report"], "human_report_sha256": digest(review_path),
            "expected_segments": list(expected.values()), "plans": sorted(plans, key=lambda p: (p["segment"]["session"], p["source_csv_record"])),
            "errors": errors, "source_validations": validations}


def check_model(root):
    receipt = read_json(root / MODEL_RECEIPT)
    expected_url = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task"
    model = project_path(root, receipt["local_path"])
    if (receipt["source_url"] != expected_url or model.stat().st_size != receipt["size_bytes"]
            or digest(model) != receipt["sha256"] or receipt["sha256"] != "4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad"):
        raise ValueError("Modelo local não é o mesmo bundle oficial validado anteriormente.")
    return receipt, model


def reuse_segment(root, plan):
    segment = plan["segment"]
    sid = segment["id"]
    if sid not in APPROVED_W16 or (segment["exercise"], segment["video_frames"]["start"], segment["video_frames"]["end"]) != APPROVED_W16[sid]:
        raise ValueError("Resultado anterior não corresponde à seleção v3 atual.")
    run_path, quality_path, features_path = [root / p for p in (OLD_RUN, OLD_QUALITY, OLD_FEATURES)]
    run = read_json(run_path / "run_metadata.json")
    human = read_json(root / "docs/reports/w16_pose_quality_human_review_v1.json")
    feature_human = read_json(root / "docs/reports/w16_features_human_review_v1.json")
    if digest(run_path / "run_metadata.json") != human["source_execution"]["run_metadata_sha256"]:
        raise ValueError("Execução anterior diverge da revisão humana.")
    old = next(s for s in run["segments"] if s["segment"]["id"] == sid)
    if old["segment"] != segment:
        raise ValueError("Limites originais alterados; não reutilizar automaticamente.")
    for name, receipt in old["files"].items():
        if digest(run_path / sid / name) != receipt["sha256"]:
            raise ValueError("Artefato antigo modificado.")
    qreport = read_json(quality_path / "quality_report.json")
    partial_review = read_json(root / "docs/reports/w16_quality_partial_review_v1.json")
    if partial_review["quality_report_sha256"] != digest(quality_path / "quality_report.json"):
        raise ValueError("Qualidade anterior diverge da revisão registrada.")
    if qreport["policy"] != asdict(QualityPolicy()):
        raise ValueError("Política de qualidade anterior incompatível.")
    q = next(s for s in qreport["segments"] if s["segment"]["id"] == sid)
    if digest(quality_path / sid / "masks.npz") != q["files"]["masks.npz"]["sha256"]:
        raise ValueError("Máscaras anteriores divergentes.")
    for name in ("frame_features", "window_features"):
        if digest(features_path / f"{name}.npz") != feature_human["source"][f"{name}_npz_sha256"]:
            raise ValueError("Features anteriores divergem da revisão humana.")
    if digest(features_path / "features_metadata.json") != feature_human["source"]["features_metadata_sha256"]:
        raise ValueError("Metadados anteriores divergentes.")
    feature_metadata = read_json(features_path / "features_metadata.json")
    wp = feature_metadata["window_policy"]
    if (feature_metadata["geometry_policy"] != asdict(GeometryPolicy())
            or (wp["window_frames"], wp["stride_frames"], wp["min_coverage"]) != (30, 30, .8)):
        raise ValueError("Esquema/janelas antigos incompatíveis.")
    arrays = load_extracted_segment(run_path / sid, segment)
    masks = read_npz(quality_path / sid / "masks.npz")
    validate_masks(arrays, masks)
    tables = {}
    for name in ("frame_features", "window_features"):
        data = read_npz(features_path / f"{name}.npz")
        select = data["segment_id"] == sid
        tables[name] = {k: v.copy() if k == "feature_names" else v[select].copy() for k, v in data.items()}
        validate_feature_table(tables[name], name == "window_features")
    frames, windows = tables["frame_features"], tables["window_features"]
    if (not np.array_equal(frames["frame_index"], arrays["frame_index"])
            or not np.all(frames["participant_id"] == plan["participant_id"])):
        raise ValueError("Identificação das features antigas divergente.")
    summary = next(s for s in feature_metadata["segments"] if s["segment"]["id"] == sid)
    return arrays, {"quality": q["quality"], "masks": masks, "normalization": summary["normalization"],
                    "frames": frames, "windows": windows, "uncovered_frames": summary["uncovered_frames"]}, run_path / sid, old


def process_one(root, output, plan, model, connections):
    segment, start = plan["segment"], perf_counter()
    sid = segment["id"]
    destination = output / "segments" / sid
    reused = sid in APPROVED_W16
    if reused:
        arrays, derived, source_pose, extraction = reuse_segment(root, plan)
        destination.mkdir(parents=True, exist_ok=False)
        audit = destination / "audit"
        audit.mkdir()
        transcode_preview(source_pose / "overlay.mp4", audit / "overlay.webm", audit / "poster.jpg")
        preview_path = audit / "overlay.webm"
        preview_sheet = source_pose / "temporal_review.jpg"
    else:
        destination.mkdir(parents=True, exist_ok=False)
        source_pose = destination / "pose"
        extraction = extract_segment(root / plan["video"]["path"], segment, source_pose, plan["video"]["fps"],
                                     mediapipe_detector, model, connections, participant_id=plan["participant_id"], preview_container="webm")
        arrays = load_extracted_segment(source_pose, segment)
        if not np.all(arrays["participant_id"] == plan["participant_id"]):
            raise ValueError("Participante da nova extração divergente.")
        derived = derive_features(arrays, plan["video"]["width"], plan["video"]["height"], plan)
        preview_path = source_pose / "overlay.webm"
        preview_sheet = source_pose / "temporal_review.jpg"
    qdir, fdir = destination / "quality", destination / "features"
    qdir.mkdir(); fdir.mkdir()
    save_npz(qdir / "masks.npz", derived["masks"])
    save_json(qdir / "quality.json", {"policy": asdict(QualityPolicy()), "statistics": derived["quality"], "reused": reused,
                                    "new_visual_review_status": "not_new_extraction" if reused else "pending_human"}, exclusive=True)
    for name, table, window in (("frame_features", derived["frames"], False), ("window_features", derived["windows"], True)):
        validate_feature_table(table, window)
        save_npz(fdir / f"{name}.npz", table)
    motion = motion_review(arrays, derived["masks"], derived["frames"]["timestamp_msec"], derived["normalization"],
                           plan["video"]["width"], plan["video"]["height"], derived["windows"], human_interruption=plan["human_motion_interruption"])
    save_npz(qdir / "motion_review.npz", {"frame_index": arrays["frame_index"],
                                          "max_joint_speed_body_per_s": motion["frame_max_joint_speed_body_per_s"]})
    save_json(qdir / "window_label_review.json", {"policy": motion["policy"], "windows": motion["windows"],
                                                "scores_do_not_confirm_pause": True}, exclusive=True)
    summary = {"segment": segment, "participant_id": plan["participant_id"], "split": plan["split"],
               "source_csv_record": plan["source_csv_record"], "status": "completed", "reused_original_pose_and_features": reused,
               "pose_path": source_pose.relative_to(root).as_posix(), "preview_path": preview_path.relative_to(root).as_posix(),
               "preview_sheet": preview_sheet.relative_to(root).as_posix(), "pose_visual_review_status": "prior_user_review_preserved" if reused else "pending_human",
               "manifest_path": plan["manifest_path"], "manifest_sha256": plan["manifest_sha256"], "human_clip_review": plan["human_review"],
               "normalization": derived["normalization"], "quality": {k: v for k, v in derived["quality"].items() if k not in ("joints", "temporal_candidates")},
               "frames": len(arrays["frame_index"]), "windows": len(derived["windows"]["values"]),
               "pose_detected_frames": int(arrays["pose_detected"].sum()), "uncovered_frames": derived["uncovered_frames"],
               "feature_valid_frame_counts": derived["frames"]["valid"].sum(axis=0).tolist(),
               "feature_window_eligible_counts": derived["windows"]["valid"].sum(axis=0).tolist(),
               "timestamp_sources": extraction["timestamps"]["sources_counts"], "timing_seconds": perf_counter() - start,
               "inference_seconds": 0.0 if reused else extraction["timing"]["inference_seconds"],
               "original_pose_npz_sha256": digest(source_pose / "landmarks.npz"),
               "files": {p.relative_to(destination).as_posix(): {"size_bytes": p.stat().st_size, "sha256": digest(p)}
                         for p in destination.rglob("*") if p.is_file()}}
    save_json(destination / "segment_result.json", summary, exclusive=True)
    return summary


def run_segments(root, output_path, resume=False):
    root = Path(root).resolve()
    output = project_path(root, output_path)
    processed = (root / "data/processed").resolve()
    if output == processed or not output.is_relative_to(processed):
        raise ValueError("A saída deve ser uma pasta própria em data/processed.")
    if output.exists() and not resume:
        raise FileExistsError("Saída já existe; use --resume somente para continuar esta execução.")
    receipt, model = check_model(root)
    if shutil.disk_usage(root).free < 3_000_000_000:
        raise ValueError("Espaço livre insuficiente para processamento e temporários (mínimo 3 GB).")
    if resume:
        started = read_json(output / "started.json")
        if digest(root / started["plan"]["registry_path"]) != started["plan"]["registry_sha256"]:
            raise ValueError("Inventário alterado; não retomar com outra seleção.")
        if any(digest(root / v["manifest_path"]) != v["manifest_sha256"] for v in started["plan"]["source_validations"]):
            raise ValueError("Manifesto mudou; não retomar.")
        plan = started["plan"]
        before = started["protected_inputs_before"]
        if any(digest(root / p) != sha for p, sha in before.items()):
            raise ValueError("Fonte protegida mudou; retomada recusada.")
    else:
        plan = prepare_plan(root)
        before = protected_hashes(root, output)
        output.mkdir(parents=True, exist_ok=False)
        started = {"started_at_utc": utcnow(), "plan": plan, "protected_inputs_before": before,
                   "model_receipt": receipt, "free_disk_bytes": shutil.disk_usage(root).free,
                   "quality_policy": asdict(QualityPolicy()), "geometry_policy": asdict(GeometryPolicy()),
                   "window_policy": {"frames": 30, "stride": 30, "minimum_feature_coverage": .8},
                   "motion_review_policy": asdict(MotionReviewPolicy()),
                   "environment": {"python": platform.python_version(), "packages": {p: version(p) for p in ("mediapipe", "numpy", "opencv-contrib-python", "matplotlib")}},
                   "code_sha256": {p: digest(root / p) for p in ("src/pose/extraction.py", "src/pose/quality.py", "src/features/extraction.py", "src/features/geometry.py", "src/data/supervised_processing.py", "src/data/processing_run.py")}}
        save_json(output / "started.json", started, exclusive=True)
    from mediapipe.tasks.python.vision import PoseLandmarksConnections
    connections = [(c.start, c.end) for c in PoseLandmarksConnections.POSE_LANDMARKS]
    results, errors = [], list(plan["errors"])
    for item in plan["plans"]:
        sid = item["segment"]["id"]
        path = output / "segments" / sid
        try:
            result_path = path / "segment_result.json"
            if result_path.exists():
                result = read_json(result_path)
                if result["segment"] != item["segment"] or any(digest(path / p) != f["sha256"] for p, f in result["files"].items()):
                    raise ValueError("Resultado anterior/artefatos modificados; não reutilizar.")
            elif path.exists():
                raise ValueError("Pasta parcial preservada; requer investigação, sem sobrescrita.")
            else:
                print(f"Processing {len(results)+1}/{len(plan['plans'])}: {sid}", flush=True)
                result = process_one(root, output, item, model, connections)
            results.append(result)
            print(f"Completed {sid}: {result['pose_detected_frames']}/{result['frames']} poses, {result['windows']} windows, reused={result['reused_original_pose_and_features']}", flush=True)
        except Exception as error:
            problem = {"segment_id": sid, "session": item["segment"]["session"], "stage": "segment_processing", "error": f"{type(error).__name__}: {error}"}
            errors.append(problem)
            print(f"Segment error (others continue): {problem}", flush=True)
        save_json(output / "progress.json", {"completed": len(results), "planned": len(plan["plans"]), "errors": errors, "last_segment": sid, "at_utc": utcnow()})
    after = {p: digest(root / p) for p in before}
    if after != before:
        raise ValueError("Arquivo protegido alterado; não declarar conclusão validada.")
    summary = {"schema_version": 1, "completed_at_utc": utcnow(), "segments": results, "errors": errors,
               "expected_segment_count": 69, "completed_segment_count": len(results), "frames": sum(r["frames"] for r in results),
               "new_segments": sum(not r["reused_original_pose_and_features"] for r in results),
               "new_frames": sum(r["frames"] for r in results if not r["reused_original_pose_and_features"]),
               "protected_inputs_unchanged": before == after, "protected_inputs_after": after,
               "new_visual_approvals": 0, "training_performed": False, "new_downloads": 0}
    save_json(output / "processing_summary.json", summary)
    return summary
