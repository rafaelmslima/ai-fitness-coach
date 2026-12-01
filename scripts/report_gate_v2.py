"""Escreve o relatório da comparação a partir do JSON local congelado."""

from argparse import ArgumentParser
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUTPUT = Path("data/processed/exercise_gate/gate_v2")
REPORT = Path("docs/reports/exercise_gate_v2.md")


def v(number, places=3):
    return "n/d" if number is None else f"{number:.{places}f}".replace(".", ",")


def pct(number):
    return "n/d" if number is None else f"{v(number*100, 1)}%"


def window_line(prefix, row):
    tn, fp = row["confusion"][0]
    fn, tp = row["confusion"][1]
    return (f"| {prefix} | {row['positive']} / {row['negative']} | {v(row['auc'])} | {pct(row['accuracy'])} | "
            f"{tn} / {fp} / {fn} / {tp} | {v(row['positive_p_median'])} | {v(row['positive_p10'])} | "
            f"{pct(row['positive_p_below_030'])} |")


def mm_table(models):
    yield ("| Gate | Método | Corretas (i) | Corretas (ii) | Falsas (i)/(ii) | Juntadas | "
           "Atraso med./P90 (ii, s) |")
    yield "|---|---|---:|---:|---:|---:|---:|"
    for tag, by_method in models.items():
        for method, row in by_method.items():
            a, b = row["i"], row["ii"]
            delay = b["delay_seconds"]
            yield (f"| {tag} | {method} | {a['correct']}/{a['total']} | {b['correct']}/{b['total']} | "
                   f"{a['false']} / {b['false']} | {b['joined']} | {v(delay['median'], 2)} / {v(delay['p90'], 2)} |")


def render(r):
    f, val, test, stats = (r[key] for key in ("freeze", "validation", "test", "bootstrap"))
    recommendation = ("**Recomendo testar o gate v2 na webcam do Rafael.** Os quatro limites do protocolo foram atendidos."
                      if r["decision"]["recommend_live_test"] else
                      "**Recomendo manter a regra de movimento nesta rodada.** O gate v2 ficou abaixo do critério pré-declarado para o teste ao vivo.")
    lines = [
        "# Gate v2 · filtro de exercício do Treino ao vivo", "",
        "Na webcam do PC, a probabilidade do gate v1 oscilou durante um agachamento.",
        "Na observação que motivou este ensaio, cerca de um quarto das janelas superou 0,5.",
        "O gate v2 testa se mais pessoas, câmeras e vistas tornam essa decisão mais estável.", "",
        "## Dados e receita", "",
        "O treino usou cinco pessoas do MM-Fit e 16 do Mendeley. As positivas são agachamento,",
        "rosca e polichinelo no MM-Fit e agachamento e rosca no Mendeley. As negativas incluem",
        "os demais exercícios e os intervalos com movimento do MM-Fit.", "",
        "| Parte | Fonte | Positivas | Negativas | Total |", "|---|---|---:|---:|---:|",
    ]
    for source in ("mmfit", "mendeley"):
        a = f["source_counts"][source]
        lines.append(f"| Treino | {source} | {a['positive']} | {a['negative']} | {a['total']} |")
    for title, study in (("Validação", val), ("Teste", test)):
        a = study["assembly"]["counts"]
        lines.append(f"| {title} | Mendeley | {a['positive']} | {a['negative']} | {a['total']} |")
    mm = val["mmfit"]["window_counts_F0"]
    lines.append(f"| Validação | MM-Fit contínuo F0 | {mm['positive']} | {mm['negative']} | {mm['total']} |")
    lines.extend([
        "",
        "A contagem MM-Fit de validação usa janelas elegíveis das candidatas F0. Uma janela recebe o",
        "rótulo do produto quando pelo menos metade dela coincide com uma série desse exercício.",
        "As tabelas do replay usam séries como unidade de avaliação.",
        "",
        "O StandardScaler e a regressão logística receberam peso n/(2 × n_fonte) por janela.",
        "Esse peso dá a cada fonte metade da massa antes do balanceamento de classes na regressão.",
        f"Para o filtro final, τ de v2 = {v(f['tau'], 6)}. A escolha usou cinco dobras, cada uma com",
        "quatro treinos do MM-Fit e todo o Mendeley de treino. A retenção mínima de 95% usa as",
        "séries já alcançadas pelo replay F0 da calibração, segundo o critério (i).", "",
        "### Paridade com a Etapa 2", "",
        "| Parte | Janelas em comum | Atributos | Diferença máxima |", "|---|---:|---:|---:|",
    ])
    for name, parent in (("Treino", f["mendeley_train"]), ("Validação", val["assembly"]), ("Teste", test["assembly"])):
        p = parent["parity"]
        lines.append(f"| {name} | {p['windows']} | {p['features']} | {p['maximum_absolute_delta']:g} |")
    lines.extend([
        "", "As janelas comuns são de agachamento e rosca, os exercícios Mendeley usados na Etapa 2.",
        "O Mendeley é de 15 FPS. A mesma grade do produto interpola poses para 30 Hz.",
        "O recorte remove 0,5 s de cada borda. O passo é de 0,5 s no treino e na validação",
        "e de 1 s no teste, sem sobreposição, como na Etapa 2.", "",
        "## Resultado principal · Mendeley", "",
        "| Parte / gate | Pos. / neg. | AUC | Acerto a 0,5 | VN / FP / FN / VP | Mediana p+ | P10 p+ | p+ < 0,30 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for title, study in (("Validação", val), ("Teste", test)):
        for tag, row in study["mendeley"].items():
            lines.append(window_line(f"{title} {tag}", row["windows"]))
    lines.extend(["", "## Por vista e exercício", "",
                  "Cada exercício isolado tem um único rótulo binário. Nesses recortes a AUC aparece como n/d.", ""])
    for title, study in (("Validação", val), ("Teste", test)):
        for label, group in (("Vista", "view"), ("Exercício", "exercise")):
            lines.extend([f"### {title} · {label}", "",
                          "| Recorte / gate | Pos. / neg. | AUC | Acerto | VN / FP / FN / VP | Mediana p+ | P10 p+ | p+ < 0,30 |",
                          "|---|---:|---:|---:|---:|---:|---:|---:|"])
            for tag, row in study["mendeley"].items():
                lines.extend(window_line(f"{name} {tag}", stats) for name, stats in row[group].items())
            lines.append("")
    lines.extend(["## Filtro D por vídeo inteiro", "",
                  "D aplica τ à fração de janelas classificadas como positivas. Um vídeo",
                  "sem janela válida fica barrado. As contagens dessa situação aparecem separadas.", "",
                  "| Parte / gate | τ | Positivos aceitos / total | Positivos sem janela | Negativos barrados / total | Negativos sem janela |",
                  "|---|---:|---:|---:|---:|---:|"])
    for title, study in (("Validação", val), ("Teste", test)):
        for tag, row in study["mendeley"].items():
            d = row["videos"]
            lines.append(f"| {title} {tag} | {v(row['tau'], 6)} | {d['positive_pass']}/{d['positive_total']} | "
                         f"{d['positive_no_windows']} | {d['negative_blocked']}/{d['negative_total']} | {d['negative_no_windows']} |")
    lines.extend(["", "## Sessões contínuas MM-Fit", "",
                  "Os dois gates foram medidos na LiveSession de 5e93c14. Ela usa margem para formar a",
                  "janela e mantém a evidência anterior quando uma janela é inválida. A comparação histórica",
                  "vem do ensaio offline do segmentador v1 e usa a política anterior de janelas.",
                  "O atraso é assinado em tempo de vídeo até confirmar o estado exercício.", "",
                  "O critério (i) exige metade da candidata dentro do rótulo. O (ii) exige metade do",
                  "rótulo coberta. Os dois fazem casamento um a um. Juntadas cobrem metade de dois rótulos.", "",
                  "### w17 + w12", "",
                  *mm_table({**val["mmfit"]["total"], "v1 histórico": val["historic_mmfit_v1"]}), ""])
    for name, group in val["mmfit"]["workouts"].items():
        lines.extend([f"### {name}", "", *mm_table(group["methods"]), ""])
    auc = stats["auc_delta_v2_minus_v1"]
    low = stats["positive_p_below_030_delta_v2_minus_v1"]
    decision = r["decision"]
    lines.extend([
        "## Incerteza no Mendeley de teste", "",
        f"Bootstrap pareado por pessoa com {stats['valid_draws']} sorteios válidos de {stats['draws']} e semente {stats['seed']}.",
        "", "| Diferença v2 − v1 | Estimativa | IC95% | Cruza zero |", "|---|---:|---:|---|",
    ])
    for field, label, formatted in (("auc", "AUC", auc), ("positive_p_below_030", "Fração p+ < 0,30", low)):
        a, b = formatted["ci95"]
        crosses = "sim" if formatted["crosses_zero"] else "não"
        lines.append(f"| {label} | {v(decision['delta_v2_minus_v1'][field])} | [{v(a)}, {v(b)}] | {crosses} |")
    lines.extend([
        "", "## Decisão e limites", "", recommendation,
        f"S+D com v2 teve {decision['correct_mmfit_ii']} corretas e {decision['false_mmfit_ii']} falsas pelo critério (ii).",
        "O corte de aceitação exigia pelo menos 12 corretas e até 10 falsas no MM-Fit, além de queda",
        "na fração p+ < 0,30 e AUC preservada no teste do Mendeley.", "",
        "O Mendeley tem seis pessoas no teste. A vista lateral tem pouca cobertura de janelas válidas.",
        "O conjunto avalia outros exercícios como negativos. Caminhar e pegar peso ficam fora dos",
        "rótulos do Mendeley. O passo final é uma medição com a webcam do Rafael.", "",
        f"Congelamento em {v(f['wall_seconds'], 1)} s, validação em {v(val['wall_seconds'], 1)} s e teste em {v(r['test_seconds'], 1)} s.",
        f"Manifesto local `{r['manifest_commit']}`. Números derivados de `{OUTPUT.as_posix()}/results.json`.", "",
    ])
    if "evaluation_commit" in r:
        lines.extend([
            f"Emenda de avaliação `{r['evaluation_commit']}` registrada antes de abrir o teste.",
            "A primeira validação parou em uma vista vazia ao montar a matriz de confusão.",
            "A correção representa recortes vazios com contagens zero e taxas n/d.", "",
        ])
    return "\n".join(lines)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", required=True, type=Path)
    args = parser.parse_args()
    result = json.loads((args.data_root / OUTPUT / "results.json").read_bytes())
    with (REPO / REPORT).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(render(result))


if __name__ == "__main__":
    main()
