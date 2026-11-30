"""Relatório em português derivado do resultado congelado da Etapa 2."""

from collections import Counter

from src.models.etapa2_experiment import CLASSES, MODEL_NAMES, MODEL_ORDER, REPO

REPORT = REPO / "docs/reports/etapa2_modelos_v2.md"
PANELS = ("validation", "T1", "T2_window", "T2_series", "T3_window", "T3_video")
LABELS = ("Validação", "T1 janela", "T2 janela", "T2 série", "T3 janela", "T3 vídeo")
COMPARISONS = {
    "rf_v2_vs_rf_v1": "RF v2 − RF v1", "cnn_v2_vs_rf_v2": "CNN v2 − RF v2",
    "rf_v2_vs_rf_v2_mmfit": "RF v2 − RF v2-MMFit",
}


def number(value, places=3):
    return "n/d" if value is None else f"{value:.{places}f}".replace(".", ",")


def score(row):
    return f"{number(row['macro_f1'])} / {number(row['accuracy'])}"


def answer(result):
    t3 = result["tests"]["T3_video"]["models"]
    rf, cnn = t3["rf_v2"]["macro_f1"], t3["cnn_v2"]["macro_f1"]
    winner = "A CNN v2" if cnn > rf else "O RF v2"
    s1 = (f"{winner} teve maior F1 por vídeo em T3. CNN v2 {number(cnn)} e RF v2 {number(rf)}."
          if cnn != rf else f"RF v2 e CNN v2 empataram em T3 por vídeo, com F1 de {number(rf)}.")
    base_rf, base_cnn = t3["rf_v2_mmfit"]["macro_f1"], t3["cnn_v2_mmfit"]["macro_f1"]
    s2 = (f"Adicionar Mendeley mudou o F1 de {number(base_rf)} para {number(rf)} no RF "
          f"e de {number(base_cnn)} para {number(cnn)} na CNN em T3 por vídeo.")
    v1 = t3["rf_v1"]
    t1 = result["tests"]["T1"]["models"]["rf_v1"]
    s3 = (f"O RF v1 obteve F1 {number(v1['macro_f1'])} em T3 por vídeo e {number(t1['macro_f1'])} "
          f"em T1 por janela. No conjunto externo, {v1['false_jumping_jacks']} de {v1['n']} "
          "vídeos foram classificados como polichinelo.")
    return s1, s2, s3


def render(result):
    tests = result["tests"]
    panels = {**tests, "validation": result["validation"]["metrics"]["validation"]}
    proof = result["consistency"]
    assembly = (("Treino", result["train_assembly"]), ("Validação", result["validation"]["assembly"]),
                ("T2 e T3", result["test_assembly"]))
    delta = result["decision"]["delta_rf_v2_vs_rf_v1"]
    decision = "Recomendo o RF v2 pelo critério congelado." if result["decision"]["recommend_rf_v2"] else (
        "Recomendo manter o RF v1 pelo critério congelado.")
    text = [
        "# Etapa 2 · reconhecimento com mais pessoas", "",
        "O teste histórico tinha 82 janelas. RF v1, CNN e RF com janelas sobrepostas tiveram F1 de",
        "0,96, 0,95 e 0,96. Este ensaio compara o efeito de usar treinos inteiros e adicionar pessoas de outro dataset.", "",
        f"Manifesto congelado em `{result['manifest_commit']}`. Os três testes foram abertos na mesma fase, uma vez.", "",
        "## Dados e checagem", "",
        "| Parte | Fonte | Agachamento | Rosca | Polichinelo | Total |", "|---|---|---:|---:|---:|---:|",
    ]
    for title, stat in (*assembly, ("T1", proof)):
        for source in sorted({row["source"] for row in stat["counts"]}):
            counts = {r["class"]: r["windows"] for r in stat["counts"] if r["source"] == source}
            n = [counts.get(cls, 0) for cls in CLASSES]
            panel = {"mmfit": "T2", "mendeley": "T3"}.get(source, title) if title == "T2 e T3" else title
            text.append(f"| {panel} | {source} | {n[0]} | {n[1]} | {n[2]} | {sum(n)} |")
    text.extend([
        "", f"Em T1, o maior desvio na recomposição dos {proof['features']} atributos das {proof['windows']}"
        f" janelas foi **{proof['max_abs_diff_vs_cnn_v1']:.3g}** contra o cache da CNN v1.",
        "A grade é a mesma do produto, com descarte de janelas inválidas. O MM-Fit já estava a 30 FPS.",
        "Os vídeos do Mendeley a 15 FPS foram interpolados na grade de 30 Hz somente entre poses válidas.", "",
        "| Parte | Fonte | Snap | Nearest | Interp | Empty |", "|---|---|---:|---:|---:|---:|",
    ])
    for title, stat in assembly:
        for source, values in stat["slots"].items():
            rates = [number(100*values[k]["fraction"], 2) + "%" for k in ("snap", "nearest", "interp", "empty")]
            text.append(f"| {title} | {source} | " + " | ".join(rates) + " |")
    excluded = Counter((r["source"], r["eligible"] == 0) for r in result["test_assembly"]["unit_receipts"])
    text.extend([
        "",
        f"T2 teve {excluded['mmfit', True]} séries sem janela válida. T3 teve {excluded['mendeley', True]} vídeos nessa condição.",
        "As métricas por série/vídeo usam as unidades com pelo menos uma janela válida.",
        "Cada unidade recebe a classe com mais votos. Empates usam a maior probabilidade média entre as empatadas.", "",
        "## Modelos", "",
        "RF v1 é o artefato congelado do produto. Os dois RF v2 usam 200 árvores, profundidade máxima 5 e pesos balanceados.",
        "As duas CNNs usam a receita CNN-A, 150 épocas e cinco sementes. Os modelos com sufixo MMFit usaram",
        "só o MM-Fit. Cada variante da CNN calculou sua própria normalização a partir do treino.", "",
        "## Resultado principal", "",
        "Cada célula mostra F1 macro / acerto. Para CNN, a tabela usa a média das probabilidades das cinco sementes.",
        "Em T3, F1 macro usa agachamento e rosca. Polichinelo previsto continua sendo erro.", "",
        "| Modelo | " + " | ".join(LABELS) + " |", "|---|" + "---:|"*len(LABELS),
    ])
    for name in MODEL_ORDER:
        text.append(f"| {MODEL_NAMES[name]} | " + " | ".join(score(panels[k]["models"][name]) for k in PANELS) + " |")
    text.extend(["", "### CNN — média ± desvio padrão das sementes", "",
                 "| Modelo | Parte | F1 macro | Acerto |", "|---|---|---:|---:|"])
    for name in ("cnn_v2_mmfit", "cnn_v2"):
        for k, title in zip(PANELS, LABELS, strict=True):
            m = panels[k]["models"][name]
            text.append(f"| {MODEL_NAMES[name]} | {title} | {number(m['macro_f1_mean'])} ± {number(m['macro_f1_std'])} | "
                        f"{number(m['accuracy_mean'])} ± {number(m['accuracy_std'])} |")
    text.extend(["", "## T3 por vista, forma e falsos polichinelos", "",
                 "| Modelo | Recorte | Janelas F1 / acerto | Vídeos F1 / acerto | Falsos JJ janela / vídeo |",
                 "|---|---|---:|---:|---:|"])
    for name in MODEL_ORDER:
        window, video = (tests[k]["models"][name] for k in ("T3_window", "T3_video"))
        groups = [("Total", window, video)]
        for field in ("view", "form"):
            groups.extend((key, w, video[field][key]) for key, w in window[field].items())
        for title, a, b in groups:
            text.append(f"| {MODEL_NAMES[name]} | {title} | {score(a)} | {score(b)} | "
                        f"{a['false_jumping_jacks']} / {b['false_jumping_jacks']} |")
    text.extend(["", "## Matrizes de confusão", "",
                 "Linhas são os rótulos e colunas são as previsões. Ordem agachamento, rosca e polichinelo.", "",
                 "| Parte | Modelo | Agachamento | Rosca | Polichinelo |", "|---|---|---|---|---|"])
    for panel, title in zip(PANELS, LABELS, strict=True):
        for name in MODEL_ORDER:
            matrix = panels[panel]["models"][name]["confusion"]
            entries = [" / ".join(str(value) for value in row) for row in matrix]
            text.append(f"| {title} | {MODEL_NAMES[name]} | " + " | ".join(entries) + " |")
    text.extend(["", "## Comparações pareadas", "",
                 "Bootstrap hierárquico com 10.000 sorteios e semente 0, por pessoa e por série ou vídeo.",
                 "McNemar exato bilateral compara desacordos no acerto das mesmas unidades.", "",
                 "| Parte | Comparação | Δ F1 | IC95% | Cruza zero | McNemar p |", "|---|---|---:|---:|---|---:|"])
    for panel, title in zip(PANELS[1:], LABELS[1:], strict=True):
        for pair, stats in tests[panel]["paired"].items():
            ci = stats.get("ci95")
            interval = f"[{number(ci[0])}, {number(ci[1])}]" if ci else "n/d"
            crosses = ("sim" if stats["crosses_zero"] else "não") if ci else "n/d"
            text.append(f"| {title} | {COMPARISONS[pair]} | {number(stats['delta_f1'])} | {interval} | "
                        f"{crosses} | {stats['mcnemar_exact_p']:.3g} |")
    text.extend(["", "## Tempos e reprodutibilidade", "", "| Fase | Montagem (s) | Processos |", "|---|---:|---:|"])
    for label, stat in assembly:
        text.append(f"| {label} | {number(stat['seconds'], 1)} | {stat['workers']} |")
    text.extend(["", "| Modelo | Treino (s) | Predição validação (s) | Predição testes (s) |", "|---|---:|---:|---:|"])
    training = result["trained"]
    for name in MODEL_ORDER:
        timing = training["rf"].get(name, {}).get("train_seconds")
        validation, test = result["validation"]["prediction_seconds"][name], result["prediction_seconds"][name]
        if isinstance(test, dict):
            timing = sum(r["train_seconds"] for r in training["cnn"][name].values())
            validation, test = sum(validation.values()), sum(test.values())
        text.append(f"| {MODEL_NAMES[name]} | {number(timing, 2)} | {number(validation, 2)} | {number(test, 2)} |")
    worst = max(r["max_abs_prob_delta"] for table in (result["rf_parity"], result["validation"]["rf_parity"])
                for r in table.values())
    disagreements = sum(r["numeric_disagreements"] for table in (result["rf_parity"], result["validation"]["rf_parity"])
                        for r in table.values())
    text.extend([
        "", f"Os tempos das CNNs somam as cinco sementes. Houve até {training['cnn_parallel']['peak_workers']} treinos paralelos.",
        "A repetição isolada da semente 0 deu exatamente os mesmos tensores em cada uma das duas variantes.",
        f"As árvores dos RF v2 bateram com n_jobs=1. O maior delta de probabilidade foi {worst:.3g}, com",
        f"{disagreements} diferenças de classe dentro da tolerância de empate numérico. Nesses empates vale a decisão serial.",
        "", "## Respostas para a apresentação", "",
    ])
    text.extend(f"{i}. {reply}" for i, reply in enumerate(answer(result), 1))
    text.extend([
        "", f"**Decisão.** {decision} Δ RF v2 − RF v1 em T3 vídeo {number(delta['T3_video'])}, "
        f"T1 {number(delta['T1'])}, T2 janela {number(delta['T2_window'])} e T2 série {number(delta['T2_series'])}.",
        "O protocolo exige ganho em T3 por vídeo e perda máxima de 0,02 em T1 e nas duas leituras de T2.", "",
        "T3 tem seis pessoas. Os vídeos têm um rótulo por arquivo, agachamento sem peso e rosca alternada",
        "com halter. O Mendeley foi gravado a 15 FPS, interpolado para 30 Hz e contém agachamento e rosca",
        "como alvos da Etapa 2. Polichinelo vem do MM-Fit.", "",
        "Números derivados de `data/processed/experiments/etapa2/v2/results.json`.", "",
    ])
    return "\n".join(text)


def write_report(result):
    with REPORT.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(render(result))
