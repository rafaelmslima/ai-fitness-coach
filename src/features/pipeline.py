"""Validação das fontes, tabelas e figuras de atributos; sem classificador ou vídeo novo."""

import csv
from dataclasses import asdict
from datetime import datetime, UTC
from html import escape
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from time import perf_counter

import numpy as np

from src.features.extraction import FEATURE_NAMES, GeometryPolicy, aggregate_windows, compute_frame_features, feature_schema, validate_window_parameters
from src.pose.extraction import plan_segments, sha256, write_json
from src.pose.quality import finite_stats, load_extracted_segment, validate_review
from scripts.review_alignment import project_path, validate_sources


EXAMINED = {"w16-row001": "hip.png", "w16-row024": "elbow.png", "w16-row031": "wrist.png"}


def validate_masks(arrays, masks):
    n = len(arrays["frame_index"])
    required = {"frame_index", "timestamp_ms", "reason_bits", "valid_landmark", "valid_world_coordinates", "observed_pair",
                "candidate_jump_xy", "candidate_jump_z", "valid_temporal_pair_xy", "valid_temporal_pair"}
    if not required <= masks.keys() or any(a.dtype.hasobject for a in masks.values()):
        raise ValueError("Esquema de máscaras incompleto/inválido.")
    for key in ("frame_index", "timestamp_ms"):
        if masks[key].dtype.kind not in "iu" or not np.array_equal(masks[key], arrays[key]):
            raise ValueError("Máscaras não correspondem aos frames/timestamps da extração.")
    for key in required - {"frame_index", "timestamp_ms", "reason_bits"}:
        if masks[key].shape != (n, 33) or masks[key].dtype != np.bool_:
            raise ValueError(f"Máscara booleana inválida: {key}.")
    if masks["reason_bits"].shape != (n, 33) or masks["reason_bits"].dtype.kind != "u":
        raise ValueError("Motivos da máscara inválidos.")
    if not np.array_equal(masks["valid_landmark"], masks["reason_bits"] == 0):
        raise ValueError("Máscara estática diverge de seus motivos.")
    pair = np.zeros((n, 33), dtype=bool)
    pair[1:] = masks["valid_landmark"][1:] & masks["valid_landmark"][:-1]
    pair &= masks["observed_pair"] & ~masks["candidate_jump_xy"]
    if not np.array_equal(pair, masks["valid_temporal_pair_xy"]):
        raise ValueError("Máscara temporal XY inconsistente.")


def validate_partial_review(review, quality, quality_sha256):
    validate_review(review, quality, quality_sha256)
    authorization = review.get("exploratory_authorization", {})
    if authorization.get("authorized") is not True or authorization.get("decision_origin") != "explicit_human_review":
        raise ValueError("Autorização exploratória explícita ausente.")
    if review.get("policy_approval_status") != "pendente" or review.get("numerical_landmark_accuracy_validated") is not False:
        raise ValueError("Esta revisão é parcial e não valida precisão numérica/política integral.")
    entries = {e["segment_id"]: e for e in review["segments"]}
    for s in quality["segments"]:
        sid = s["segment"]["id"]
        e = entries[sid]
        if e["status"] != "pendente" or e.get("limited_review", {}).get("examined_plot") != f"{sid}/{EXAMINED[sid]}":
            raise ValueError("Escopo da revisão parcial divergente.")
        if set(e.get("unreviewed_plots", [])) != {f"{sid}/{p}" for p in s["plots"] if p != EXAMINED[sid]}:
            raise ValueError("Os sete gráficos restantes devem continuar não revisados individualmente.")


def validate_inputs(root, quality_path, manifest_path, review_path, participant_path):
    quality = json.loads(quality_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    segments = plan_segments(manifest)
    source_validation = validate_sources(manifest, root)
    if [s["segment"] for s in quality["segments"]] != segments:
        raise ValueError("A qualidade deve cobrir exatamente os três segmentos aprovados.")
    if quality["input_sha256_before"].get(manifest_path.relative_to(root).as_posix()) != sha256(manifest_path):
        raise ValueError("Manifesto diverge do relatório de qualidade.")
    review = json.loads(review_path.read_text(encoding="utf-8"))
    validate_partial_review(review, quality, sha256(quality_path))
    participant = json.loads(participant_path.read_text(encoding="utf-8"))
    if participant.get("session") != "w16" or type(participant.get("participant_id")) is not int or participant["participant_id"] != 5:
        raise ValueError("Associação oficial w16/participante 5 não corresponde à proveniência.")
    if participant.get("source_sha256") != "0cdfcc877803d202478ca11ac61c7915088d07b0ba60bffe45c4dd1a5ea73cf7":
        raise ValueError("Proveniência do participante diverge do notebook verificado.")
    run_path = project_path(root, quality["source_run"])
    run_file = run_path / "run_metadata.json"
    if sha256(run_file) != quality["source_run_metadata_sha256"]:
        raise ValueError("Relatório da extração divergente.")
    run = json.loads(run_file.read_text(encoding="utf-8"))
    sources = []
    for segment, q, original in zip(segments, quality["segments"], run["segments"]):
        sid = segment["id"]
        if original["segment"] != segment:
            raise ValueError("Trechos da extração divergentes.")
        for name in ("landmarks.npz", "raw_results.jsonl"):
            if sha256(run_path / sid / name) != original["files"][name]["sha256"]:
                raise ValueError("Dados brutos divergentes.")
        for name, receipt in q["files"].items():
            if sha256(quality_path.parent / sid / name) != receipt["sha256"]:
                raise ValueError("Máscara/gráfico difere da qualidade revisada.")
        arrays = load_extracted_segment(run_path / sid, segment)
        with np.load(quality_path.parent / sid / "masks.npz", allow_pickle=False) as z:
            masks = dict(z)
        validate_masks(arrays, masks)
        time = arrays["timestamp_msec_raw"] if q["quality"]["time_source"] == "opencv_pts" else arrays["timestamp_ms"].astype(float)
        sources.append({"segment": segment, "arrays": arrays, "masks": masks, "time_msec": time,
                        "time_source": q["quality"]["time_source"]})
    return manifest, quality, participant, sources, source_validation


def write_table(path, arrays, feature_names, window=False):
    metadata_keys = ("participant_id", "session", "segment_id", "exercise", "source_csv_record")
    metadata_keys += (("frame_start", "frame_end", "timestamp_start_msec", "timestamp_end_msec", "frame_count") if window else ("frame_index", "timestamp_msec", "timestamp_ms"))
    headers = [*metadata_keys, *feature_names, *[f"{name}__valid" for name in feature_names]]
    if window:
        headers += [f"{name}__coverage" for name in FEATURE_NAMES] + [f"{name}__valid_count" for name in FEATURE_NAMES]
    with Path(path).open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        for i in range(len(arrays["values"])):
            row = [arrays[key][i].item() for key in metadata_keys]
            row += [float(v) if np.isfinite(v) else "NaN" for v in arrays["values"][i]]
            row += [int(v) for v in arrays["valid"][i]]
            if window:
                row += arrays["coverage"][i].tolist() + arrays["valid_count"][i].tolist()
            writer.writerow(row)


def plot_comparison(results, output):
    os.environ.setdefault("MPLCONFIGDIR", str(Path(output) / "matplotlib_cache"))
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    plots = []
    specs = [("knee_angles.png", (0, 1), "Ângulos dos joelhos", "graus"),
             ("elbow_angles.png", (2, 3), "Ângulos dos cotovelos", "graus"),
             ("shoulder_angles.png", (4, 5), "Ângulos dos ombros", "graus"),
             ("ankle_distance.png", (6,), "Distância entre tornozelos", "comprimentos de tronco de referência")]
    for filename, columns, title, unit in specs:
        fig, axes = plt.subplots(3, 1, figsize=(11, 9), sharex=True, sharey=True, layout="constrained")
        fig.suptitle(f"{title} — XY corrigido para 1280×720")
        for ax, item in zip(axes, results):
            seconds = (item["time_msec"] - item["time_msec"][0]) / 1000
            for j in columns:
                ax.plot(seconds, item["values"][:, j], label=FEATURE_NAMES[j])
            ax.set_title(f'{item["segment"]["exercise"]} — {item["segment"]["id"]}', fontsize=10)
            ax.set_ylabel(unit)
            if unit == "graus": ax.set_ylim(0, 185)
            ax.grid(alpha=.25)
            ax.legend(fontsize=8)
        axes[-1].set_xlabel("Tempo relativo ao primeiro frame (s); NaN interrompe a curva")
        try: fig.savefig(Path(output) / filename, dpi=120)
        finally: plt.close(fig)
        plots.append(filename)
    fig, axes = plt.subplots(3, 2, figsize=(12, 9), sharex=True, sharey="col", layout="constrained")
    fig.suptitle("Quadril: deslocamento entre frames e velocidade; positivo para baixo")
    for row, item in enumerate(results):
        seconds = (item["time_msec"] - item["time_msec"][0]) / 1000
        for col, j, unit in ((0, 7, "troncos / passo de frame"), (1, 8, "troncos / s")):
            axes[row, col].plot(seconds, item["values"][:, j])
            axes[row, col].set_title(item["segment"]["exercise"])
            axes[row, col].set_ylabel(unit)
            axes[row, col].grid(alpha=.25)
    for ax in axes[-1]: ax.set_xlabel("Tempo relativo (s)")
    try: fig.savefig(Path(output) / "hip_motion.png", dpi=120)
    finally: plt.close(fig)
    return plots + ["hip_motion.png"]


def write_html(report, output):
    parts = ["<!doctype html><html lang='pt-BR'><meta charset='utf-8'><title>Atributos exploratórios w16</title>",
             "<style>body{font:16px system-ui;max-width:1150px;margin:32px auto;padding:0 20px}img{width:100%;height:auto}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:6px}.note{background:#fff2cc;padding:15px}</style>",
             "<h1>Atributos XY — exploração w16</h1>",
             "<p class='note'>Um participante, três trechos parciais. Comparação descritiva, sem classificação, contagem ou validação de precisão. Nenhuma aprovação integral da política foi atribuída.</p>",
             "<p>Nove atributos por frame; 36 agregados por janela. Metadados de classe/identidade ficam fora dos valores preditivos. <a href='frame_features.csv'>Tabela por frame</a> · <a href='window_features.csv'>Tabela por janela</a> · <a href='features_metadata.json'>Proveniência e esquema</a></p>",
             "<table><tr><th>Atributo</th><th>Agachamento: faixa / cobertura</th><th>Rosca: faixa / cobertura</th><th>Polichinelo: faixa / cobertura</th></tr>"]
    for name in FEATURE_NAMES:
        cells = []
        for s in report["segments"]:
            q = s["features"][name]
            text = "ausente" if not q["count"] else f"{q['min']:.3f}–{q['max']:.3f} / {q['coverage']:.1%}"
            cells.append(f"<td>{text}</td>")
        parts.append(f"<tr><td>{escape(name)}</td>{''.join(cells)}</tr>")
    parts.append("</table><p>Ângulos em graus; distâncias/deslocamentos em troncos de referência; velocidade em troncos/s. Cobertura não certifica precisão.</p>")
    for plot in report["plots"]:
        parts.append(f"<h2>{escape(plot)}</h2><a href='{plot}'><img src='{plot}' alt='{escape(plot)}'></a>")
    with (Path(output) / "report.html").open("x", encoding="utf-8") as stream:
        stream.write("\n".join(parts) + "</html>")


def run_features(root, quality_path, manifest_path, review_path, participant_path, output_path,
                 window_frames=30, stride_frames=None, min_coverage=.8):
    root = Path(root).resolve()
    output = project_path(root, output_path)
    feature_root = (root / "data/processed/features").resolve()
    if output == feature_root or not output.is_relative_to(feature_root) or output.exists():
        raise ValueError("Use pasta NOVA dentro de data/processed/features; não sobrescrever dados.")
    quality_path, manifest_path, review_path, participant_path = [project_path(root, p) for p in (quality_path, manifest_path, review_path, participant_path)]
    # Falha em configurações inválidas antes de ler os dados reais/escrever saídas.
    validate_window_parameters(window_frames, stride_frames, min_coverage)
    manifest, quality, participant, sources, source_validation = validate_inputs(root, quality_path, manifest_path, review_path, participant_path)
    protected = {p for folder in (root / "data/raw", root / "data/processed", root / "docs/manifests", root / "docs/reports") for p in folder.rglob("*") if p.is_file()}
    protected.update((quality_path, manifest_path, review_path, participant_path))
    before = {p.relative_to(root).as_posix(): sha256(p) for p in sorted(protected)}
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "started.json", {"started_at_utc": datetime.now(UTC).isoformat(), "input_sha256": before})
    started = perf_counter()
    results, summaries, frame_tables, window_tables = [], [], [], []
    policy = GeometryPolicy()
    records = {e["id"]: e["source_csv_record"] for e in manifest["entries"]}
    for source in sources:
        s, a, m, time = source["segment"], source["arrays"], source["masks"], source["time_msec"]
        computed = compute_frame_features(a["landmarks"][..., :2], m["valid_landmark"], m["valid_temporal_pair_xy"],
                                          a["frame_index"], time, manifest["sources"]["video"]["width"], manifest["sources"]["video"]["height"], policy)
        windows = aggregate_windows(computed["values"], computed["valid"], a["frame_index"], time, window_frames, stride_frames, min_coverage)
        results.append({**computed, "segment": s, "time_msec": time})
        def identities(n):
            return {"participant_id": np.full(n, participant["participant_id"], dtype=np.int64),
                    "session": np.full(n, s["session"]), "segment_id": np.full(n, s["id"]),
                    "exercise": np.full(n, s["exercise"]), "source_csv_record": np.full(n, records[s["id"]], dtype=np.int64)}
        frame_tables.append({**identities(len(time)), "frame_index": a["frame_index"], "timestamp_msec": time,
                             "timestamp_ms": a["timestamp_ms"], "values": computed["values"], "valid": computed["valid"]})
        rows = windows["rows"]
        table = identities(len(rows))
        for key in ("frame_start", "frame_end", "frame_count", "timestamp_start_msec", "timestamp_end_msec"):
            table[key] = np.asarray([r[key] for r in rows], dtype=float if "timestamp" in key else np.int64)
        for key, columns, dtype in (("values", 36, float), ("valid", 36, bool), ("valid_count", 9, np.int64), ("coverage", 9, float)):
            table[key] = np.asarray([r[key] for r in rows], dtype=dtype).reshape(len(rows), columns)
        window_tables.append(table)
        summaries.append({"segment": s, "participant_id": participant["participant_id"], "time_source": source["time_source"],
                          "normalization": computed["normalization"], "window_count": len(rows),
                          "uncovered_frames": windows["uncovered_frames"], "selection_is_complete_series": False, "repetitions": None,
                          "features": {name: {**finite_stats(computed["values"][:, j]), "coverage": float(computed["valid"][:, j].mean())} for j, name in enumerate(FEATURE_NAMES)}})
    frames = {k: np.concatenate([t[k] for t in frame_tables]) for k in frame_tables[0]}
    windows_out = {k: np.concatenate([t[k] for t in window_tables]) for k in window_tables[0]}
    frames["feature_names"] = np.asarray(FEATURE_NAMES)
    windows_out["feature_names"] = np.asarray(windows["feature_names"])
    for name, table in (("frame_features", frames), ("window_features", windows_out)):
        with (output / f"{name}.npz").open("xb") as stream: np.savez_compressed(stream, **table)
        write_table(output / f"{name}.csv", table, table["feature_names"].tolist(), window=name == "window_features")
    plots = plot_comparison(results, output)
    after = {name: sha256(root / name) for name in before}
    if before != after:
        raise ValueError("Arquivo protegido mudou; resultados não validados.")
    report = {"schema_version": 1, "created_at_utc": datetime.now(UTC).isoformat(), "source_validation": source_validation,
              "quality_report_path": quality_path.relative_to(root).as_posix(), "quality_report_sha256": sha256(quality_path),
              "partial_human_review_path": review_path.relative_to(root).as_posix(), "partial_human_review_sha256": sha256(review_path),
              "participant_provenance": participant, "geometry_policy": asdict(policy), "feature_schema": feature_schema(),
              "normalization_note": "Geometric causal body reference per segment; no statistical scaler fitted; reference fixed after first valid frame.",
              "predictive_input_excludes": ["participant_id", "session", "segment_id", "exercise", "source_csv_record", "frame_index", "timestamps"],
              "window_policy": {k: windows[k] for k in ("window_frames", "stride_frames", "min_coverage", "overlapping", "aggregation_names")},
              "window_policy_note": "Full windows within each segment/contiguous run only; ddof=0; overlap does not imply independent examples.",
              "segments": summaries, "frame_count": len(frames["values"]), "window_count": len(windows_out["values"]), "plots": plots,
              "new_feature_review_status": "pendente", "full_quality_policy_review_status": "pendente",
              "protected_inputs_unchanged": True, "input_sha256_before": before, "input_sha256_after": after,
              "elapsed_seconds": perf_counter() - started, "python": platform.python_version(),
              "versions": {p: version(p) for p in ("numpy", "matplotlib", "pytest")},
              "code_sha256": {p: sha256(root / p) for p in ("src/features/geometry.py", "src/features/extraction.py", "src/features/pipeline.py", "scripts/build_features.py")}}
    write_json(output / "features_metadata.json", report)
    write_html(report, output)
    write_json(output / "output_manifest.json", {p.name: {"size_bytes": p.stat().st_size, "sha256": sha256(p)} for p in output.iterdir() if p.is_file()})
    return report
