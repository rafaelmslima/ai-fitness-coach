"""Figuras e auditoria estática dos dados preparados; não é interface de produto."""

from html import escape
import os
from pathlib import Path
from urllib.parse import quote

import numpy as np

from src.data.acquisition import digest, save_json
from src.features.extraction import FEATURE_NAMES


def render_processing_report(root, output, report, summary, frames, windows, events):
    os.environ.setdefault("MPLCONFIGDIR", str(output / "matplotlib_cache"))
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    plots = output / "plots"
    plots.mkdir()
    fig, ax = plt.subplots(figsize=(13, 5), layout="constrained")
    image = np.array([frames["valid"][frames["split"] == group].mean(axis=0)
                      if (frames["split"] == group).any() else np.full(9, np.nan)
                      for group in ("train", "validation", "test")])
    heat = ax.imshow(image, vmin=0, vmax=1, cmap="YlGn", aspect="auto")
    ax.set_xticks(np.arange(9), FEATURE_NAMES, rotation=35, ha="right", fontsize=8)
    ax.set_yticks([0, 1, 2], ["Treino", "Validação", "Teste"])
    for i in range(3):
        for j in range(9):
            ax.text(j, i, f"{100*image[i,j]:.1f}%", ha="center", va="center", fontsize=8)
    ax.set_title("Cobertura válida dos nove atributos por frame; não é precisão de pose")
    fig.colorbar(heat, ax=ax, label="Fração válida")
    fig.savefig(plots / "frame_feature_coverage.png", dpi=130)
    plt.close(fig)
    labels, totals, complete, uncertain = [], [], [], []
    for group in ("train", "validation", "test"):
        for cls in ("squats", "bicep_curls", "jumping_jacks"):
            labels.append(f"{group}\n{cls}")
            totals.append(report["coverage_by_split_class"]["all_windows"][group][cls])
            complete.append(report["coverage_by_split_class"]["complete_case_candidates"][group][cls])
            uncertain.append(report["coverage_by_split_class"]["uncertain_windows"][group][cls])
    fig, ax = plt.subplots(figsize=(13, 5), layout="constrained")
    x = np.arange(len(labels))
    for offset, values, label in ((-.25, totals, "Todas"), (0, complete, "Candidatas completas"), (.25, uncertain, "Rótulo a revisar")):
        ax.bar(x + offset, values, width=.25, label=label)
    ax.set_xticks(x, labels, fontsize=8)
    ax.set_ylabel("Janelas de 30 frames")
    ax.set_title("Volume por grupo e classe; janelas da mesma série não são independentes")
    ax.legend()
    fig.savefig(plots / "windows_by_group_class.png", dpi=130)
    plt.close(fig)
    special_plots = []
    for sid in ("w17-row034", "w18-row028"):
        folder = output / "segments" / sid
        if not (folder / "segment_result.json").exists():
            continue
        with np.load(folder / "features/frame_features.npz", allow_pickle=False) as z:
            data = dict(z)
        with np.load(folder / "quality/motion_review.npz", allow_pickle=False) as z:
            speed = z["max_joint_speed_body_per_s"]
        t = (data["timestamp_msec"] - data["timestamp_msec"][0]) / 1000
        fig, axes = plt.subplots(4, 1, figsize=(12, 9), sharex=True, layout="constrained")
        for j, label in ((0, "joelho esquerdo"), (1, "joelho direito")):
            axes[0].plot(t, data["values"][:, j], label=label)
        for j, label in ((4, "ombro esquerdo"), (5, "ombro direito")):
            axes[1].plot(t, data["values"][:, j], label=label)
        axes[2].plot(t, data["values"][:, 6], label="abertura dos tornozelos / tronco")
        axes[3].plot(t, speed, label="máxima velocidade entre pontos observáveis")
        axes[3].axhline(.15, color="gray", ls="--", label="referência heurística 0,15 troncos/s")
        axes[0].set_ylabel("Graus")
        axes[1].set_ylabel("Graus")
        axes[2].set_ylabel("Troncos")
        axes[3].set_ylabel("Troncos/s")
        for event in events:
            if event["segment_id"] == sid:
                a, b = event["preview_start_seconds"], event["preview_end_seconds"]
                for ax in axes:
                    ax.axvspan(a, b, alpha=.08, color="red" if event["label_status"] == "needs_review" else "green")
        for ax in axes:
            ax.grid(alpha=.2)
            ax.legend(fontsize=8)
        axes[-1].set_xlabel("Segundos desde o início do trecho selecionado")
        fig.suptitle(f"{sid}: pausa relatada, sem limite exato inferido\nFaixa vermelha = janela cujo rótulo precisa de revisão; NaN aparece como lacuna")
        name = f"{sid}_motion_review.png"
        fig.savefig(plots / name, dpi=120)
        plt.close(fig)
        special_plots.append(name)
    def link(path):
        return escape(quote(Path(os.path.relpath(root / path, output)).as_posix(), safe="/."), quote=True)
    parts = ["<!doctype html><html lang='pt-BR'><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>",
             "<title>AI Fitness Coach — auditoria Etapa 4.3</title>",
             "<style>body{font:16px system-ui;max-width:1100px;margin:30px auto;padding:20px}"
             "video{display:block;width:640px;max-width:100%;height:auto;background:#222}img{max-width:100%}"
             ".notice{background:#fff2cc;padding:16px}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:7px}details{padding:12px;margin-top:12px;border:1px solid #ccc}</style>",
             "<h1>Etapa 4.3 — poses, qualidade e atributos</h1>",
             f"<p>{report['segments_completed']} segmentos · {report['frames']} frames · {report['window_count']} janelas.</p>",
             "<p class='notice'>A aprovação dos clipes originais confirma seu escopo visual; não aprova automaticamente os esqueletos novos. "
             "Os 66 overlays novos permanecem pendentes de revisão humana. Os três resultados reutilizados mantêm sua revisão anterior. "
             "Detecção e scores não comprovam precisão biomecânica.</p>",
             "<p><a href='dataset_report.json'>Relatório numérico</a> · <a href='dataset/windows_requiring_review.csv'>Janelas com rótulo incerto</a> · "
             "<a href='dataset/participant_class_inventory.csv'>Inventário por pessoa/classe</a> · <a href='pose_review_template.json'>Modelo para registrar revisão de overlays</a></p>",
             "<p>Confira se as linhas acompanham o corpo, se há saltos, trocas ou estimativas fora do enquadramento. "
             "Nos dois segmentos com pausa relatada, revise o movimento ao longo do tempo; a cor dos gráficos não define limites reais de pausa.</p>",
             "<img src='plots/frame_feature_coverage.png' alt='Cobertura válida dos atributos'>",
             "<img src='plots/windows_by_group_class.png' alt='Quantidade de janelas por grupo e classe'>"]
    for name in special_plots:
        parts.append(f"<img src='plots/{name}' alt='Análise temporal de {name}'>")
    parts.append("<h2>Prévias dos segmentos</h2><p>Os casos prioritários são identificados por alertas, ausências ou ressalvas. "
                 "Todos os vídeos novos continuam pendentes, inclusive os sem alertas.</p>")
    priority = []
    for result in summary["segments"]:
        s = result["segment"]
        reasons = []
        if result["pose_detected_frames"] < result["frames"]:
            reasons.append("frames sem pose")
        if min(result["feature_valid_frame_counts"]) / result["frames"] < .8:
            reasons.append("atributo com cobertura inferior a 80%")
        if result["quality"]["candidate_xy"]:
            reasons.append("alerta temporal XY")
        if result["human_clip_review"].get("motion_interruption_reported"):
            reasons.append("pausa relatada pelo usuário")
        if any(e["segment_id"] == s["id"] and e["label_status"] == "needs_review" for e in events):
            reasons.append("janela com rótulo incerto")
        if reasons:
            priority.append({"segment_id": s["id"], "reasons": reasons, "pose_visual_review_status": result["pose_visual_review_status"]})
        text = "; ".join(reasons) or "sem alerta desses critérios; revisão visual continua necessária"
        first_image = root / result["pose_path"] / f"frame_{s['video_frames']['start']}.jpg"
        parts.append(f"<details><summary>{escape(s['id'])} — {escape(s['exercise'])} — {escape(text)}</summary>"
                     f"<p>Participante {result['participant_id']} · {escape(result['split'])} · frames {s['video_frames']['start']}–{s['video_frames']['end']} · "
                     f"pose {result['pose_detected_frames']}/{result['frames']} · status: {escape(result['pose_visual_review_status'])}</p>"
                     f"<video controls playsinline preload='none' poster='{link(first_image)}'><source src='{link(result['preview_path'])}' type='video/webm; codecs=&quot;vp8&quot;'></video>"
                     f"<p><a href='{link(result['preview_path'])}'>Abrir overlay</a></p>"
                     f"<a href='{link(result['preview_sheet'])}'><img loading='lazy' src='{link(result['preview_sheet'])}' alt='Folha temporal {escape(s['id'])}'></a></details>")
    parts.append("</html>")
    with (output / "audit.html").open("x", encoding="utf-8") as stream:
        stream.write("\n".join(parts))
    save_json(output / "priority_pose_audit.json", priority, exclusive=True)
    save_json(output / "pose_review_template.json", {"schema_version": 1, "dataset_report_sha256": digest(output / "dataset_report.json"),
        "scope": "new_pose_overlays_only; raw video decisions remain separate",
        "allowed_statuses": ["pendente", "aprovado", "aprovado_com_ressalvas", "reprovado"],
        "instructions": "Copiar para novo arquivo e preencher somente após revisão explícita; não editar o histórico.",
        "new_overlays": [{"segment_id": r["segment"]["id"], "status": "pendente", "reviewer": None, "reason": None, "recorded_at": None}
                         for r in summary["segments"] if not r["reused_original_pose_and_features"]],
        "reused_prior_review": [r["segment"]["id"] for r in summary["segments"] if r["reused_original_pose_and_features"]]}, exclusive=True)
    report_file = root / "docs/reports" / f"stage4_3_processing_{output.name}.md"
    rows = ["# Etapa 4.3 — processamento dos segmentos aprovados", "",
            f"Resultado real: **{report['segments_completed']}/69 segmentos, {report['frames']} frames**, "
            f"com {report['pose_detected_frames']} frames com pose detectada. "
            f"MediaPipe foi executado em {report['new_pose_segments']} segmentos / {report['new_pose_frames']} frames; três resultados anteriores foram reutilizados.", "",
            f"Participantes: {', '.join(str(p) for p in sorted(int(p) for p in report['participants']))}. "
            f"Segmentos por classe: {report['class_segments']}.", "",
            f"Foram produzidas **{report['window_count']} janelas**, todas com 30 frames, passo 30 e cobertura mínima por atributo de 80%. "
            f"Subconjuntos: `{report['subset_counts']}`.", "", "## Janelas por grupo e classe", "",
            "| Grupo | Classe | Todas | Candidatas com ausências | Candidatas completas | Rótulo a revisar |",
            "| --- | --- | ---: | ---: | ---: | ---: |"]
    for group in ("train", "validation", "test"):
        for cls in ("squats", "bicep_curls", "jumping_jacks"):
            c = report["coverage_by_split_class"]
            rows.append(f"| {group} | {cls} | {c['all_windows'][group][cls]} | {c['candidates_with_missing'][group][cls]} | {c['complete_case_candidates'][group][cls]} | {c['uncertain_windows'][group][cls]} |")
    rows += ["", "## Qualidade, ausências e pausas", "",
             f"Observações ponto/frame que passam na máscara estática: {report['quality_valid_landmark_observations']}/{report['landmark_observations']}. "
             f"Alertas temporais XY/Z: {report['xy_motion_alerts']}/{report['z_motion_alerts']}. Isso não mede precisão.", "",
             f"NaN nos nove atributos por frame: **{report['frame_feature_nan_count']}**; nos 36 agregados: **{report['window_feature_nan_count']}**. "
             "Causas são detalhadas no relatório JSON e no inventário: pontos rejeitados pela política, referência corporal ainda indisponível, "
             "primeiro frame sem anterior, transições XY não confiáveis ou geometria degenerada. Agregados ficam ausentes quando há menos de 24 amostras válidas em 30. Nada foi imputado.", "",
             f"Frames sem janela completa: `{report['uncovered_frames']}`. Esses frames continuam nos landmarks e atributos por frame; "
             "não foram preenchidos, truncados silenciosamente ou usados como uma janela completa.", "",
             f"Janelas incertas: **{report['subset_counts']['uncertain_windows']}**. Motivos: `{report['review_reasons']}`. "
             "Todos os intervalos de 30 frames em w17-row034 e w18-row028 são sinalizados por haver pausa relatada sem fronteira exata. "
             "Outros alertas usam velocidade máxima dos pontos observáveis abaixo de 0,15 troncos/s em ao menos 80% dos pares válidos "
             "e cobertura de pares de 80%; é uma heurística fixa, não uma detecção validada de pausa. Sem punhos suficientes para observar movimento, a janela também fica para revisão. "
             "Os rótulos originais e os segmentos aprovados permanecem intactos; não foram inferidos cortes ou offsets globais.", "",
             "## Representação e generalização", "",
             "Pré-processamento aqui significa validar fontes, extrair pontos, aplicar máscaras e calcular medidas. "
             "Cada frame tem os mesmos nove atributos XY; cada janela agrega média, desvio padrão populacional, mínimo e máximo, resultando em 36 números. "
             "X contém somente esses números, y contém a classe em outro array. Pessoa, sessão, frames, tempos e grupo são metadados separados.", "",
             "Foram preservados largura/altura no cálculo de ângulos e o primeiro tronco válido como referência causal. "
             "Nenhum NPY de pose do MM-Fit foi misturado ao MediaPipe. Não houve ajuste de imputador, scaler ou seletor nos dados de treino, validação ou teste.", "",
             "A divisão por participante foi mantida (treino 0/1/2/5/8, validação 6, teste 7/9), sem sobreposição de pessoas. "
             "As janelas da mesma série continuam correlacionadas; mais janelas não significam mais pessoas independentes. "
             "A capacidade de reconhecer pessoas novas será medida somente em treinamento/avaliação futuros, sem prometer métricas nesta etapa.", "",
             "## Prontidão", "",
             f"Subconjunto completo tem as três classes nos três grupos: **{report['technically_ready_dense_exploratory_subset']}**. "
             + ("O subconjunto completo permite preparar um primeiro experimento exploratório com elegibilidade explícita. "
                if report['technically_ready_dense_exploratory_subset'] else
                "O subconjunto completo ainda não permite esse protocolo com as três classes em todos os grupos. É necessário resolver cobertura/elegibilidade antes de tratá-lo como pronto para treinamento. ") +
             "Isso não aprova os esqueletos novos: os 66 overlays continuam pendentes de revisão, priorizando os casos listados em `priority_pose_audit.json`. "
             "Janelas incertas estão separadas e não entram nos candidatos. Caso se utilize o conjunto com NaN, a estratégia deve ser ajustada só no treino. "
             "Nenhum classificador foi treinado.", "",
             f"Erros documentados: `{report['errors']}`. Configurações e hashes estão em `started.json`; "
             f"tempo de inferência novo: {report['pose_inference_seconds']:.2f} s; soma do tempo dos segmentos: {report['processing_seconds_by_segment_sum']:.2f} s. "
             "Esses tempos não incluem todas as etapas de hash e relatório.", "", "## Artefatos", "",
             f"Pasta: `{output.relative_to(root).as_posix()}`. A [documentação da etapa](../supervised_preparation.md) descreve comandos e esquemas. "
             f"[Auditoria visual](../../{output.relative_to(root).as_posix()}/audit.html), "
             f"[relatório numérico](../../{output.relative_to(root).as_posix()}/dataset_report.json), "
             f"[janelas a revisar](../../{output.relative_to(root).as_posix()}/dataset/windows_requiring_review.csv).", "",
             "A verificação final de pytest, pip check, hashes e preservação será registrada em `verification.json`, na pasta da execução. "
             "A pasta original não contém repositório Git, portanto não foi possível consultar uma main remota."]
    with report_file.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(rows) + "\n")
