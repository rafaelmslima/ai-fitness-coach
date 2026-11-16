"""Consolidação de atributos, rastreabilidade e incerteza; nenhum estimador é ajustado."""

from collections import Counter
import csv
import json
from pathlib import Path

import numpy as np

from scripts.review_alignment import project_path
from src.data.acquisition import digest, save_json, utcnow
from src.data.processing_run import read_json, read_npz, save_npz
from src.data.supervised_processing import WINDOW_NAMES, check_participant_split, combine_tables, validate_feature_table
from src.features.extraction import FEATURE_NAMES, feature_schema
from src.features.pipeline import write_table
from src.pose.quality import REASON_BITS


def missing_feature_causes(arrays, masks, frames, normalization):
    """Uma causa primária por célula ausente; critérios de qualidade ficam preservados."""
    counts = []
    source_frames = arrays["frame_index"]
    static = masks["valid_landmark"]
    ref = normalization["reference_frame"]
    for j, schema in enumerate(feature_schema()):
        reasons = Counter()
        for i in np.flatnonzero(~frames["valid"][:, j]):
            if j in (7, 8) and i == 0:
                reason = "no_previous_frame_at_segment_start"
            elif j in (7, 8) and source_frames[i] != source_frames[i - 1] + 1:
                reason = "nonconsecutive_frames"
            elif j >= 6 and (ref is None or source_frames[i] < ref or (j >= 7 and source_frames[i - 1] < ref)):
                reason = "body_reference_not_yet_available"
            elif not static[i, list(schema["landmarks"])].all():
                reason = "landmark_mask_rejected_required_point"
            elif j >= 7 and not static[i - 1, (23, 24)].all():
                reason = "previous_hip_mask_rejected"
            elif j >= 7 and not masks["valid_temporal_pair_xy"][i, (23, 24)].all():
                reason = "unreliable_xy_transition"
            else:
                reason = "degenerate_geometry_or_too_short_vector"
            reasons[reason] += 1
        counts.append({"feature": FEATURE_NAMES[j], "nan_frames": int((~frames["valid"][:, j]).sum()), "primary_causes": dict(reasons)})
    return counts


def model_input(table, rows):
    """Classe e IDs são arrays separados; nunca concatenados ao vetor X."""
    rows = np.asarray(rows)
    if rows.dtype != np.bool_ or rows.shape != (len(table["values"]),):
        raise ValueError("Seleção de linhas deve ser booleana e corresponder à tabela.")
    result = {"X": table["values"][rows].copy(), "X_valid": table["valid"][rows].copy(),
              "y": table["exercise"][rows].copy(), "feature_names": table["feature_names"].copy(),
              "source_window_index": np.flatnonzero(rows)}
    for key in ("participant_id", "session", "segment_id", "source_csv_record", "frame_start", "frame_end",
                "timestamp_start_msec", "timestamp_end_msec", "frame_count", "coverage", "valid_count", "split",
                "window_id", "label_status", "pose_visual_review_status"):
        result[key] = table[key][rows].copy()
    if result["X"].shape[1] != 36 or tuple(result["feature_names"]) != WINDOW_NAMES:
        raise ValueError("Entrada preditiva deve ter exatamente os 36 atributos geométricos agregados.")
    return result


def write_dicts(path, rows, fields):
    with Path(path).open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({k: r.get(k) for k in fields} for r in rows)


def grouped_counts(table, selected=None):
    selected = np.ones(len(table["values"]), bool) if selected is None else selected
    return {group: {c: int((selected & (table["split"] == group) & (table["exercise"] == c)).sum())
                    for c in ("squats", "bicep_curls", "jumping_jacks")}
            for group in ("train", "validation", "test")}


def consolidate_processing(root, output_path):
    root = Path(root).resolve()
    output = project_path(root, output_path)
    destination = output / "dataset"
    if destination.exists():
        raise FileExistsError("Dataset já existe; não sobrescrever resultados consolidados.")
    summary = read_json(output / "processing_summary.json")
    started = read_json(output / "started.json")
    if not summary["protected_inputs_unchanged"]:
        raise ValueError("As fontes não passaram na verificação de preservação.")
    frames_list, windows_list, events_all, inventory, missing_causes_by_segment = [], [], [], [], []
    seen = set()
    for result in summary["segments"]:
        segment = result["segment"]
        sid = segment["id"]
        folder = output / "segments" / sid
        if sid in seen or read_json(folder / "segment_result.json") != result:
            raise ValueError("Recibo de segmento duplicado/divergente.")
        seen.add(sid)
        if digest(root / result["manifest_path"]) != result["manifest_sha256"]:
            raise ValueError("Manifesto atual mudou após o processamento.")
        for path, receipt in result["files"].items():
            if digest(folder / path) != receipt["sha256"]:
                raise ValueError(f"Derivado alterado: {sid}/{path}")
        if digest(root / result["pose_path"] / "landmarks.npz") != result["original_pose_npz_sha256"]:
            raise ValueError("Landmarks de origem mudaram.")
        frames = read_npz(folder / "features/frame_features.npz")
        windows = read_npz(folder / "features/window_features.npz")
        validate_feature_table(frames)
        validate_feature_table(windows, True)
        if (not np.array_equal(frames["frame_index"], np.arange(segment["video_frames"]["start"], segment["video_frames"]["end"] + 1))
                or not np.all(frames["participant_id"] == result["participant_id"])):
            raise ValueError("Frames/participante divergentes da seleção.")
        for table in (frames, windows):
            if (not np.all(table["segment_id"] == sid) or not np.all(table["session"] == segment["session"])
                    or not np.all(table["exercise"] == segment["exercise"])):
                raise ValueError("Metadados de janela/frame divergentes da seleção humana.")
        if not (np.all(windows["frame_start"] >= segment["video_frames"]["start"])
                and np.all(windows["frame_end"] <= segment["video_frames"]["end"])):
            raise ValueError("Janela ultrapassa os limites do segmento.")
        raw_arrays = read_npz(root / result["pose_path"] / "landmarks.npz")
        masks = read_npz(folder / "quality/masks.npz")
        missing_causes_by_segment.append({"segment_id": sid, "features": missing_feature_causes(raw_arrays, masks, frames, result["normalization"])})
        for table in (frames, windows):
            table["split"] = np.full(len(table["values"]), result["split"])
        label_events = read_json(folder / "quality/window_label_review.json")["windows"]
        if len(label_events) != len(windows["values"]):
            raise ValueError("Lista de revisão não corresponde às janelas.")
        identifiers = []
        for i, event in enumerate(label_events):
            if (event["frame_start"], event["frame_end"]) != (int(windows["frame_start"][i]), int(windows["frame_end"][i])):
                raise ValueError("Intervalos de revisão divergentes.")
            window_id = f"{sid}:{event['frame_start']}-{event['frame_end']}"
            identifiers.append(window_id)
            events_all.append({**event, "window_id": window_id, "segment_id": sid, "participant_id": result["participant_id"],
                               "session": segment["session"], "exercise": segment["exercise"], "split": result["split"],
                               "eligible_aggregate_features": int(windows["valid"][i].sum()),
                               "preview_path": result["preview_path"],
                               "preview_start_seconds": (event["frame_start"] - segment["video_frames"]["start"]) / 30,
                               "preview_end_seconds": (event["frame_end"] - segment["video_frames"]["start"] + 1) / 30})
        windows["window_id"] = np.asarray(identifiers)
        windows["label_status"] = np.asarray([e["label_status"] for e in label_events])
        windows["pose_visual_review_status"] = np.full(len(identifiers), result["pose_visual_review_status"])
        frames_list.append(frames)
        windows_list.append(windows)
        inventory.append({"segment_id": sid, "participant_id": result["participant_id"], "session": segment["session"],
                          "exercise": segment["exercise"], "split": result["split"], "status": "completed",
                          "frames": result["frames"], "pose_detected_frames": result["pose_detected_frames"],
                          "windows": result["windows"], "complete_feature_windows": int(windows["valid"].all(axis=1).sum()),
                          "label_review_windows": sum(e["label_status"] == "needs_review" for e in label_events),
                          "uncovered_frames": result["uncovered_frames"], "reused": result["reused_original_pose_and_features"],
                          "pose_visual_review_status": result["pose_visual_review_status"], "preview_path": result["preview_path"]})
    expected = {s["segment_id"] for s in started["plan"]["expected_segments"]}
    affected = set()
    for error in summary["errors"]:
        affected.update(error.get("affected_segments", []))
        if error.get("segment_id"):
            affected.add(error["segment_id"])
    if expected - seen - affected or seen - expected:
        raise ValueError("Há segmento aprovado sem conclusão nem erro documentado.")
    frames = combine_tables(frames_list)
    windows = combine_tables(windows_list, True)
    people = check_participant_split(windows)
    if len(set(windows["window_id"])) != len(windows["window_id"]):
        raise ValueError("Janelas duplicadas.")
    review = windows["label_status"] == "needs_review"
    complete = windows["valid"].all(axis=1)
    any_feature = windows["valid"].any(axis=1)
    label_candidates = ~review
    usable_with_missing = label_candidates & any_feature
    usable_complete = label_candidates & complete
    destination.mkdir()
    for name, table, is_window in (("frame_features", frames, False), ("window_features", windows, True)):
        save_npz(destination / f"{name}.npz", table)
        write_table(destination / f"{name}.csv", table, table["feature_names"].tolist(), window=is_window)
    subsets = {"all_windows": np.ones(len(review), bool), "candidates_with_missing": usable_with_missing,
               "candidates_complete_case": usable_complete, "uncertain_windows": review,
               "no_eligible_features": ~any_feature}
    for name, rows in subsets.items():
        save_npz(destination / f"{name}.npz", model_input(windows, rows))
    uncertain = [e for e in events_all if e["label_status"] == "needs_review"]
    for name, events in (("window_eligibility", events_all), ("windows_requiring_review", uncertain)):
        save_json(destination / f"{name}.json", events, exclusive=True)
        records = [{**e, "reasons": ";".join(e["reasons"])} for e in events]
        write_dicts(destination / f"{name}.csv", records,
                    ("window_id", "segment_id", "participant_id", "session", "exercise", "split", "frame_start", "frame_end",
                     "label_status", "reasons", "motion_pair_coverage", "low_motion_fraction", "max_joint_speed_median_body_per_s",
                     "eligible_aggregate_features", "preview_path", "preview_start_seconds", "preview_end_seconds"))
    for e in started["plan"]["expected_segments"]:
        if e["segment_id"] not in seen:
            inventory.append({"segment_id": e["segment_id"], "participant_id": e["participant_id"], "session": e["session"],
                              "exercise": e["exercise"], "split": e["split_proposal"], "status": "error_documented"})
    save_json(destination / "segment_inventory.json", inventory, exclusive=True)
    write_dicts(destination / "segment_inventory.csv", inventory,
                ("segment_id", "participant_id", "session", "exercise", "split", "status", "frames", "pose_detected_frames",
                 "windows", "complete_feature_windows", "label_review_windows", "reused", "pose_visual_review_status", "preview_path"))
    group_rows = []
    for person in sorted(people):
        for exercise in ("squats", "bicep_curls", "jumping_jacks"):
            rows = (windows["participant_id"] == person) & (windows["exercise"] == exercise)
            group_rows.append({"participant_id": person, "split": people[person], "exercise": exercise,
                               "segments": len(set(windows["segment_id"][rows])), "windows": int(rows.sum()),
                               "label_review_windows": int((rows & review).sum()),
                               "candidate_windows_with_missing": int((rows & usable_with_missing).sum()),
                               "complete_case_candidates": int((rows & usable_complete).sum())})
    write_dicts(destination / "participant_class_inventory.csv", group_rows, tuple(group_rows[0]))
    missing = []
    for j, name in enumerate(WINDOW_NAMES):
        missing.append({"feature": name, "windows": len(review), "valid_windows": int(windows["valid"][:, j].sum()),
                        "nan_windows": int(np.isnan(windows["values"][:, j]).sum()),
                        "eligibility_fraction": float(windows["valid"][:, j].mean())})
    save_json(destination / "aggregate_feature_missingness.json", missing, exclusive=True)
    write_dicts(destination / "aggregate_feature_missingness.csv", missing, tuple(missing[0]))
    coverage = {"all_windows": grouped_counts(windows), "label_candidates": grouped_counts(windows, label_candidates),
                "candidates_with_missing": grouped_counts(windows, usable_with_missing),
                "complete_case_candidates": grouped_counts(windows, usable_complete), "uncertain_windows": grouped_counts(windows, review)}
    ready_dense = not summary["errors"] and all(n > 0 for g in coverage["complete_case_candidates"].values() for n in g.values())
    report = {"schema_version": 1, "created_at_utc": utcnow(), "processing_summary_sha256": digest(output / "processing_summary.json"),
              "segments_expected": 69, "segments_completed": len(seen), "segments_reused": 3 if len(seen) == 69 else sum(r["reused"] for r in inventory if r.get("status") == "completed"),
              "frames": len(frames["values"]), "new_pose_frames": summary["new_frames"], "new_pose_segments": summary["new_segments"],
              "pose_detected_frames": sum(r["pose_detected_frames"] for r in summary["segments"]),
              "participants": people, "class_segments": dict(Counter(r["exercise"] for r in inventory if r["status"] == "completed")),
              "window_count": len(review), "window_policy": started["window_policy"], "feature_names": list(FEATURE_NAMES),
              "aggregate_feature_names": list(WINDOW_NAMES), "feature_schema": feature_schema(),
              "frame_feature_valid_counts": frames["valid"].sum(axis=0).tolist(),
              "frame_feature_nan_count": int(np.isnan(frames["values"]).sum()),
              "window_feature_nan_count": int(np.isnan(windows["values"]).sum()),
              "subset_counts": {k: int(v.sum()) for k, v in subsets.items()},
              "coverage_by_split_class": coverage, "review_reasons": dict(Counter(reason for e in events_all for reason in e["reasons"])),
              "uncovered_frames": {r["segment"]["id"]: r["uncovered_frames"] for r in summary["segments"] if r["uncovered_frames"]},
              "feature_missingness": missing, "group_inventory": group_rows,
              "raw_quality_flag_counts": {k: sum(r["quality"]["flag_counts"][k] for r in summary["segments"]) for k in REASON_BITS},
              "quality_valid_landmark_observations": sum(r["quality"]["valid_landmark_observations"] for r in summary["segments"]),
              "landmark_observations": len(frames["values"]) * 33,
              "xy_motion_alerts": sum(r["quality"]["candidate_xy"] for r in summary["segments"]),
              "z_motion_alerts": sum(r["quality"]["candidate_z"] for r in summary["segments"]),
              "timestamp_sources": dict(Counter({k: sum(r["timestamp_sources"].get(k, 0) for r in summary["segments"]) for k in set().union(*(r["timestamp_sources"] for r in summary["segments"]))})),
              "new_overlays_human_review": "pending_human; no automatic visual approval", "errors": summary["errors"],
              "preserved_inputs": summary["protected_inputs_unchanged"], "participant_overlap": False,
              "statistical_preprocessors_fitted": False, "classifier_trained": False,
              "technically_ready_dense_exploratory_subset": ready_dense,
              "readiness_note": "Complete-case candidates are a transparent computational subset, not visual approval or proof of model performance. New priority overlays require visual audit; uncertain labels are separate. No imputer/scaler/selector fitted.",
              "pose_inference_seconds": sum(r["inference_seconds"] for r in summary["segments"]),
              "processing_seconds_by_segment_sum": sum(r["timing_seconds"] for r in summary["segments"])}
    report["missing_frame_feature_causes"] = [{"feature": name,
        "primary_causes": dict(sum((Counter(segment["features"][j]["primary_causes"]) for segment in missing_causes_by_segment), Counter()))}
        for j, name in enumerate(FEATURE_NAMES)]
    save_json(destination / "missing_feature_causes_by_segment.json", missing_causes_by_segment, exclusive=True)
    report["ineligible_base_feature_windows"] = {name: {
        "zero_valid_samples": int((windows["valid_count"][:, j] == 0).sum()),
        "nonzero_below_80_percent": int(((windows["valid_count"][:, j] > 0) & (windows["coverage"][:, j] < .8)).sum())}
        for j, name in enumerate(FEATURE_NAMES)}
    save_json(output / "dataset_report.json", report, exclusive=True)
    from src.reporting.processing_report import render_processing_report
    render_processing_report(root, output, report, summary, frames, windows, events_all)
    save_json(output / "output_manifest.json", {p.relative_to(output).as_posix(): {"size_bytes": p.stat().st_size, "sha256": digest(p)}
                                              for p in output.rglob("*") if p.is_file()}, exclusive=True)
    print(json.dumps({"segments": len(seen), "frames": report["frames"], "windows": report["window_count"], "subsets": report["subset_counts"]}, indent=2), flush=True)
    return report
