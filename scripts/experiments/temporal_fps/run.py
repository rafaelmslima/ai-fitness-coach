"""Gera o estudo offline apenas sobre treino/validação congelados."""

import argparse
from importlib.metadata import version
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[3]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from src.data.acquisition import digest
from src.experiments.temporal_fps.data import audit, protected_hashes
from src.experiments.temporal_fps.representation import SCENARIOS, SEED, calibrate_fixed, sample_indices
from src.experiments.temporal_fps.study import (
    PROTOCOL, VARIANTS, baseline, counting_diagnostic, dataset, decision, evaluate, fit, prefix_audit,
    redundancy_and_extrema, timing_summary,
)
from src.models.first_experiment import RF_PARAMS


def save(path, data):
    with path.open("x", encoding="utf8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Raiz local com o acervo já provisionado.")
    parser.add_argument("--output", type=Path, required=True, help="Pasta nova em .local/ nesta worktree.")
    args = parser.parse_args()
    started = perf_counter()
    out = args.output.resolve()
    if not out.is_relative_to(ROOT / ".local"):
        parser.error("Use uma pasta ignorada sob .local/ nesta worktree.")
    out.mkdir(parents=True, exist_ok=False)
    clips, tables, frozen, inventory = audit(args.source, ROOT)
    protocol_hash = digest(ROOT / PROTOCOL)
    save(out / "pre_fit_receipt.json", {"protocol_sha256": protocol_hash, "seed": SEED, "rf_parameters": RF_PARAMS,
         "train_people": sorted({c.participant for c in clips if c.group == "train"}),
         "validation_people": sorted({c.participant for c in clips if c.group == "validation"}),
         "variants": list(VARIANTS), "test_tensors_loaded": False, "python": sys.version.split()[0],
         "packages": {p: version(p) for p in ("numpy", "opencv-contrib-python", "scikit-learn", "joblib", "matplotlib")},
         "code_sha256": {f: digest(ROOT / f) for f in (
             "src/experiments/temporal_fps/data.py", "src/experiments/temporal_fps/representation.py",
             "src/experiments/temporal_fps/study.py", "scripts/experiments/temporal_fps/run.py")}})
    save(out / "inventory.json", inventory)
    sampling = {(c.segment, s): sample_indices(c.times, c.duration, s, c.segment) for c in clips for s in SCENARIOS}
    fixed = calibrate_fixed([c for c in clips if c.group == "train"])
    cache = {}
    evaluations = {"A": baseline(frozen, tables["validation"])}
    models, redundancy = {}, None
    for label, variant in VARIANTS.items():
        prep = perf_counter()
        rows = dataset(clips, variant, sampling, fixed, cache)
        elapsed = perf_counter() - prep
        if label == "primary":
            for group, table in tables.items():
                expected = {(str(seg), int(a), int(b)) for seg, a, b in zip(
                    table["segment_id"], table["frame_start"], table["frame_end"], strict=True)}
                for scenario in SCENARIOS:
                    actual = {(row["segment"], row["first"], row["last"]) for row in rows
                              if row["group"] == group and row["scenario"] == scenario}
                    if actual != expected:
                        raise ValueError("Denominador de 1 s divergiu da divisão histórica.")
            redundancy = redundancy_and_extrema(rows)
        names = ("C", "D") if label == "primary" else (f"D_{label}",)
        for name in names:
            rf, details = fit(rows, variant, name, out, native_only=name == "C")
            details["seconds_construction"] = elapsed
            models[name] = details
            evaluations[name] = evaluate(rows, rf, details["schema"])
            print(f"{name}: treino {details['train_rows']}; validação {evaluations[name]['native']['n']}", flush=True)
    prefix = prefix_audit(clips, sampling, fixed, cache)
    counter = counting_diagnostic(clips, sampling, ROOT)
    if protected_hashes(args.source, ROOT) != inventory["protected"] or digest(ROOT / PROTOCOL) != protocol_hash:
        raise ValueError("Artefatos protegidos ou protocolo mudaram durante a execução.")
    save(out / "feature_schemas.json", {name: details["schema"] for name, details in models.items()})
    save(out / "metrics.json", {
        "stage": "A", "baseline_B": "pending_em13_em14_review", "model_receipts": models,
        "sampling": timing_summary(clips, sampling), "evaluation": evaluations,
        "decision": decision(evaluations), "redundancy_and_extrema": redundancy, "prefix": prefix,
        "counter": counter, "seconds_total": perf_counter() - started})


if __name__ == "__main__":
    main()
