"""Reúso de features MM-Fit de desenvolvimento/validação, sem ler o teste reservado."""

from dataclasses import asdict
from pathlib import Path
import os

import numpy as np

from src.counting.counter import CounterConfig, count_repetitions, temporal_feature_mask
from src.counting.references import evaluate_counts
from src.data.acquisition import digest, save_json, utcnow
from src.data.processing_run import read_json, read_npz
from src.features.extraction import FEATURE_NAMES

INVENTORY = Path("data/processed/supervised_preparation/stage4_3_2/v1/dataset/segment_inventory.json")
FROZEN = Path("docs/experiments/stage5_1_v1.json")
OUTPUT = Path("data/processed/counting/stage5_3/v1")
SAMPLES = ("w05-row001", "w16-row001", "w12-row001", "w05-row022", "w16-row024", "w12-row022",
           "w05-row028", "w16-row031", "w17-row033")


def load_development(root):
    frozen = read_json(root / FROZEN)
    if digest(root / FROZEN) != "40079661ac14ff48fca69a3aa8883e06d59f7618fc46042109d65517eb44a899":
        raise ValueError("Divisão congelada alterada.")
    groups = {int(p): group for group in ("train", "validation", "test") for p in frozen["splits"][group]["participants"]}
    entries = read_json(root / INVENTORY)
    result = []
    for item in entries:
        group = groups[item["participant_id"]]
        if group == "test":
            continue  # Não ler features/poses dos participantes 4, 7 e 9.
        result_path = root / item["source_result_path"]
        receipt = read_json(result_path)
        folder = result_path.parent
        relative = "features/frame_features.npz"
        if digest(folder / relative) != receipt["files"][relative]["sha256"]:
            raise ValueError("Features de origem divergentes do recibo.")
        data = read_npz(folder / relative)
        if tuple(data["feature_names"]) != FEATURE_NAMES or not np.all(data["participant_id"] == item["participant_id"]):
            raise ValueError("Esquema ou pessoa divergentes.")
        for key, expected in (("exercise", item["exercise"]), ("segment_id", item["segment_id"]), ("session", item["session"])):
            if not np.all(data[key] == expected):
                raise ValueError("Identidade/exercício divergente do inventário.")
        interval = receipt["segment"]["video_frames"]
        if not np.array_equal(data["frame_index"], np.arange(interval["start"], interval["end"] + 1)):
            raise ValueError("Frames divergentes da seleção revisada.")
        result.append((item, group, receipt, data, folder))
    return result


def plot_counter(result, data, output):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    d, config = result.diagnostics, result.config
    t = (d["timestamp_msec"] - d["timestamp_msec"][0]) / 1000
    cols = d["summary"]["required_feature_indices"]
    fig, axes = plt.subplots(4, 1, figsize=(12, 10), sharex=True, layout="constrained")
    angle_cols = [j for j in cols if j != 6]
    for j in angle_cols:
        k = cols.index(j)
        axes[0].plot(t, data["values"][:, j], alpha=.3, label=f"bruto {FEATURE_NAMES[j]}")
        axes[0].plot(t, d["smoothed_signals"][:, k], label=f"mediana {FEATURE_NAMES[j]}")
    if result.exercise == "squats":
        limits = (config["squat_bottom_deg"], config["squat_top_deg"])
        axes[1].plot(t, data["values"][:, 7], label="deslocamento do quadril (complementar; não decide o ciclo)")
        axes[1].set_ylabel("Troncos / frame")
    elif result.exercise == "bicep_curls":
        limits = (config["curl_flexed_deg"], config["curl_extended_deg"])
        axes[1].plot(t, data["values"][:, 2] - data["values"][:, 3], label="esquerdo - direito (diagnóstico bilateral)")
        axes[1].set_ylabel("Graus")
    else:
        limits = (config["jack_closed_shoulder_deg"], config["jack_open_shoulder_deg"])
        axes[1].plot(t, data["values"][:, 6], label="distância entre tornozelos / tronco")
        for threshold in (config["jack_closed_ankles_body"], config["jack_open_ankles_body"]):
            axes[1].axhline(threshold, color="gray", ls="--")
        axes[1].set_ylabel("Troncos")
    for threshold in limits:
        axes[0].axhline(threshold, color="gray", ls="--")
    mapping = {"unarmed": 0, "baseline": 1, "outbound": 2, "target": 3, "returning": 4}
    axes[2].step(t, [mapping[s] for s in d["state"]], where="post", label="estado")
    axes[2].set_yticks(list(mapping.values()), list(mapping), fontsize=8)
    axes[3].step(t, d["observed_count"], where="post", label="eventos algorítmicos nas regiões observadas; não são gabarito")
    axes[3].set_ylabel("Ciclos observados")
    for i in np.flatnonzero(~d["required_valid"] | d["reset"]):
        for ax in axes:
            ax.axvspan(t[i], t[i] + 1 / 30, color="red", alpha=.12)
    for event in result.events:
        x = (event["completion_timestamp_msec"] - d["timestamp_msec"][0]) / 1000
        for ax in axes:
            ax.axvline(x, color="green", alpha=.6)
    for ax in axes:
        ax.grid(alpha=.2); ax.legend(fontsize=7)
    axes[0].set_ylabel("Graus XY")
    axes[-1].set_xlabel("Segundos desde o início do recorte")
    fig.suptitle(f"{result.exercise}: {result.status}; repetitions={result.repetitions}; observados={result.observed_complete_cycles}\nSem contagem humana de referência; linhas verdes são eventos algorítmicos")
    fig.savefig(output, dpi=120)
    plt.close(fig)


def run_audit(root, output_path=OUTPUT):
    root = Path(root).resolve()
    out = (root / output_path).resolve()
    if not out.is_relative_to(root / "data/processed") or out == root / "data/processed":
        raise ValueError("Use uma pasta própria dentro de data/processed.")
    if out.exists():
        raise FileExistsError("Pasta já existe; preservar a execução anterior.")
    entries = load_development(root)
    config = CounterConfig()
    out.mkdir(parents=True)
    os.environ.setdefault("MPLCONFIGDIR", str(out / "matplotlib_cache"))
    # Parâmetros e evidência congelados antes de executar os contadores na validação.
    distributions = {}
    training_sources = []
    for exercise in ("squats", "bicep_curls", "jumping_jacks"):
        arrays = [data["values"] for item, group, _, data, _ in entries if group == "train" and item["exercise"] == exercise]
        combined = np.concatenate(arrays)
        distributions[exercise] = {name: {"count": int(np.isfinite(combined[:, j]).sum()),
            "p10_p25_p50_p75_p90": np.percentile(combined[np.isfinite(combined[:, j]), j], [10,25,50,75,90]).tolist()}
            for j, name in enumerate(FEATURE_NAMES)}
    for item, group, _, _, folder in entries:
        if group == "train":
            training_sources.append({"segment_id": item["segment_id"], "participant_id": item["participant_id"],
                "path": (folder / "features/frame_features.npz").relative_to(root).as_posix(),
                "sha256": digest(folder / "features/frame_features.npz")})
    save_json(out / "parameters_frozen.json", {"frozen_at_utc": utcnow(), "config": asdict(config),
        "selection_participants": [0,1,2,5,8], "validation_participants": [3,6], "excluded_test_participants": [4,7,9],
        "training_distributions": distributions, "training_sources": training_sources,
        "temporal_parameters": "initial conservative engineering heuristics, not fitted to counting ground truth or test participants",
        "reference_counts_available": False, "original_series_repetitions_used": False}, exclusive=True)
    predictions, template_entries = {}, []
    records = []
    all_inputs = {}
    for item, group, receipt, data, folder in entries:
        sid = item["segment_id"]
        masks_path = folder / "quality/masks.npz"
        if digest(masks_path) != receipt["files"]["quality/masks.npz"]["sha256"]:
            raise ValueError("Máscara de origem alterada.")
        masks = read_npz(masks_path)
        if not np.array_equal(masks["frame_index"], data["frame_index"]) or not np.array_equal(masks["timestamp_ms"], data["timestamp_ms"]):
            raise ValueError("Máscara não corresponde à tabela de features.")
        result = count_repetitions(item["exercise"], data["values"], data["timestamp_msec"], data["valid"],
            feature_names=data["feature_names"], frame_index=data["frame_index"],
            temporal_valid=temporal_feature_mask(masks["valid_temporal_pair_xy"]), config=config)
        record = {"segment_id": sid, "participant_id": item["participant_id"], "split": group, **result.to_dict()}
        records.append(record); predictions[sid] = record
        all_inputs[(folder / "features/frame_features.npz").relative_to(root).as_posix()] = digest(folder / "features/frame_features.npz")
        all_inputs[masks_path.relative_to(root).as_posix()] = digest(masks_path)
        if sid not in SAMPLES:
            continue
        destination = out / sid
        destination.mkdir()
        with (destination / "diagnostics.npz").open("xb") as stream:
            np.savez_compressed(stream, **{k: v for k, v in result.diagnostics.items() if k != "summary"})
        save_json(destination / "count.json", record, exclusive=True)
        plot_counter(result, data, destination / "diagnostic.png")
        source_path = folder / "features/frame_features.npz"
        template_entries.append({"segment_id": sid, "exercise": item["exercise"], "participant_id": item["participant_id"], "split": group,
            "video_frames": {"start": int(data["frame_index"][0]), "end": int(data["frame_index"][-1])},
            "feature_npz_sha256": digest(source_path), "preview_path": receipt["preview_path"],
            "status": "pendente", "reference_complete_cycles": None,
            "count_scope": "complete_cycles_wholly_inside_exact_clip", "reviewer": None,
            "recorded_at": None, "reason": None, "decision_origin": None})
    save_json(out / "counts_development.json", records, exclusive=True)
    template = {"schema_version": 1, "scope": "human reference for exact partial clips, not complete CSV series",
                "config_sha256": digest(out / "parameters_frozen.json"), "segments": template_entries}
    save_json(out / "review_template.json", template, exclusive=True)
    report = {"processed_segments": len(records), "processed_frames_from_existing_features": sum(r["diagnostics"]["frames"] for r in records),
        "pose_inference_calls": 0, "classifier_inference_calls": 0, "test_participants_processed": [],
        "conclusive_segments": sum(r["status"] == "ok" for r in records),
        "inconclusive_segments": sum(r["status"] != "ok" for r in records),
        "human_reference_clips": 0, "metrics": evaluate_counts(predictions, template_entries),
        "assessment_type": "isolated counter using approved exercise labels; not RF-integrated performance",
        "source_files_sha256": all_inputs}
    save_json(out / "audit_report.json", report, exclusive=True)
    from src.counting.review_report import render_review
    render_review(root, out, template, records)
    return report
