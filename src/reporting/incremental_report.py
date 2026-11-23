"""Auditoria curta dos novos overlays, gráficos e comparação sem treinamento."""

from html import escape
import os
from pathlib import Path
from urllib.parse import quote

import numpy as np

from src.data.acquisition import digest, save_json
from src.data.processing_run import read_json, read_npz
from src.pose.extraction import LANDMARK_NAMES
from src.pose.quality import analyze_arrays
from src.features.extraction import FEATURE_NAMES


def wrist_audit(arrays, masks, motion):
    rows = []
    for j in (15, 16):
        lm = arrays["landmarks"][:, j]
        outside = np.isfinite(lm[:, :2]).all(axis=1) & ((lm[:, :2] < 0).any(axis=1) | (lm[:, :2] > 1).any(axis=1))
        low_visibility = np.isfinite(lm[:, 3]) & (lm[:, 3] < .5)
        low_presence = np.isfinite(lm[:, 4]) & (lm[:, 4] < .5)
        missing_score = ~np.isfinite(lm[:, 3:5]).all(axis=1)
        alert = motion["candidate_jump_xy"][:, j]
        problems = outside | low_visibility | low_presence | missing_score | alert
        rows.append({"joint": LANDMARK_NAMES[j], "frames": len(lm), "outside_image_estimated": int(outside.sum()),
            "low_visibility": int(low_visibility.sum()), "low_presence": int(low_presence.sum()), "missing_score": int(missing_score.sum()),
            "valid_static": int(masks["valid_landmark"][:, j].sum()), "candidate_xy_transitions": int(alert.sum()),
            "candidate_z_transitions": int(motion["candidate_jump_z"][:, j].sum()),
            "outside_frames": arrays["frame_index"][outside].tolist(),
            "xy_alert_frames": arrays["frame_index"][alert].tolist(),
            "problem_examples": arrays["frame_index"][problems][:8].tolist(),
            "tracking_error_confirmed": False, "human_overlay_review": "pending_human"})
    return rows


def render_incremental(root, output_path):
    root = Path(root).resolve()
    output = root / output_path
    if (output / "review.html").exists():
        raise FileExistsError("Auditoria já existe; preservar esta versão.")
    report, summary = read_json(output / "dataset_report.json"), read_json(output / "processing_summary.json")
    os.environ.setdefault("MPLCONFIGDIR", str(output / "matplotlib_cache"))
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    plots = output / "plots"
    plots.mkdir()
    audits = []
    for result in summary["segments"]:
        sid = result["segment"]["id"]
        arrays = read_npz(root / result["pose_path"] / "landmarks.npz")
        masks = read_npz(output / "segments" / sid / "quality/masks.npz")
        quality, computed_masks, motion = analyze_arrays(arrays, 1280, 720)
        if any(not np.array_equal(value, masks[key], equal_nan=True) for key, value in computed_masks.items()):
            raise ValueError("Máscaras novas divergem da política herdada.")
        wrists = wrist_audit(arrays, masks, motion)
        audits.append({"segment_id": sid, "exercise": result["segment"]["exercise"], "wrists": wrists,
            "all_joint_xy_alerts": quality["candidate_xy"], "all_joint_z_alerts": quality["candidate_z"],
            "static_invalid_observations": int((~masks["valid_landmark"]).sum()),
            "human_review_status": "pending_human", "tracking_error_confirmed": False})
        if result["segment"]["exercise"] != "jumping_jacks":
            continue
        t = (arrays["timestamp_ms"] - arrays["timestamp_ms"][0]) / 1000
        fig, axes = plt.subplots(4, 1, figsize=(11, 9), sharex=True, layout="constrained")
        for j, side in ((15, "esquerdo"), (16, "direito")):
            axes[0].plot(t, arrays["landmarks"][:, j, 1], label=f"Y punho {side}")
            axes[1].plot(t, arrays["landmarks"][:, j, 3], label=f"visibilidade {side}")
            axes[1].plot(t, arrays["landmarks"][:, j, 4], ls="--", label=f"presença {side}")
            axes[2].step(t, masks["valid_landmark"][:, j].astype(int), where="mid", label=f"válido {side}")
            axes[3].plot(t, motion["xy_speed"][:, j], label=f"velocidade XY {side}")
            alert = motion["candidate_jump_xy"][:, j]
            axes[3].scatter(t[alert], motion["xy_speed"][alert, j], marker="x", label=f"alerta {side}")
        axes[0].axhline(0, color="gray", ls="--", label="borda superior Y=0")
        axes[0].axhline(1, color="gray", ls=":", label="borda inferior Y=1")
        axes[1].axhline(.5, color="gray", ls=":")
        for ax in axes:
            ax.grid(alpha=.2); ax.legend(fontsize=8)
        axes[0].set_ylabel("Y normalizado")
        axes[1].set_ylabel("Score")
        axes[2].set_ylabel("Máscara estática")
        axes[3].set_ylabel("Diagonais/s")
        axes[-1].set_xlabel("Segundos desde o início do trecho")
        fig.suptitle(f"{sid}: coordenadas estimadas e confiança; alertas não confirmam erro de rastreamento")
        fig.savefig(plots / f"{sid}_wrists.png", dpi=120)
        plt.close(fig)
    save_json(output / "new_pose_audit.json", {"segments": audits, "human_approvals": 0,
        "interpretation": "Outside-image coordinates, low estimated scores and temporal alerts are separate indicators; no tracking error is automatically confirmed."}, exclusive=True)
    groups = ("train", "validation", "test")
    matrix = np.array([[report["frame_feature_coverage"][g][name] for name in FEATURE_NAMES] for g in groups])
    fig, ax = plt.subplots(figsize=(13, 4), layout="constrained")
    heat = ax.imshow(matrix, vmin=0, vmax=1, cmap="YlGn", aspect="auto")
    ax.set_xticks(np.arange(9), FEATURE_NAMES, rotation=35, ha="right", fontsize=8)
    ax.set_yticks(np.arange(3), ("Treino", "Validação proposta", "Teste proposto"))
    for i in range(3):
        for j in range(9):
            ax.text(j, i, f"{100 * matrix[i,j]:.1f}%", ha="center", va="center", fontsize=8)
    ax.set_title("Cobertura válida por frame: não mede precisão nem desempenho")
    fig.colorbar(heat, ax=ax)
    fig.savefig(plots / "feature_coverage.png", dpi=130); plt.close(fig)
    fig, ax = plt.subplots(figsize=(11, 4), layout="constrained")
    labels, before, after = [], [], []
    for group in groups:
        for cls in ("squats", "bicep_curls", "jumping_jacks"):
            labels.append(f"{group}\n{cls}")
            before.append(report["before_by_split_class"]["candidates_complete_case"][group][cls])
            after.append(report["coverage_by_split_class"]["candidates_complete_case"][group][cls])
    x = np.arange(9)
    ax.bar(x-.2, before, .4, label="Antes, após revisão anterior")
    ax.bar(x+.2, after, .4, label="Depois, candidato numérico; overlays novos pendentes")
    ax.set_xticks(x, labels, fontsize=8); ax.set_ylabel("Janelas completas candidatas"); ax.legend(fontsize=8)
    fig.savefig(plots / "before_after.png", dpi=130); plt.close(fig)
    by_id = {r["segment"]["id"]: r for r in summary["segments"]}
    priorities = [a["segment_id"] for a in audits if a["exercise"] == "jumping_jacks"]
    others = sorted((a for a in audits if a["exercise"] != "jumping_jacks"),
                    key=lambda a: -(a["static_invalid_observations"] + a["all_joint_xy_alerts"]))
    priorities += [a["segment_id"] for a in others[:2]]
    def link(path):
        return escape(quote(Path(os.path.relpath(root / path, output)).as_posix(), safe="/."), quote=True)
    parts = ["<!doctype html><html lang='pt-BR'><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>",
        "<title>Etapa 4.3.2 — revisão dirigida dos novos overlays</title>",
        "<style>body{font:16px system-ui;max-width:1100px;margin:30px auto;padding:16px}video{display:block;width:640px;max-width:100%;background:#222}img{max-width:100%}section,details{margin:20px 0;padding:12px;border:1px solid #ccc}.notice{background:#fff2cc;padding:16px}table{border-collapse:collapse}td,th{border:1px solid #aaa;padding:5px}</style>",
        "<h1>Revisão dirigida: somente os novos overlays w12 e w13</h1>",
        "<p class='notice'>Os vídeos originais foram aprovados pelo usuário. Os 13 novos esqueletos continuam pendentes. Não é necessário rever os 82 segmentos. Comece pelos três polichinelos e pelas duas amostras adicionais abaixo.</p>",
        "<p>Confira se os pontos acompanham a pessoa, se há saltos/trocas de membro e se os pontos fora da imagem correspondem ao enquadramento. Verde: scores ≥0,5 e dentro da imagem; laranja: score baixo/ausente. Ausência de linha pode ser efeito da máscara, não perda da pose inteira. Nem cor nem detecção comprovam precisão.</p>",
        "<p>Informe ID e status: aprovado, aprovado_com_ressalvas, reprovado ou pendente, com observações. Há um <a href='review_template.json'>template JSON</a> opcional; assistir ou abrir o HTML não grava aprovação.</p>",
        "<p><a href='dataset_report.json'>Relatório numérico</a> · <a href='new_pose_audit.json'>Auditoria dos punhos</a> · <a href='dataset/participant_class_inventory.csv'>Distribuição por participante/classe</a></p>",
        "<p>Os números de teste/validação usam uma proposta explícita: pessoa 3 na validação e 4 no teste. Os grupos antigos e seus arquivos não foram alterados. O aumento de candidatos numéricos não encerra a revisão visual.</p>"]
    for sid in priorities + [s for s in by_id if s not in priorities]:
        result = by_id[sid]
        audit = next(a for a in audits if a["segment_id"] == sid)
        priority = sid in priorities
        tag = "section" if priority else "details"
        parts.append(f"<{tag} id='{sid}'>")
        if not priority:
            parts.append(f"<summary>{escape(sid)} — amostra adicional, pendente</summary>")
        frames = result["segment"]["video_frames"]
        parts.append(f"<h2>{sid} — {escape(result['segment']['exercise'])}</h2><p>Frames {frames['start']}–{frames['end']}; pessoa {result['participant_id']}; overlay pendente.</p>")
        parts.append(f"<video controls preload='metadata'><source src='{link(result['preview_path'])}' type='video/webm'></video>")
        parts.append(f"<p><a href='{link(result['preview_path'])}'>Abrir vídeo</a> · <a href='{link(result['preview_sheet'])}'>Folha temporal</a></p>")
        parts.append("<p>Confira continuidade durante todo o trecho; saltos automáticos são candidatos de inspeção, não erros confirmados.</p>")
        if result["segment"]["exercise"] == "jumping_jacks":
            parts.append("<p>Ressalva já relatada pelo usuário: mãos cortadas ao subir. Veja se punhos/cotovelos seguem corretamente o corpo nas entradas e saídas do enquadramento.</p>")
            parts.append("<table><tr><th>Punho</th><th>Fora da imagem</th><th>Baixa visibilidade</th><th>Baixa presença</th><th>Válido estático</th><th>Alertas XY</th></tr>")
            for wrist in audit["wrists"]:
                parts.append("<tr>" + "".join(f"<td>{escape(str(wrist[k]))}</td>" for k in ("joint", "outside_image_estimated", "low_visibility", "low_presence", "valid_static", "candidate_xy_transitions")) + "</tr>")
            parts.append(f"</table><img src='plots/{sid}_wrists.png' alt='Scores e posições dos punhos'>")
        parts.append(f"</{tag}>")
    parts += ["<h2>Consolidação descritiva</h2><img src='plots/feature_coverage.png' alt='Cobertura dos atributos'><img src='plots/before_after.png' alt='Antes e depois'>", "</html>"]
    with (output / "review.html").open("x", encoding="utf8") as stream:
        stream.write("\n".join(parts))
    template = {"schema_version": 1, "quality_report_sha256": digest(output / "dataset_report.json"),
        "scope": "new_overlays_only; numerical quality policy and original clip decisions remain separate",
        "priority_ids": priorities, "segments": [{"segment_id": sid, "status": "pendente", "reviewer": None,
            "reason": None, "recorded_at": None} for sid in by_id]}
    save_json(output / "review_template.json", template, exclusive=True)
    save_json(output / "output_manifest.json", {p.relative_to(output).as_posix(): {"size_bytes": p.stat().st_size, "sha256": digest(p)}
        for p in output.rglob("*") if p.is_file()}, exclusive=True)
    return {"priority_ids": priorities, "review_path": (output / "review.html").relative_to(root).as_posix()}
