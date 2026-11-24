"""Gera gráficos a partir das métricas agregadas do experimento."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RATES = [5, 10, 15, 20, 24, 25, 30]
KEYS = ["native" if fps == 30 else str(fps) for fps in RATES]
LABELS = ["Agachamento", "Rosca", "Polichinelo"]
COLORS = {"A": "#293a52", "C": "#ae5728", "D": "#076c76"}


def show_curves(report, path):
    figure, axes = plt.subplots(1, 2, figsize=(10.4, 4.3), layout="constrained")
    for index, (ax, title) in enumerate(zip(axes, ("Macro-F1 inclusivo", "Cobertura de classificação"), strict=True)):
        value = lambda row: row["inclusive"]["macro_f1"] if index == 0 else row["coverage"]
        for model, label in (("C", "C · treino a 30"), ("D", "D · treino misto")):
            ax.plot(RATES, [value(report[model][s]) for s in KEYS], "o-", color=COLORS[model], label=label)
        ax.scatter([30], [value(report["A"]["native"])], color=COLORS["A"], s=70, marker="D", zorder=4, label="A · congelado")
        threshold = .75 if index == 0 else .80
        ax.axhline(threshold, color="#6c7680", linestyle="--", label="Limiar absoluto")
        ax.set(xlabel="Taxa alvo da grade (obs/s)", ylim=(0, 1.05), xticks=RATES, title=title)
        ax.tick_params(axis="x", labelrotation=30, labelsize=9)
        ax.grid(axis="y", alpha=.24)
    axes[0].legend(loc="lower right", fontsize=8)
    figure.suptitle("Validação em desenvolvimento · 45 janelas por cenário", size=13)
    figure.savefig(path, dpi=180)
    plt.close(figure)


def show_confusion(report, smallest, path):
    rows = [("A", "native", "A · 30 FPS"), ("C", "native", "C · 30 FPS"),
            ("D", "native", "D · fonte"), ("D", str(smallest if smallest not in (None, 30) else 5),
                                          f"D · alvo {smallest if smallest not in (None, 30) else 5}")]
    fig, axs = plt.subplots(2, 2, figsize=(10, 7), layout="constrained")
    for ax, (model, scenario, title) in zip(axs.flat, rows, strict=True):
        m = np.array(report[model][scenario]["confusion_true_by_predicted"])
        displayed = ax.imshow(m, cmap="Blues", vmin=0, vmax=28)
        for (i, j), number in np.ndenumerate(m):
            ax.text(j, i, str(number), ha="center", va="center", color="white" if number > 14 else "#172b44")
        ax.set_xticks(range(4), [*LABELS, "Inconclusivo"], fontsize=8, rotation=12)
        ax.set_yticks(range(3), LABELS, fontsize=8)
        ax.set(title=title, xlabel="Previsão", ylabel="Rótulo")
    fig.colorbar(displayed, ax=axs, shrink=.65, label="Janelas")
    fig.savefig(path, dpi=180)
    plt.close(fig)


def show_importance(models, path):
    grouped = {}
    for name in ("C", "D"):
        sums = {}
        for feature, value in models[name]["impurity_importance_desc"].items():
            base = feature.split("__")[0]
            sums[base] = sums.get(base, 0.) + value
        grouped[name] = sums
    order = sorted(grouped["D"], key=grouped["D"].get)
    fig, ax = plt.subplots(figsize=(9, 4.9), layout="constrained")
    ticks = np.arange(len(order))
    for name, offset in (("C", -.18), ("D", .18)):
        ax.barh(ticks + offset, [grouped[name][key] for key in order], height=.35,
                color=COLORS[name], label=name)
    ax.set_yticks(ticks, [key.replace("_", " ") for key in order], fontsize=8)
    ax.set(xlabel="Importância por impureza, soma dos quatro agregados")
    ax.grid(axis="x", alpha=.22)
    ax.legend()
    fig.savefig(path, dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--output", type=Path, help="Pasta nova para os gráficos.")
    args = parser.parse_args()
    results = json.loads((args.run / "metrics.json").read_text(encoding="utf8"))
    output = args.output or args.run / "plots"
    output.mkdir()
    show_curves(results["evaluation"], output / "curvas.png")
    show_confusion(results["evaluation"], results["decision"]["minimum_acceptable_rate"], output / "matrizes.png")
    show_importance(results["model_receipts"], output / "importancia.png")


if __name__ == "__main__":
    main()
