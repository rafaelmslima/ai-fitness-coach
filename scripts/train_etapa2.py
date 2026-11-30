"""Executa freeze, train, validate e test da comparação offline da Etapa 2."""

from argparse import ArgumentParser, SUPPRESS
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter, sleep

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier

from src.models import cnn_experiment as cnn
from src.models import etapa2_experiment as exp
from src.models.inference import load_classifier, validate_matrix

RF_MODELS = ("rf_v2_mmfit", "rf_v2")
CNN_MODELS = ("cnn_v2_mmfit", "cnn_v2")
CREATE_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def training_subset(table, name):
    return table["source"] == "mmfit" if name.endswith("_mmfit") else np.ones(len(table["y"]), dtype=bool)


def model_path(out, name, seed=None):
    return out / "models" / (f"{name}_{seed}.pt" if seed is not None else f"{name}.joblib")


def cached_assembly(root, out, phase, receipt, workers):
    target = out / f"{phase}_windows.npz"
    meta = out / f"{phase}_assembly.json"
    if target.exists() or meta.exists():
        stats = exp.read_json(meta)
        if any(stats[k] != v for k, v in receipt.items()) or exp.digest(target) != stats["cache_sha256"]:
            raise ValueError(f"Cache {phase} não corresponde ao manifesto.")
        return cnn.read_npz(target), stats
    table, stats = exp.assemble(root, phase, workers)
    cnn.save_npz(target, table)
    stats.update(receipt, cache_sha256=exp.digest(target))
    exp.json_write(meta, stats)
    return table, stats


def train_rf(out, table):
    timing = {}
    for name in RF_MODELS:
        mask = training_subset(table, name)
        X, y = table["X"][mask], table["y"][mask]
        if set(y) != set(exp.CLASSES):
            raise ValueError(f"Alguma classe está ausente do treino {name}.")
        start = perf_counter()
        model = RandomForestClassifier(**exp.RF_PARAMS).fit(X, y)
        elapsed = perf_counter()-start
        serial = RandomForestClassifier(**(exp.RF_PARAMS | {"n_jobs": 1})).fit(X, y)
        fields = ("children_left", "children_right", "feature", "threshold", "value")
        identical = all(
            all(np.array_equal(getattr(a.tree_, key), getattr(b.tree_, key)) for key in fields)
            for a, b in zip(model.estimators_, serial.estimators_, strict=True)
        )
        if not identical:
            raise ValueError("O paralelismo alterou as árvores em relação a n_jobs=1.")
        path = model_path(out, name)
        with path.open("xb") as stream:
            joblib.dump(model, stream)
        timing[name] = {"train_seconds": elapsed, "windows": len(y), "parallel_vs_serial_identical_trees": identical}
        print(f"{name}: {len(y)} janelas, {elapsed:.2f} s, árvores idênticas a n_jobs=1.", flush=True)
    exp.json_write(out / "rf_train.json", timing)
    return timing


def setup_torch():
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    return torch


def cnn_train(out, name, seed, standalone):
    torch = setup_torch()
    table = cnn.read_npz(out / "train_windows.npz")
    mask = training_subset(table, name)
    y, sequences = cnn.encode(table["y"][mask]), table["sequences"][mask]
    if set(y) != {0, 1, 2}:
        raise ValueError(f"Classe ausente em {name}.")
    mean, std = cnn.standardize_stats(sequences)
    x = cnn.prepare_input(sequences, mean, std)
    model, elapsed, loss = cnn.train_one(x, y, seed)
    checksum = hashlib.sha256()
    for key, array in model.state_dict().items():
        checksum.update(key.encode())
        checksum.update(array.numpy().tobytes())
    sha = checksum.hexdigest()
    info = {"train_seconds": elapsed, "final_loss": loss, "windows": len(y), "tensor_sha256": sha}
    path = model_path(out, name, seed)
    if standalone:
        parallel = exp.read_json(path.with_suffix(".json"))
        if sha != parallel["tensor_sha256"]:
            raise ValueError(f"Execução isolada divergiu de {name}, semente {seed}.")
        exp.json_write(path.with_suffix(".standalone.json"), dict(info, identical=True))
    else:
        with path.open("xb") as stream:
            torch.save({"state_dict": model.state_dict(), "mean": torch.from_numpy(mean),
                        "std": torch.from_numpy(std), "seed": seed}, stream)
        exp.json_write(path.with_suffix(".json"), info)
    print(f"{name} seed {seed}: {elapsed:.2f} s, loss={loss:.5f}, {sha}", flush=True)


def launch_cnn(python, out, tasks, maximum):
    active, workers = [], 0
    queued = list(tasks)
    last = perf_counter()
    while queued or active:
        pending = []
        for child, ident in active:
            result = child.poll()
            if result is None:
                pending.append((child, ident))
            elif result != 0:
                raise RuntimeError(f"Treino CNN {ident} terminou com código {result}.")
        active = pending
        free = exp.memory_available()
        while queued and len(active) < maximum and (not active or free >= 2*exp.GB + 384*1024**2):
            name, seed, standalone = queued.pop(0)
            suffix = "_isolated" if standalone else ""
            ident = f"{name}_{seed}{suffix}"
            with (out / "models" / f"{ident}.log").open("a", encoding="utf-8") as log:
                command = [str(python), "-X", "utf8", __file__, "--cnn-worker", name, "--seed", str(seed),
                           "--internal-output", str(out)]
                if standalone:
                    command.append("--standalone")
                child = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, creationflags=CREATE_FLAGS)
            active.append((child, ident))
            free -= 384*1024**2
            workers = max(workers, len(active))
        if active:
            sleep(3)
    return {"peak_workers": workers, "wall_seconds": perf_counter()-last}


def train(root, out, receipt, args):
    start = perf_counter()
    manifest_path = out / "trained.json"
    if manifest_path.exists():
        raise FileExistsError("Fase train já concluída.")
    (out / "models").mkdir(parents=True, exist_ok=True)
    table, stats = cached_assembly(root, out, "train", receipt, args.workers)
    rf_path = out / "rf_train.json"
    rf = exp.read_json(rf_path) if rf_path.exists() else train_rf(out, table)
    tasks = [(name, seed, False) for name in CNN_MODELS for seed in exp.SEEDS
             if not model_path(out, name, seed).with_suffix(".json").exists()]
    parallel = launch_cnn(args.cnn_python, out, tasks, args.cnn_workers)
    checks = [(name, 0, True) for name in CNN_MODELS
              if not model_path(out, name, 0).with_suffix(".standalone.json").exists()]
    isolated = launch_cnn(args.cnn_python, out, checks, 1)
    runs = {name: {str(seed): exp.read_json(model_path(out, name, seed).with_suffix(".json"))
                   for seed in exp.SEEDS} for name in CNN_MODELS}
    receipts = {name: exp.read_json(model_path(out, name, 0).with_suffix(".standalone.json"))
                for name in CNN_MODELS}
    files = [model_path(out, name) for name in RF_MODELS]
    files += [model_path(out, name, seed) for name in CNN_MODELS for seed in exp.SEEDS]
    files += [out / "train_windows.npz", out / "train_assembly.json"]
    exp.json_write(manifest_path, dict(receipt, model_sha256=exp.file_hashes(out, [p.relative_to(out) for p in files]),
                   rf=rf, cnn=runs, cnn_parallel=parallel, cnn_isolated=isolated, standalone_checks=receipts,
                   windows=stats["count"], wall_seconds=perf_counter()-start))


def cnn_predict(out, stage):
    torch = setup_torch()
    windows = cnn.read_npz(out / f"{stage}_windows.npz")
    probabilities, times = {}, {}
    for name in CNN_MODELS:
        times[name] = {}
        for seed in exp.SEEDS:
            blob = torch.load(model_path(out, name, seed), map_location="cpu", weights_only=True)
            model = cnn.make_network()
            model.load_state_dict(blob["state_dict"])
            model.eval()
            start = perf_counter()
            x = cnn.prepare_input(windows["sequences"], blob["mean"].numpy(), blob["std"].numpy())
            with torch.no_grad():
                many = [torch.softmax(model(torch.from_numpy(x[i:i+512])), dim=1).numpy()
                        for i in range(0, len(x), 512)]
            probabilities[f"{name}_{seed}"] = np.concatenate(many).astype(float)
            times[name][str(seed)] = perf_counter()-start
    cnn.save_npz(out / f"{stage}_cnn_probabilities.npz", probabilities)
    exp.json_write(out / f"{stage}_cnn_times.json", times)


def predict(out, stage, table, cnn_python):
    probs, times, parity = {}, {}, {}
    frozen = load_classifier(exp.REPO / exp.RF_V1)
    X = validate_matrix(table["X"], exp.FEATURE_COLUMNS, frozen.schema)
    for name in ("rf_v1", *RF_MODELS):
        model = frozen.estimator if name == "rf_v1" else joblib.load(model_path(out, name))
        model.set_params(n_jobs=-1)
        start = perf_counter()
        labels = model.predict(X)
        parallel = exp.align_probabilities(model.predict_proba(X), model.classes_)
        times[name] = perf_counter()-start
        model.set_params(n_jobs=1)
        serial = exp.align_probabilities(model.predict_proba(X), model.classes_)
        delta = float(np.max(np.abs(parallel-serial)))
        serial_labels = model.predict(X)
        different = labels != serial_labels
        gaps = np.sort(serial, axis=1)[:, -1] - np.sort(serial, axis=1)[:, -2]
        if np.any(gaps[different] > 1e-13) or delta > 1e-13:
            raise ValueError(f"n_jobs alterou as previsões de {name} fora do empate numérico ({delta}).")
        probs[name] = parallel
        # O argmax do scikit-learn usa a ordem alfabética de classes em empate exato.
        # Para RF, preservamos essa decisão, sem alterar nenhuma probabilidade publicada.
        predicted = cnn.encode(serial_labels)
        tied = parallel.argmax(axis=1) != predicted
        if tied.any():
            probs[f"{name}_decision"] = predicted
        parity[name] = {"equal_predictions": bool(not different.any()), "max_abs_prob_delta": delta,
                        "tie_windows": int(tied.sum()), "numeric_disagreements": int(different.sum())}
    start = perf_counter()
    with (out / f"{stage}_cnn_predict.log").open("a", encoding="utf-8") as log:
        subprocess.run([str(cnn_python), "-X", "utf8", __file__, "--cnn-predict", stage,
                        "--internal-output", str(out)], check=True, stdout=log, stderr=subprocess.STDOUT,
                       creationflags=CREATE_FLAGS)
    times.update(exp.read_json(out / f"{stage}_cnn_times.json"))
    times["cnn_total_wall_seconds"] = perf_counter()-start
    probs.update(cnn.read_npz(out / f"{stage}_cnn_probabilities.npz"))
    for name in CNN_MODELS:
        probs[name] = np.mean([probs[f"{name}_{seed}"] for seed in exp.SEEDS], axis=0)
    cnn.save_npz(out / f"{stage}_predictions.npz",
                 {**{k: v for k, v in table.items() if k not in ("X", "sequences")}, **probs})
    return probs, times, parity


def scored(tables, probabilities, *, include_pairs):
    results = {}
    for part, mask, group, t3 in tables:
        table = {k: v[mask] for k, v in probabilities["table"].items()}
        models, decisions = {}, {}
        for model in exp.MODEL_ORDER:
            probs = probabilities[model][mask]
            declared = probabilities.get(f"{model}_decision")
            declared = None if declared is None else declared[mask]
            models[model] = exp.summarize_prediction(table, probs, group=group, t3=t3, declared=declared)
            if group:
                grouped, predictions = exp.grouped_vote(table, probs, declared)
                decisions[model] = predictions
            else:
                grouped = table
                decisions[model] = probs.argmax(axis=1) if declared is None else declared
            if model in CNN_MODELS:
                runs = {str(seed): exp.summarize_prediction(table, probabilities[f"{model}_{seed}"][mask],
                                                           group=group, t3=t3) for seed in exp.SEEDS}
                models[model]["seeds"] = runs
                for key in ("macro_f1", "accuracy"):
                    values = [run[key] for run in runs.values()]
                    models[model][f"{key}_mean"] = float(np.mean(values))
                    models[model][f"{key}_std"] = float(np.std(values, ddof=0))
        results[part] = {"models": models, "classes": list(exp.CLASSES)}
        if include_pairs:
            results[part]["paired"] = exp.paired_analysis(grouped, decisions, t3=t3, bootstrap=part != "T1")
    return results


def verified_models(out, receipt):
    trained = exp.read_json(out / "trained.json")
    if any(trained[k] != v for k, v in receipt.items()) or exp.file_hashes(out, trained["model_sha256"]) != trained["model_sha256"]:
        raise ValueError("Artefato treinado ou manifesto mudou após o treino.")
    return trained


def validate(root, out, receipt, args):
    verified_models(out, receipt)
    path = out / "validation.json"
    if path.exists():
        raise FileExistsError("Validação já registrada.")
    table, stats = cached_assembly(root, out, "validate", receipt, args.workers)
    probs, times, parity = predict(out, "validate", table, args.cnn_python)
    panels = [("validation", np.ones(len(table["y"]), dtype=bool), False, False)]
    panels += [(source, table["source"] == source, False, source == "mendeley") for source in ("mmfit", "mendeley")]
    scores = scored(panels, dict(probs, table=table), include_pairs=False)
    exp.json_write(path, dict(receipt, trained_sha256=exp.digest(out / "trained.json"),
                             metrics=scores, assembly=stats, prediction_seconds=times, rf_parity=parity))


def test(root, out, manifest, receipt, args):
    started = perf_counter()
    trained = verified_models(out, receipt)
    validation = exp.read_json(out / "validation.json")
    if (any(validation[k] != v for k, v in receipt.items())
            or validation["trained_sha256"] != exp.digest(out / "trained.json")):
        raise ValueError("A validação precisa corresponder aos modelos congelados.")
    exp.json_write(out / "test_started.json", dict(receipt, started_at_utc=exp.utcnow(),
                   trained_sha256=validation["trained_sha256"], validation_sha256=exp.digest(out / "validation.json")))
    legacy, consistency = exp.historical_t1(root, manifest)
    print(f"T1: {consistency['windows']} janelas, delta máximo {consistency['max_abs_diff_vs_cnn_v1']:.3g}.", flush=True)
    fresh, stats = exp.assemble(root, "test", args.workers)
    table = {key: np.concatenate((legacy[key], fresh[key])) for key in legacy}
    cnn.save_npz(out / "test_windows.npz", table)
    probs, times, parity = predict(out, "test", table, args.cnn_python)
    sources = table["source"]
    panels = [("T1", sources == "mmfit_reviewed", False, False),
              ("T2_window", sources == "mmfit", False, False), ("T2_series", sources == "mmfit", True, False),
              ("T3_window", sources == "mendeley", False, True), ("T3_video", sources == "mendeley", True, True)]
    metrics = scored(panels, dict(probs, table=table), include_pairs=True)
    deltas = {part: value["paired"]["rf_v2_vs_rf_v1"]["delta_f1"] for part, value in metrics.items()}
    acceptance = manifest["acceptance"]
    decision = (deltas["T3_video"] > acceptance["T3_video_min_delta_exclusive"]
                and all(deltas[panel] >= acceptance[f"{panel}_min_delta"]
                        for panel in ("T2_window", "T2_series"))
                and deltas["T1"] >= acceptance["T1_window_min_delta"])
    result = dict(receipt, trained=trained, validation=validation, tests=metrics,
                  train_assembly=exp.read_json(out / "train_assembly.json"),
                  test_assembly=stats, consistency=consistency, prediction_seconds=times, rf_parity=parity,
                  decision={"recommend_rf_v2": decision, "delta_rf_v2_vs_rf_v1": deltas},
                  test_wall_seconds=perf_counter()-started, number_of_final_evaluations=1)
    exp.json_write(out / "results.json", result)
    from src.models.etapa2_report import write_report

    write_report(exp.read_json(out / "results.json"))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("freeze", "train", "validate", "test"))
    parser.add_argument("--data-root", type=Path)
    parser.add_argument("--cnn-python", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 15), default=12)
    parser.add_argument("--cnn-workers", type=int, choices=range(1, 11), default=5)
    parser.add_argument("--cnn-worker", choices=CNN_MODELS, help=SUPPRESS)
    parser.add_argument("--cnn-predict", choices=("validate", "test"), help=SUPPRESS)
    parser.add_argument("--internal-output", type=Path, help=SUPPRESS)
    parser.add_argument("--seed", type=int, choices=exp.SEEDS, help=SUPPRESS)
    parser.add_argument("--standalone", action="store_true", help=SUPPRESS)
    args = parser.parse_args()
    if args.cnn_worker:
        cnn_train(args.internal_output.resolve(), args.cnn_worker, args.seed, args.standalone)
        return
    if args.cnn_predict:
        cnn_predict(args.internal_output.resolve(), args.cnn_predict)
        return
    if args.phase is None or args.data_root is None:
        parser.error("Informe --phase e --data-root.")
    root = args.data_root.resolve()
    if args.phase == "freeze":
        exp.freeze(root)
        return
    if args.cnn_python is None or not args.cnn_python.is_file():
        parser.error("Informe o executável CPU de .venv-cnn em --cnn-python.")
    manifest, receipt = exp.verify_frozen(root)
    out = root / exp.OUT
    if out.resolve() != out:
        raise ValueError("Saída redirecionada.")
    out.mkdir(parents=True, exist_ok=True)
    if args.phase == "train":
        train(root, out, receipt, args)
    elif args.phase == "validate":
        validate(root, out, receipt, args)
    else:
        test(root, out, manifest, receipt, args)


if __name__ == "__main__":
    main()
