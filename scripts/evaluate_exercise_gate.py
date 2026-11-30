"""Medição offline. Calibra em cinco treinos e só então abre a medição."""

from argparse import ArgumentParser
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from scripts.extract_full_workouts import (  # noqa: E402
    CALIBRATION, FPS, LONG_SIDE, MEASUREMENT, MODEL_SHA256, OUTPUT, fingerprint, guard, input_path,
)
from src.live import engine, session  # noqa: E402
from src.live.rest_detector import load_config, motion_score  # noqa: E402
from src.models.inference import load_classifier  # noqa: E402
from src.models.video_engine import CLASSES, DEFAULT_MODEL, classify_pose_arrays  # noqa: E402

FILTERS = ("F0", "A", "C", "D", "C∧D")
MIN_SERIES_RETENTION = .95
PIPELINE_FILES = (
    "src/live/session.py", "src/live/engine.py", "src/live/rest_detector.py",
    "src/models/video_engine.py", "src/models/temporal_grid.py", "src/features/extraction.py",
    "src/pose/quality.py", "src/counting/counter_v2.py", "models/rest_detector_v1.json",
    "scripts/evaluate_exercise_gate.py", "scripts/extract_full_workouts.py",
)


@dataclass(frozen=True)
class Span:
    start: int
    stop: int  # exclusive
    exercise: str | None = None
    reps: int | None = None


@dataclass
class Candidate:
    start: int
    stop: int
    exercise: str
    repetitions: int | None
    votes: dict
    features: np.ndarray


def load_workout(root, workout):
    guard((workout,))
    path = root / OUTPUT / "landmarks" / f"{workout}.npz"
    if path.resolve() != path:
        raise ValueError(f"Arquivo de pose redirecionado: {path}.")
    with np.load(path, allow_pickle=False) as data:
        identity = str(data["workout"])
        guard((identity,))
        if (identity, int(data["fps"]), int(data["long_side"]), str(data["model_sha256"])) != (
            workout, FPS, LONG_SIDE, MODEL_SHA256,
        ):
            raise ValueError(f"Proveniência de extração divergente em {path}.")
        video = input_path(root, workout, "rgb.mp4").stat()
        if (int(data["source_bytes"]), int(data["source_mtime_ns"])) != (video.st_size, video.st_mtime_ns):
            raise ValueError(f"Fonte de vídeo mudou desde a extração de {workout}.")
        arrays = {k: data[k] for k in ("landmarks", "world_landmarks", "pose_detected", "timestamp_msec_raw")}
        n = len(arrays["pose_detected"])
        if (n < FPS or arrays["landmarks"].shape != (n, 33, 5)
                or arrays["world_landmarks"].shape != (n, 33, 5)
                or not np.array_equal(data["frame_index"], np.arange(n))
                or not np.array_equal(arrays["timestamp_msec_raw"], np.arange(n) * 1000 / FPS)):
            raise ValueError(f"Sequência de pose incompleta em {path}.")
        shape = int(data["width"]), int(data["height"])
        elapsed = float(data["extraction_seconds"])
    with input_path(root, workout, "labels.csv").open(encoding="utf-8", newline="") as stream:
        labels = sorted(
            (Span(int(a), int(b) + 1, name, int(n_reps)) for a, b, n_reps, name in csv.reader(stream)),
            key=lambda row: row.start,
        )
    previous = 0
    for row in labels:
        if not previous <= row.start < row.stop <= n:
            raise ValueError(f"Rótulo sobreposto ou fora do vídeo em {workout}: {row}.")
        previous = row.stop
    return arrays, shape, labels, elapsed


def check_existing_segment(root, workout, arrays, shape):
    """Compara XY após um segundo de aquecimento do tracker reiniciado."""
    guard((workout,))
    path = root / "data/processed/rest_detector/landmarks" / f"{workout}_act00.npz"
    if path.resolve() != path:
        raise ValueError(f"Segmento de controle redirecionado: {path}.")
    with np.load(path, allow_pickle=False) as data:
        identity = str(data["workout"])
        guard((identity,))
        if identity != workout or (int(data["width"]), int(data["height"])) != shape:
            raise ValueError(f"Proveniência divergente no segmento de {workout}.")
        old = data["landmarks"][FPS:]
        start = int(data["start"]) + FPS
    observed = arrays["landmarks"][start:start + len(old)]
    comparable = np.isfinite(observed[..., :2]).all(axis=-1) & np.isfinite(old[..., :2]).all(axis=-1)
    comparable &= (observed[..., 3] >= .5) & (old[..., 3] >= .5)
    delta = np.linalg.norm(observed[..., :2] - old[..., :2], axis=-1)[comparable]
    if not delta.size:
        raise ValueError(f"Sem landmarks comparáveis no controle de {workout}.")
    return {"file": path.name, "warmup_frames_removed": FPS, "pairs": len(delta),
            "median_xy": float(np.median(delta)), "p95_xy": float(np.quantile(delta, .95)),
            "passed": bool(np.median(delta) <= .01 and np.quantile(delta, .95) <= .03)}


def full_spans(labels, end):
    start = 0
    for row in labels:
        if start < row.start:
            yield Span(start, row.start)
        yield row
        start = row.stop
    if start < end:
        yield Span(start, end)


class Replay(session.LiveSession):
    def __init__(self, *args):
        super().__init__(*args)
        self.candidates = []
        self.classification = None

    def _reanalyze(self, _time):
        pass  # Prévia da tela; o fechamento continua usando o método real.

    @staticmethod
    def _pose_message(_detected, _landmarks):
        return None  # A serialização para o navegador não participa da decisão.

    def _close_set(self, end_t):
        moving = self._moving_since
        count = len(self._sets)
        self.classification = None
        super()._close_set(end_t)
        if len(self._sets) > count:
            row = self._sets[-1]
            observed = self.classification
            self.candidates.append(Candidate(
                max(0, math.ceil(moving * FPS / 1000 - 1e-7)),
                math.floor(end_t * FPS / 1000 + 1e-7) + 1,
                row["exercise"], row["repetitions"], dict(observed.votes),
                np.asarray([w["features"] for w in observed.windows if w["eligible"]], dtype=float),
            ))


def replay(arrays, span, shape, predictor, rest):
    times = arrays["timestamp_msec_raw"][span.start:span.stop]
    blank = np.zeros((shape[1], shape[0], 3), dtype=np.uint8)
    poses = iter(zip(arrays["pose_detected"][span.start:span.stop], arrays["landmarks"][span.start:span.stop],
                     arrays["world_landmarks"][span.start:span.stop]))
    live = Replay(lambda *_: next(poses), predictor, rest)

    def capture_classification(*args, **kwargs):
        live.classification = classify_pose_arrays(*args, **kwargs)
        return live.classification

    limit = max(session.MAX_SESSION_MS, float(times[-1] - times[0]))
    with (patch.multiple(session, result_arrays=lambda x: x, to_rgb=lambda x: x, MAX_SESSION_MS=limit),
          patch.object(session.cv2, "imdecode", new=lambda *_: blank),
          patch.object(engine, "classify_pose_arrays", new=capture_classification)):
        for time_ms in times:
            messages = live.on_frame(float(time_ms), b"")
            if any(msg["type"] == "error" for msg in messages):
                raise RuntimeError(messages)
        live.stop()
    assert live.stats["frames"] == len(times)
    return live.candidates


def labeled_span(candidate, labels):
    spans = [max(0, min(candidate.stop, row.stop) - max(candidate.start, row.start)) for row in labels]
    if not spans:
        return None, 0
    index = int(np.argmax(spans))
    return (index, spans[index]) if 2 * spans[index] >= candidate.stop - candidate.start else (None, 0)


def training_windows(arrays, span, shape, predictor, rest):
    length = span.stop - span.start
    if length < FPS:
        return []
    selected = {k: v[span.start:span.stop] for k, v in arrays.items()}
    times = selected["timestamp_msec_raw"]
    selected.update(frame_index=np.arange(length), timestamp_ms=np.rint(times - times[0]).astype(np.int64))
    outcome = classify_pose_arrays(selected, *shape, predictor)
    rows = []
    for window in outcome.windows:
        if not window["eligible"]:
            continue
        if span.exercise is None:
            subset = selected["landmarks"][window["frame_start"]:window["frame_end"] + 1]
            score = motion_score(subset, *shape, rest)
            if score is None or score < rest.threshold:
                continue
        rows.append((window["features"], int(span.exercise in CLASSES)))
    return rows


def prepare(root, workout, predictor, rest, *, calibration):
    arrays, shape, labels, elapsed = load_workout(root, workout)
    n = len(arrays["pose_detected"])
    parity = check_existing_segment(root, workout, arrays, shape)
    print(f"{workout}: paridade de pose {parity}", flush=True)
    if not parity["passed"]:
        raise ValueError(f"{workout}: diferença XY supera a tolerância de paridade registrada.")
    continuous = replay(arrays, Span(0, n), shape, predictor, rest)
    segmented, windows = [], []
    for span in full_spans(labels, n):
        segmented.extend(replay(arrays, span, shape, predictor, rest))
        if calibration:
            windows.extend(training_windows(arrays, span, shape, predictor, rest))
    print(f"{workout}: {len(continuous)} candidatas contínuas, {len(segmented)} segmentadas.", flush=True)
    return {"labels": labels, "continuous": continuous, "segmented": segmented, "training": windows,
            "seconds": n / FPS, "extraction_seconds": elapsed, "landmark_parity": parity}


def train(workouts):
    rows = [row for workout in workouts for row in workout["training"]]
    X = np.asarray([x for x, _ in rows])
    y = np.asarray([y for _, y in rows])
    if X.ndim != 2 or X.shape[1] != 36 or set(y) != {0, 1}:
        raise ValueError("O treino do gate exige as 36 features e as duas classes.")
    model = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=3000))
    return model.fit(X, y), {"total": len(y), "positive": int(y.sum()), "negative": int((1-y).sum())}


def score(model, candidate):
    return float(np.mean(model.predict(candidate.features) == 1)) if len(candidate.features) else None


def pick_tau(positives, negatives):
    if not positives or not negatives:
        raise ValueError("A calibração por série exige candidatas reais e falsas.")
    thresholds = {0.0, 1.0} | {x for x in positives + negatives if x is not None}
    eligible = []
    for tau in sorted(thresholds):
        tpr = sum(x is not None and x >= tau for x in positives) / len(positives)
        tnr = sum(x is None or x < tau for x in negatives) / len(negatives)
        if tpr >= MIN_SERIES_RETENTION:
            eligible.append({"tau": tau, "tpr": tpr, "tnr": tnr, "balanced_accuracy": (tpr + tnr) / 2,
                             "positives": len(positives), "negatives": len(negatives)})
    if not eligible:
        raise ValueError("Nenhum tau satisfaz a retenção exigida na calibração.")
    return max(eligible, key=lambda row: (row["balanced_accuracy"], row["tau"]))


def cross_validation(data):
    cv, positives, negatives = {}, [], []
    for held in CALIBRATION:
        model, _ = train([workout for name, workout in data.items() if name != held])
        workout = data[held]
        labels = workout["labels"]
        scores = {kind: [score(model, c) for c in workout[kind]] for kind in ("continuous", "segmented")}
        cv[held] = scores
        best = {}
        for c, fraction in zip(workout["continuous"], scores["continuous"]):
            index, _ = labeled_span(c, labels)
            if index is not None and labels[index].exercise in CLASSES:
                best[index] = max(best.get(index, -1), fraction if fraction is not None else -1)
            else:
                negatives.append(fraction)
        positives.extend(x if x >= 0 else None for x in best.values())
    return pick_tau(positives, negatives), cv


def metrics(candidates, fractions, labels, tau):
    total = sum(row.exercise in CLASSES for row in labels)
    tagged = [(c, fraction, *labeled_span(c, labels)) for c, fraction in zip(candidates, fractions, strict=True)]
    output = {}
    for name in FILTERS:
        kept = []
        for c, frac, index, overlap in tagged:
            c_ok = sum(c.votes.values()) >= 2 and 3 * max(c.votes.values(), default=0) >= 2 * sum(c.votes.values())
            d_ok = frac is not None and frac >= tau
            if name == "F0" or (name == "A" and c.repetitions is not None and c.repetitions >= 1) or (
                name == "C" and c_ok) or (name == "D" and d_ok) or (name == "C∧D" and c_ok and d_ok):
                kept.append((c, index, overlap))
        product, matched = set(), {}
        false_other = false_interval = wrong = duplicate = 0
        for c, index, overlap in kept:
            if index is None:
                false_interval += 1
            elif labels[index].exercise not in CLASSES:
                false_other += 1
            else:
                product.add(index)
                if c.exercise != labels[index].exercise:
                    wrong += 1
                else:
                    duplicate += index in matched
                    if index not in matched or overlap > matched[index][0]:
                        matched[index] = (overlap, c.repetitions)
        errors = [abs(reps - labels[index].reps) for index, (_, reps) in matched.items() if reps is not None]
        output[name] = dict(product_total=total, product_kept=len(product), correct=len(matched), listed=len(kept),
                            false_other=false_other, false_interval=false_interval, wrong_exercise=wrong,
                            extra_correct_fragments=duplicate, count_exact=errors.count(0), count_numeric=len(errors),
                            count_unavailable=len(matched)-len(errors), count_absolute_error=sum(errors),
                            windows=sum(len(c.features) for c, _, _ in kept))
    return output


def results_for(data, scores, tau):
    output = {}
    for kind in ("continuous", "segmented"):
        per_workout = {}
        for name, w in data.items():
            per_workout[name] = {"video_seconds": w["seconds"], "extraction_seconds": w["extraction_seconds"],
                                 "landmark_parity": w["landmark_parity"],
                                 "filters": metrics(w[kind], scores[name][kind], w["labels"], tau)}
        total = {f: {k: sum(row["filters"][f][k] for row in per_workout.values())
                     for k in next(iter(per_workout.values()))["filters"][f]} for f in FILTERS}
        for filters in [total] + [row["filters"] for row in per_workout.values()]:
            for row in filters.values():
                row.update(
                    precision=row["correct"] / row["listed"] if row["listed"] else None,
                    mae=row["count_absolute_error"] / row["count_numeric"] if row["count_numeric"] else None,
                )
        output[kind] = {"workouts": per_workout, "total": total,
                        "video_seconds": sum(w["video_seconds"] for w in per_workout.values()),
                        "extraction_seconds_sum": sum(w["extraction_seconds"] for w in per_workout.values())}
    return output


def decision(total):
    d, base = total["D"], total["F0"]
    false_base = base["false_other"] + base["false_interval"]
    false_d = d["false_other"] + d["false_interval"]
    retention = d["product_kept"] / d["product_total"] if d["product_total"] else None
    reduction = 1 - false_d / false_base if false_base else None
    recommend = retention is not None and retention >= MIN_SERIES_RETENTION and reduction is not None and reduction >= .80
    alternatives = [name for name, row in total.items() if row["product_kept"] >= .95 * row["product_total"]]
    alternative = min(alternatives, key=lambda name: total[name]["false_other"] + total[name]["false_interval"]) if alternatives else "F0"
    return {"retention": retention, "false_reduction": reduction, "recommend_D": recommend,
            "alternative": alternative}


def json_out(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def render(result):
    def percent(value):
        return "n/d" if value is None else f"{100*value:.1f}%".replace(".", ",")

    main = result["measurement"]["continuous"]["total"]
    d = main["D"]
    baseline = main["F0"]
    d_false = d["false_other"] + d["false_interval"]
    f0_false = baseline["false_other"] + baseline["false_interval"]
    lines = [
        "# Medição do gate de exercício ao vivo", "",
        "Experimento offline com o Random Forest, as features, o contador e o detector de repouso do produto.",
        "Os participantes 4, 7 e 9 ficaram reservados. A calibração usou w05, w11, w14, w16 e w19.",
        "O modelo logístico padronizado foi congelado antes de extrair w17 e w12.", "",
        f"- O limiar do gate é **{result['frozen']['tau']:.6f}**.",
        f"- O treino usou **{result['frozen']['training_windows']['total']}** janelas.",
        f"- D reteve **{percent(result['decision']['retention'])}** das séries reais na sessão contínua.",
        f"- D removeu **{percent(result['decision']['false_reduction'])}** das séries falsas de F0.", "",
        "A sessão usa o motor real com poses de arquivo a 30 Hz e mantém o corte de série de 120 s.",
        "Apenas o limite de sessão foi ampliado em memória para replay integral, e a prévia periódica foi desativada.",
        "A candidata recebe o rótulo com maior interseção se cobrir pelo menos metade de seus quadros.",
        "Cada série rotulada entra uma vez na retenção. A precisão divide as séries únicas com exercício certo",
        "pela lista inteira, incluindo duplicatas, classes erradas e candidatas falsas. Para comparar contagem,",
        "usa-se o trecho certo de maior interseção. Falsas são as candidatas associadas a outros exercícios ou intervalos.", "",
        "O limiar foi escolhido por validação deixando um treino de fora. A retenção para escolher o limiar",
        "é relativa às séries do produto alcançadas por F0 na calibração. A recomendação usa a retenção absoluta",
        "sobre todos os rótulos do produto da medição. Os negativos de intervalo exigiram score de movimento",
        "acima do limiar de repouso. Janelas de séries rotuladas entraram se elegíveis.", "",
    ]
    for split, label in (("measurement", "Medição congelada"), ("calibration", "Calibração fora da dobra (referência)")):
        for kind, caption in (("continuous", "Sessão contínua"), ("segmented", "Segmentos integrais")):
            group = result[split][kind]
            lines.extend([f"## {label} — {caption}", ""])
            for name, row in [("Total", {"filters": group["total"], "video_seconds": group["video_seconds"]}),
                              *group["workouts"].items()]:
                duration = f" ({row['video_seconds'] / 60:.2f} min de vídeo)" if "video_seconds" in row else ""
                lines.extend([f"### {name}{duration}", "",
                              "| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |",
                              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"])
                for f, m in row["filters"].items():
                    mae = f"{m['mae']:.2f}".replace(".", ",") if m["mae"] is not None else "n/d"
                    lines.append(
                        f"| {f} | {m['product_kept']}/{m['product_total']} | {m['correct']} | {m['false_other']} | "
                        f"{m['false_interval']} | {percent(m['precision'])} | {m['count_exact']}/{m['count_numeric']} | "
                        f"{mae} | {m['count_unavailable']} | {m['windows']} |"
                    )
                lines.append("")
    lines.extend([
        "## Leitura e limites", "",
        f"A extração somou {sum(result[s]['continuous']['extraction_seconds_sum'] for s in ('calibration', 'measurement')) / 60:.1f} minutos entre os processos.", "",
        "O ensaio anterior tinha até 12 séries e 12 intervalos limitados a 20 s por treino e cinco minutos",
        "contínuos de w17. Naquela amostra segmentada, D reteve 9/9 séries e deixou 1 das 39 falsas de F0.",
        f"Nas sessões inteiras de w17 e w12, D reteve {d['product_kept']}/{d['product_total']} séries",
        f"e deixou {d_false} das {f0_false} falsas de F0. Esses resultados usam amostras e modos de replay diferentes.", "",
        "Os intervalos misturam repouso, caminhada e manuseio de peso. Os outros sete exercícios representam",
        "apenas uma aproximação de movimentos desconhecidos. O replay de pose de arquivo não mede falhas de rede.",
        "As repetições do CSV descrevem séries inteiras. Um trecho parcial pode ter a classe certa com menos ciclos.", "",
        "Na extração contínua, o início do vídeo usa o mesmo detector dos recortes prévios, com o estado do tracker",
        "mantido pelo treino inteiro. A checagem de paridade usa XY visível em comum e exclui o primeiro segundo",
        "de aquecimento de cada controle independente. As medianas e os P95 por treino estão no JSON.", "",
        ("D atingiu os dois critérios de recomendação na sessão contínua."
         if result["decision"]["recommend_D"] else
         f"D ficou abaixo do critério de recomendação. A alternativa pelo critério de retenção é {result['decision']['alternative']}."), "",
        "Tabelas geradas de `data/processed/exercise_gate/results.json`.", "",
    ])
    return "\n".join(lines)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("calibration", "measurement"))
    parser.add_argument("--data-root", required=True, type=Path)
    args = parser.parse_args()
    root = args.data_root.resolve()
    output = root / OUTPUT
    if output.resolve() != output:
        parser.error("Saída redirecionada.")
    paths = {name: output / name for name in ("gate_v1.json", "gate_v1.joblib", "results.json")}
    if any(p.resolve() != p for p in paths.values()):
        parser.error("Recibo, modelo ou resultados redirecionados.")
    if args.phase == "calibration" and any(p.exists() for p in paths.values()):
        parser.error("Já há artefatos de calibração. Preserve-os.")
    started = perf_counter()
    predictor = load_classifier(DEFAULT_MODEL)
    feature_names = [item["name"] for item in predictor.schema["columns"]]
    rest = load_config()
    pipeline_hashes = {file: fingerprint(REPO / file) for file in PIPELINE_FILES}
    if args.phase == "calibration":
        guard(CALIBRATION)
        data = {w: prepare(root, w, predictor, rest, calibration=True) for w in CALIBRATION}
        selection, scores = cross_validation(data)
        final, counts = train(data.values())
        with paths["gate_v1.joblib"].open("xb") as stream:
            joblib.dump(final, stream)
        manifest = {
            "calibration_workouts": list(CALIBRATION), "measurement_workouts": list(MEASUREMENT),
            "feature_names": feature_names, "tau": selection["tau"], "loo": selection, "training_windows": counts,
            "model_sha256": fingerprint(paths["gate_v1.joblib"]), "rest_threshold": rest.threshold,
            "frozen_rf_sha256": fingerprint(DEFAULT_MODEL / "random_forest.joblib"),
            "pipeline_sha256": pipeline_hashes,
            "calibration_seconds": perf_counter() - started,
            "calibration": results_for(data, scores, selection["tau"]),
        }
        json_out(paths["gate_v1.json"], manifest)
        print(f"Gate congelado: {selection}.", flush=True)
        return

    if paths["results.json"].exists():
        parser.error("Resultados existentes. Preserve-os.")
    manifest = json.loads(paths["gate_v1.json"].read_bytes())
    guard(manifest["calibration_workouts"] + manifest["measurement_workouts"])
    if (tuple(manifest["calibration_workouts"]) != CALIBRATION or tuple(manifest["measurement_workouts"]) != MEASUREMENT
            or manifest["feature_names"] != feature_names or manifest["rest_threshold"] != rest.threshold
            or manifest["pipeline_sha256"] != pipeline_hashes
            or manifest["model_sha256"] != fingerprint(paths["gate_v1.joblib"])
            or manifest["frozen_rf_sha256"] != fingerprint(DEFAULT_MODEL / "random_forest.joblib")):
        parser.error("O gate congelado ou o pipeline diverge da calibração.")
    model = joblib.load(paths["gate_v1.joblib"])
    data = {w: prepare(root, w, predictor, rest, calibration=False) for w in MEASUREMENT}
    scores = {name: {kind: [score(model, c) for c in row[kind]] for kind in ("continuous", "segmented")}
              for name, row in data.items()}
    measurement = results_for(data, scores, manifest["tau"])
    calibration = manifest.pop("calibration")
    result = {"calibration": calibration, "frozen": manifest, "measurement": measurement,
              "measurement_seconds": perf_counter() - started, "decision": decision(measurement["continuous"]["total"])}
    json_out(paths["results.json"], result)
    with (REPO / "docs/reports/exercise_gate_v1.md").open("x", encoding="utf-8") as stream:
        stream.write(render(result))


if __name__ == "__main__":
    main()
