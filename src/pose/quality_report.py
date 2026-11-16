"""Gráficos e relatórios locais derivados; nenhuma extração nova ou correção de poses."""

from dataclasses import asdict
from datetime import datetime, UTC
from html import escape
from importlib.metadata import version
import json
import os
from pathlib import Path
from time import perf_counter
from urllib.parse import quote

import numpy as np

from src.pose.extraction import LANDMARK_NAMES, plan_segments, sha256, write_json
from src.pose.quality import JOINT_GROUPS, REASON_BITS, REVIEW_STATUSES, QualityPolicy, analyze_arrays, load_extracted_segment, validate_review
from scripts.review_alignment import project_path


def plot_segment(arrays, masks, motion, segment, output):
    # Backend sem janela. O cache de fontes vai para a nova pasta de derivados.
    os.environ.setdefault("MPLCONFIGDIR", str(Path(output).parent / "matplotlib_cache"))
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    plots = []
    seconds = (motion["time_ms"] - motion["time_ms"][0]) / 1000
    for group in JOINT_GROUPS[segment["exercise"]]:
        fig, axes = plt.subplots(6, 1, sharex=True, figsize=(12, 14), layout="constrained")
        fig.suptitle(f'{segment["id"]} — {group}\nFrames absolutos {arrays["frame_index"][0]}–{arrays["frame_index"][-1]}; valores brutos, sem correção')
        for side, color in (("left", "tab:blue"), ("right", "tab:orange")):
            j = LANDMARK_NAMES.index(f"{side}_{group}")
            lm = arrays["landmarks"][:, j]
            bad = ~masks["valid_landmark"][:, j]
            for axis, field in enumerate("XYZ"):
                axes[axis].plot(seconds, lm[:, axis], color=color, label=side)
                axes[axis].scatter(seconds[bad], lm[bad, axis], marker="x", color="crimson", s=16)
                axes[axis].set_ylabel(f"{field} normalizado")
            axes[3].plot(seconds, lm[:, 3], color=color, label=f"{side} visibility")
            axes[3].plot(seconds, lm[:, 4], color=color, linestyle=":", label=f"{side} presence")
            for ax, channel, thresholds, title in ((axes[4], "xy_speed", "thresholds_xy", "Velocidade XY\n(diagonais/s)"),
                                                   (axes[5], "z_speed", "thresholds_z", "|Velocidade Z|\n(unidades/s)")):
                values = motion[channel][:, j]
                ax.plot(seconds, values, color=color, label=side)
                ax.axhline(motion[thresholds][j]["threshold"], color=color, linestyle="--", alpha=.6, label=f"limiar {side}")
                flag = motion["candidate_jump_xy" if channel == "xy_speed" else "candidate_jump_z"][:, j]
                ax.scatter(seconds[flag], values[flag], color="crimson", marker="o", s=25)
                ax.set_ylabel(title)
        for ax in axes[:2]:
            ax.axhline(0, color="grey", linestyle=":", alpha=.4)
            ax.axhline(1, color="grey", linestyle=":", alpha=.4)
        axes[3].axhline(.5, color="grey", linestyle="--", label="referência 0,5")
        axes[3].set_ylabel("Score")
        axes[3].set_ylim(-.05, 1.05)
        axes[-1].set_xlabel("Tempo desde o primeiro frame do trecho (segundos)")
        for ax in axes:
            ax.grid(alpha=.2)
            ax.legend(loc="upper right", fontsize=7, ncol=2)
        fig.supxlabel("X vermelho: excluído pela máscara estática. Círculo vermelho: candidato temporal, não erro confirmado.", fontsize=9)
        name = f"{group}.png"
        try:
            fig.savefig(Path(output) / name, dpi=120)
        finally:
            plt.close(fig)
        plots.append(name)
    return plots


def render_report(report, destination):
    """HTML estático de auditoria, não interface de produto."""
    parts = ["<!doctype html><html lang='pt-BR'><meta charset='utf-8'><title>Qualidade das poses w16</title>",
             "<style>body{font:16px system-ui;max-width:1200px;margin:32px auto;padding:0 20px}img{width:100%;height:auto}table{border-collapse:collapse;font-size:13px}td,th{border:1px solid #ccc;padding:6px}section{margin-top:40px}.note{background:#fff2cc;padding:16px}a{overflow-wrap:anywhere}</style>",
             "<h1>MM-Fit w16 — qualidade das poses</h1>",
             "<p class='note'>Alertas e máscaras não certificam acerto nem erro. Revisão dos novos gráficos/política: pendente. A revisão visual anterior dos overlays está preservada separadamente. Não houve correção de coordenadas.</p>",
             "<p><a href='quality_report.json'>Estatísticas completas</a> · <a href='review_template.json'>Modelo para registrar revisão</a></p>",
             "<p>Máscara estática: pose presente, XYZ finitos, scores fornecidos em [0,1] e ≥0,5, X/Y em [0,1]. Cada ponto é avaliado separadamente.</p>",
             "<p>Alerta temporal por ponto/trecho: velocidade acima de max(piso, mediana + 6 × 1,4826 × MAD). Pisos: XY 1 diagonal/s; Z 2 unidades/s. Um movimento rápido pode ser real. Apenas a transição candidata fica fora da máscara conservadora para futuras derivadas temporais.</p>"]
    for s in report["segments"]:
        segment, q = s["segment"], s["quality"]
        sid = segment["id"]
        prior = s["prior_overlay_review"]
        parts += [f"<section><h2>{escape(sid)} — {escape(segment['exercise'])}</h2>",
                  f"<p>{q['frames_with_pose']}/{q['frames']} frames com pose; {q['valid_landmark_observations']}/{q['landmark_observations']} observações ponto/frame passam na máscara estática; {q['candidate_transitions']} alertas ponto/transição em {q['candidate_frame_transitions']} pares distintos de frames.</p>",
                  f"<p>Revisão anterior do overlay, informada pelo usuário: <strong>{escape(prior['assessment_pt'])}</strong>. {escape(prior['human_assessment'])}</p>",
                  "<table><tr><th>Ponto</th><th>Vis. mínima</th><th>Pres. mínima</th><th>Fora da imagem (frames)</th><th>Excluídos (frames)</th><th>Alertas XY/Z</th></tr>"]
        def number(value):
            return "ausente" if value is None else f"{value:.3f}"
        for name, joint in q["joints"].items():
            parts.append(f"<tr><td>{escape(name)}</td><td>{number(joint['visibility']['min'])}</td><td>{number(joint['presence']['min'])}</td><td>{joint['flags_frames']['outside_image']}</td><td>{q['frames']-joint['valid_landmark_frames']}</td><td>{joint['candidate_jump_xy_count']}/{joint['candidate_jump_z_count']}</td></tr>")
        parts.append("</table>")
        for name in s["plots"]:
            url = quote(f"{sid}/{name}")
            parts.append(f"<h3>{escape(Path(name).stem)}</h3><a href='{url}'><img loading='lazy' src='{url}' alt='Gráfico temporal {escape(sid)} {escape(name)}'></a>")
        if q["temporal_candidates"]:
            parts.append("<h3>Transições para revisão</h3><ul>")
            for event in q["temporal_candidates"]:
                parts.append(f"<li>{escape(event['landmark'])}: frames {event['from_frame']} → {event['to_frame']}, XY={event['xy_speed']:.3f} diagonais/s, |Z|={event['abs_z_speed']:.3f} unidades/s. Candidato; verificar vídeo.</li>")
            parts.append("</ul>")
        parts.append("</section>")
    parts.append("</html>")
    with Path(destination).open("x", encoding="utf-8") as stream:
        stream.write("\n".join(parts))


def run_quality(root, run_path, manifest_path, human_review_path, output_path):
    root = Path(root).resolve()
    output = project_path(root, output_path)
    processed = (root / "data/processed").resolve()
    if output == processed or not output.is_relative_to(processed) or output.exists():
        raise ValueError("Use pasta nova dentro de data/processed; não sobrescrever saídas.")
    run_path, manifest_path, human_review_path = [project_path(root, p) for p in (run_path, manifest_path, human_review_path)]
    if output.is_relative_to(run_path) or run_path.is_relative_to(output):
        raise ValueError("A auditoria deve ficar separada da execução de extração.")
    run_file = run_path / "run_metadata.json"
    run = json.loads(run_file.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    segments = plan_segments(manifest)
    if run["frames_processed"] != 360 or [s["segment"] for s in run["segments"]] != segments:
        raise ValueError("Execução não corresponde aos três trechos aprovados.")
    if run["input_sha256_before"].get(manifest_path.relative_to(root).as_posix()) != sha256(manifest_path):
        raise ValueError("Manifesto diverge da extração.")
    human = json.loads(human_review_path.read_text(encoding="utf-8"))
    if (human["decision_origin"]["type"] != "user_reported_visual_review_in_conversation"
        or human["source_execution"]["run_metadata_sha256"] != sha256(run_file)
        or human["source_execution"]["selection_manifest_sha256"] != sha256(manifest_path)):
        raise ValueError("Revisão humana anterior não corresponde à extração.")
    previous = {s["segment_id"]: s for s in human["segments"]}
    if len(human["segments"]) != 3 or set(previous) != {s["id"] for s in segments}:
        raise ValueError("Revisão anterior deve identificar os três segmentos exatos.")
    protected = set(p for p in (root / "data/raw").rglob("*") if p.is_file())
    for folder in (root / "data/processed/poses", root / "docs/manifests", root / "docs/reports", run_path):
        protected.update(p for p in folder.rglob("*") if p.is_file())
    protected.update((run_file, manifest_path, human_review_path))
    before = {p.relative_to(root).as_posix(): sha256(p) for p in sorted(protected)}
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "started.json", {"started_at_utc": datetime.now(UTC).isoformat(), "input_sha256": before})
    policy, results = QualityPolicy(), []
    started = perf_counter()
    for segment, source in zip(segments, run["segments"]):
        sid = segment["id"]
        source_dir = run_path / sid
        for name in ("landmarks.npz", "raw_results.jsonl", "overlay.mp4"):
            digest = sha256(source_dir / name)
            if digest != source["files"][name]["sha256"] or digest != previous[sid]["artifacts"][name]["sha256"]:
                raise ValueError("Artefato diverge da extração/revisão anterior.")
        if previous[sid]["video_frames"] != segment["video_frames"] or previous[sid]["exercise"] != segment["exercise"]:
            raise ValueError("Limites/classe divergem da revisão anterior.")
        arrays = load_extracted_segment(source_dir, segment)
        summary, masks, motion = analyze_arrays(arrays, manifest["sources"]["video"]["width"], manifest["sources"]["video"]["height"], policy)
        destination = output / sid
        destination.mkdir()
        with (destination / "masks.npz").open("xb") as stream:
            np.savez_compressed(stream, **masks)
        plots = plot_segment(arrays, masks, motion, segment, destination)
        results.append({"segment": segment, "quality": summary, "plots": plots,
                        "prior_overlay_review": previous[sid], "new_analysis_review_status": "pendente",
                        "files": {p.name: {"sha256": sha256(p), "size_bytes": p.stat().st_size} for p in destination.iterdir()}})
    after = {name: sha256(root / name) for name in before}
    if before != after:
        raise ValueError("Arquivo protegido mudou durante a auditoria.")
    report = {"schema_version": 1, "created_at_utc": datetime.now(UTC).isoformat(), "source_run": run_path.relative_to(root).as_posix(),
              "source_run_metadata_sha256": sha256(run_file), "prior_human_review_path": human_review_path.relative_to(root).as_posix(),
              "prior_human_review_sha256": sha256(human_review_path), "policy": asdict(policy), "reason_bits": REASON_BITS,
              "candidate_interpretation": "Motion alerts are review candidates, not confirmed errors. No point approval from scores.",
              "input_sha256_before": before, "input_sha256_after": after, "protected_inputs_unchanged": True,
              "segments": results, "new_analysis_review_status": "pendente", "elapsed_seconds": perf_counter() - started,
              "versions": {p: version(p) for p in ("numpy", "matplotlib", "pytest")},
              "code_sha256": {p: sha256(root / p) for p in ("src/pose/quality.py", "src/pose/quality_report.py", "scripts/analyze_pose_quality.py")}}
    report_path = output / "quality_report.json"
    write_json(report_path, report)
    template = {"schema_version": 1, "quality_report_sha256": sha256(report_path),
                "scope": "new_quality_analysis_and_masking_policy; prior overlay decisions remain separate",
                "allowed_statuses": REVIEW_STATUSES,
                "instructions": "Copiar para novo arquivo, preencher status/revisor/justificativa/data com fuso após decisão humana explícita. Não sobrescrever o histórico.",
                "segments": [{"segment_id": s["id"], "status": "pendente", "reviewer": None, "reason": None,
                              "recorded_at": None, "decision_origin": None} for s in segments]}
    validate_review(template, report, sha256(report_path))
    write_json(output / "review_template.json", template)
    render_report(report, output / "report.html")
    return report
