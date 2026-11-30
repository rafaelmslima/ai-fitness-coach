"""Calibra e mede o detector de repouso (`src/live/rest_detector.py`) em vídeos do MM-Fit.

Etapas (subcomandos):
  plan      lista os segmentos amostrados (séries rotuladas e intervalos) por treino
  extract   pose a 30 FPS, lado maior 960 px, VIDEO/CPU/num_poses=1 -> NPZ por segmento
  run       executa `extract` para todos os treinos, até 3 processos
  analyze   scores por janela, calibração, medição, máquina de estados, relatório

Participantes proibidos (teste reservado): w13, w18, w20. O script aborta se algum aparecer.
Nada em data/raw é modificado.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.live.rest_detector import MAIN_JOINTS, RestConfig, motion_score  # noqa: E402

FORBIDDEN = {"w13", "w18", "w20"}
CALIBRATION = ["w05", "w11", "w14", "w16", "w19"]
MEASUREMENT = ["w17", "w12"]
FPS = 30
LONG_SIDE = 960
PRODUCT = ("squats", "bicep_curls", "jumping_jacks")
MAX_SERIES, MAX_INTERVALS, MAX_SECONDS = 12, 12, 20
EDGE_CUT_SECONDS, MIN_INTERVAL_SECONDS = 2, 6
WINDOW, STEP = FPS, FPS // 2  # 1 s, passo 0,5 s
MODEL = "models/pretrained/pose_landmarker_full_float16_official.task"
STRETCH_WORKOUT, STRETCH_FRAMES = "w17", 5 * 60 * FPS


def guard(workout: str) -> None:
    if workout in FORBIDDEN:
        raise SystemExit(f"ABORTADO: {workout} pertence ao teste reservado (participantes 4, 7, 9).")
    if workout not in CALIBRATION + MEASUREMENT:
        raise SystemExit(f"ABORTADO: {workout} não está na lista de calibração/medição.")


def find_data_root() -> Path:
    for base in [REPO, *REPO.parents]:
        if (base / "data" / "raw" / "mm-fit").is_dir():
            return base
    raise SystemExit("data/raw/mm-fit não encontrado acima do repositório.")


DATA_ROOT = find_data_root()
OUT = DATA_ROOT / "data" / "processed" / "rest_detector"
LANDMARKS = OUT / "landmarks"


def read_labels(workout: str) -> list[dict]:
    guard(workout)
    path = DATA_ROOT / "data" / "raw" / "mm-fit" / workout / f"{workout}_labels.csv"
    with path.open(encoding="utf-8", newline="") as fh:
        rows = [{"start": int(r[0]), "end": int(r[1]), "reps": int(r[2]), "exercise": r[3]} for r in csv.reader(fh) if r]
    return sorted(rows, key=lambda r: r["start"])


def spread_pick(items: list, k: int) -> list:
    if len(items) <= k:
        return list(items)
    return [items[i] for i in np.unique(np.linspace(0, len(items) - 1, k).round().astype(int))]


def plan_workout(workout: str) -> list[dict]:
    """Séries: uma por exercício (centro de séries distintas), depois extras dos 3 do produto."""
    labels = read_labels(workout)
    by_ex: dict[str, list[dict]] = {}
    for r in labels:
        by_ex.setdefault(r["exercise"], []).append(r)
    chosen: list[dict] = []
    for ex, rows in by_ex.items():
        chosen.append(rows[len(rows) // 2])
    extras = [r for ex in PRODUCT for r in by_ex.get(ex, []) if r not in chosen]
    # alterna entre os exercícios do produto
    queues = [[r for r in extras if r["exercise"] == ex] for ex in PRODUCT]
    while len(chosen) < MAX_SERIES and any(queues):
        for q in queues:
            if q and len(chosen) < MAX_SERIES:
                chosen.append(q.pop(0))
    segments = []
    for r in sorted(chosen, key=lambda r: r["start"]):
        length = min(r["end"] - r["start"] + 1, MAX_SECONDS * FPS)
        mid = (r["start"] + r["end"]) // 2
        start = max(r["start"], mid - length // 2)
        segments.append({"kind": "active", "exercise": r["exercise"], "start": start, "end": start + length - 1})
    gaps = []
    cut = EDGE_CUT_SECONDS * FPS
    for a, b in zip(labels, labels[1:]):
        start, end = a["end"] + 1 + cut, b["start"] - 1 - cut
        if end - start + 1 >= MIN_INTERVAL_SECONDS * FPS:
            gaps.append({"kind": "interval", "exercise": "interval", "start": start,
                         "end": min(end, start + MAX_SECONDS * FPS - 1)})
    segments += spread_pick(gaps, MAX_INTERVALS)
    for i, s in enumerate(segments):
        s["id"] = f"{workout}_{s['kind'][:3]}{i:02d}"
    if workout == STRETCH_WORKOUT:
        first = labels[0]["start"] - 60
        segments.append({"kind": "stretch", "exercise": "stretch", "start": first, "end": first + STRETCH_FRAMES - 1,
                         "id": f"{workout}_stretch"})
    return segments


def extract_segment(workout: str, seg: dict, detector, cv2, mp_image) -> Path:
    from src.pose.extraction import result_arrays
    target = LANDMARKS / f"{seg['id']}.npz"
    if target.exists():
        return target
    video = DATA_ROOT / "data" / "raw" / "mm-fit" / workout / f"{workout}_rgb.mp4"
    cap = cv2.VideoCapture(str(video))
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, seg["start"])
        n = seg["end"] - seg["start"] + 1
        lm = np.full((n, 33, 5), np.nan)
        size = None
        for i in range(n):
            ok, frame = cap.read()
            if not ok:
                raise RuntimeError(f"leitura falhou em {seg['id']} quadro {seg['start'] + i}")
            h, w = frame.shape[:2]
            scale = LONG_SIDE / max(h, w)
            small = cv2.resize(frame, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
            size = (small.shape[1], small.shape[0])
            rgb = np.ascontiguousarray(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
            _, normalized, _ = result_arrays(detector(rgb, round(i * 1000 / FPS)))
            lm[i] = normalized
    finally:
        cap.release()
    LANDMARKS.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, landmarks=lm, width=size[0], height=size[1], start=seg["start"],
                        kind=seg["kind"], exercise=seg["exercise"], workout=workout)
    tmp.replace(target)
    return target


def cmd_extract(workout: str, only: str | None) -> None:
    import cv2
    from src.pose.extraction import mediapipe_detector
    guard(workout)
    segments = plan_workout(workout)
    if only:
        segments = [s for s in segments if s["id"] == only] or sys.exit(f"segmento {only} inexistente")
    for seg in segments:
        t0 = datetime.now()
        # um detector novo por segmento: rastreamento reiniciado, como no pipeline de arquivos
        with mediapipe_detector(DATA_ROOT / MODEL) as detector:
            path = extract_segment(workout, seg, detector, cv2, None)
        print(f"{seg['id']} {seg['exercise']} {seg['end'] - seg['start'] + 1}q {(datetime.now() - t0).total_seconds():.0f}s -> {path.name}", flush=True)


def cmd_plan() -> None:
    for w in CALIBRATION + MEASUREMENT:
        segs = plan_workout(w)
        act = [s for s in segs if s["kind"] == "active"]
        gap = [s for s in segs if s["kind"] == "interval"]
        frames = sum(s["end"] - s["start"] + 1 for s in segs)
        print(f"{w}: {len(act)} séries ({sorted({s['exercise'] for s in act})}), {len(gap)} intervalos, {frames} quadros (~{frames / FPS / 60:.1f} min de vídeo)")


def cmd_run(workers: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    def job(w: str) -> int:
        log = (OUT / f"extract_{w}.log").open("a", encoding="utf-8")
        return subprocess.call([sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "extract", w],
                               stdout=log, stderr=subprocess.STDOUT, cwd=str(REPO))

    order = ["w17", "w05", "w11", "w14", "w16", "w19", "w12"]
    with ThreadPoolExecutor(max_workers=min(workers, 3)) as pool:
        codes = list(pool.map(job, order))
    print(dict(zip(order, codes)))


# ---------------------------------------------------------------- análise

def window_features(lm: np.ndarray, width: int, height: int, cfg: RestConfig) -> np.ndarray:
    """12 desvios por articulação (comprimentos de tronco) para a regressão opcional; NaN se indisponível."""
    pts = lm.astype(np.float64)
    xy = pts[..., :2] * np.array([width, height])
    vis = np.isfinite(xy).all(-1) & (np.nan_to_num(pts[..., 3], nan=0.0) >= cfg.min_visibility)
    out = np.full(len(MAIN_JOINTS), np.nan)
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        sh = np.nanmean(np.where(vis[:, [11, 12], None], xy[:, [11, 12]], np.nan), axis=1)
        hp = np.nanmean(np.where(vis[:, [23, 24], None], xy[:, [23, 24]], np.nan), axis=1)
    tl = np.linalg.norm(sh - hp, axis=-1)
    tl = tl[np.isfinite(tl) & (tl > 1.0)]
    if tl.size == 0:
        return out
    torso = float(np.median(tl))
    for k, j in enumerate(MAIN_JOINTS):
        ok = vis[:, j]
        if ok.sum() >= max(2, cfg.min_valid_fraction * len(pts)):
            out[k] = float(np.sqrt(xy[ok, j].var(axis=0).sum())) / torso
    return out


def load_windows(workouts: list[str], cfg: RestConfig) -> list[dict]:
    rows = []
    for w in workouts:
        guard(w)
        for path in sorted(LANDMARKS.glob(f"{w}_*.npz")):
            if path.stem.endswith("stretch"):
                continue
            z = np.load(path, allow_pickle=False)
            lm, width, height = z["landmarks"], int(z["width"]), int(z["height"])
            for s in range(0, len(lm) - WINDOW + 1, STEP):
                chunk = lm[s:s + WINDOW]
                score = motion_score(chunk, width, height, cfg)
                rows.append({"workout": w, "segment": path.stem, "kind": str(z["kind"]), "exercise": str(z["exercise"]),
                             "t": s / FPS, "score": score, "no_pose": float(np.isnan(chunk[:, 0, 0]).mean()),
                             "feat": window_features(chunk, width, height, cfg)})
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["treino", "segmento", "tipo", "exercicio", "t_inicio_s", "score", "fracao_sem_pose"])
        for r in rows:
            wr.writerow([r["workout"], r["segment"], r["kind"], r["exercise"], r["t"],
                         "" if r["score"] is None else f"{r['score']:.6f}", f"{r['no_pose']:.3f}"])


def valid(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["score"] is not None]


def curve(rows: list[dict]) -> list[dict]:
    v = valid(rows)
    act = np.array([r["score"] for r in v if r["kind"] == "active"])
    rest = np.array([r["score"] for r in v if r["kind"] == "interval"])
    prod = np.array([r["score"] for r in v if r["kind"] == "active" and r["exercise"] in PRODUCT])
    cands = np.unique(np.concatenate([act, rest, [0.0]]))
    out = []
    for th in cands:
        rec_all = float((act > th).mean())
        spec = float((rest <= th).mean())
        out.append({"threshold": float(th), "recall_active": rec_all, "rest_rate": spec,
                    "balanced_accuracy": (rec_all + spec) / 2, "recall_product": float((prod > th).mean())})
    return out


def pick_threshold(c: list[dict], min_recall=0.98) -> dict:
    ok = [r for r in c if r["recall_product"] >= min_recall]
    return max(ok, key=lambda r: (r["balanced_accuracy"], -r["threshold"]))


def confusion(rows: list[dict], th: float) -> dict:
    v = valid(rows)
    tp = sum(r["kind"] == "active" and r["score"] > th for r in v)
    fn = sum(r["kind"] == "active" and r["score"] <= th for r in v)
    tn = sum(r["kind"] == "interval" and r["score"] <= th for r in v)
    fp = sum(r["kind"] == "interval" and r["score"] > th for r in v)
    return {"active_as_active": tp, "active_as_rest": fn, "interval_as_rest": tn, "interval_as_active": fp,
            "windows_without_score_active": sum(r["kind"] == "active" and r["score"] is None for r in rows),
            "windows_without_score_interval": sum(r["kind"] == "interval" and r["score"] is None for r in rows)}


def recall_by_exercise(rows: list[dict], th: float) -> dict:
    out = {}
    for ex in sorted({r["exercise"] for r in rows if r["kind"] == "active"}):
        s = [r["score"] for r in valid(rows) if r["kind"] == "active" and r["exercise"] == ex]
        out[ex] = {"windows": len(s), "recall": float(np.mean([x > th for x in s])) if s else None}
    return out


def interval_rest_fraction(rows: list[dict], th: float) -> dict:
    per = {}
    for seg in sorted({r["segment"] for r in rows if r["kind"] == "interval"}):
        s = [r["score"] for r in valid(rows) if r["segment"] == seg]
        per[seg] = float(np.mean([x <= th for x in s])) if s else None
    vals = [x for x in per.values() if x is not None]
    return {"segments": len(vals), "mean_rest_fraction": float(np.mean(vals)) if vals else None,
            "segments_majority_rest": int(sum(x >= 0.5 for x in vals)),
            "segments_fully_rest": int(sum(x >= 0.999 for x in vals)),
            "segments_never_rest": int(sum(x == 0 for x in vals))}


def score_percentiles(rows: list[dict]) -> dict:
    groups = {"ativo_produto": [r for r in valid(rows) if r["kind"] == "active" and r["exercise"] in PRODUCT],
              "ativo_todos": [r for r in valid(rows) if r["kind"] == "active"],
              "intervalo": [r for r in valid(rows) if r["kind"] == "interval"]}
    return {k: {"windows": len(v), **{f"p{q}": float(np.percentile([r["score"] for r in v], q)) for q in (1, 5, 10, 25, 50, 75, 90)}}
            for k, v in groups.items() if v}


def simulate_state_machine(cfg: RestConfig, labels: list[dict], stretch_start: int, th: float) -> dict:
    path = LANDMARKS / f"{STRETCH_WORKOUT}_stretch.npz"
    z = np.load(path, allow_pickle=False)
    lm, width, height = z["landmarks"], int(z["width"]), int(z["height"])
    decisions = []  # (t_fim_s, movimento|None)
    for s in range(0, len(lm) - WINDOW + 1, STEP):
        sc = motion_score(lm[s:s + WINDOW], width, height, cfg)
        decisions.append(((s + WINDOW) / FPS, None if sc is None else sc > th))
    state, since, flip_t = "rest", None, None
    periods, cur_start = [], None
    for t, moving in decisions:
        if moving is None:
            since = None
            continue
        want = "active" if moving else "rest"
        if want == state:
            since = None
            continue
        if since is None:
            since = t
        need = cfg.exit_rest_seconds if state == "rest" else cfg.enter_rest_seconds
        if t - since + STEP / FPS >= need:  # janela de decisão cobre 0,5 s a mais que o intervalo
            if want == "active":
                cur_start = since - STEP / FPS
            else:
                periods.append((cur_start, since))
            state, since = want, None
    if state == "active" and cur_start is not None:
        periods.append((cur_start, len(lm) / FPS))
    truth = [((r["start"] - stretch_start) / FPS, (r["end"] - stretch_start) / FPS, r["exercise"])
             for r in labels if stretch_start <= r["start"] and r["end"] < stretch_start + len(lm)]
    matched, split = 0, 0
    for a, b, _ in truth:
        ov = [p for p in periods if min(p[1], b) - max(p[0], a) > 0.5 * min(b - a, p[1] - p[0])]
        matched += bool(ov)
        split += len(ov) > 1
    extra = [p for p in periods if not any(min(p[1], b) - max(p[0], a) > 0 for a, b, _ in truth)]
    starts = [min((abs(p[0] - a) for p in periods), default=None) for a, _, _ in truth]
    ends = [min((abs(p[1] - b) for p in periods), default=None) for _, b, _ in truth]
    return {"stretch_seconds": len(lm) / FPS, "labelled_series": len(truth), "detected_periods": len(periods),
            "labelled_matched": matched, "labelled_split_in_several": split, "extra_periods_without_label": len(extra),
            "extra_period_seconds": [round(p[1] - p[0], 1) for p in extra],
            "median_abs_start_error_s": float(np.median([x for x in starts if x is not None])) if truth else None,
            "median_abs_end_error_s": float(np.median([x for x in ends if x is not None])) if truth else None,
            "enter_rest_seconds": cfg.enter_rest_seconds, "exit_rest_seconds": cfg.exit_rest_seconds,
            "series": [{"label": (round(a, 1), round(b, 1), ex)} for a, b, ex in truth],
            "periods": [(round(a, 1), round(b, 1)) for a, b in periods]}


def logistic_comparison(cal: list[dict], meas: list[dict], th: float) -> dict | None:
    from sklearn.linear_model import LogisticRegression

    def xy(rows):
        v = [r for r in rows if np.isfinite(r["feat"]).all() and r["score"] is not None]
        return (np.array([r["feat"] for r in v]), np.array([r["kind"] == "active" for r in v], dtype=int), v)

    xa, ya, _ = xy(cal)
    xb, yb, vb = xy(meas)
    if len(set(ya)) < 2 or len(xb) == 0:
        return None
    model = LogisticRegression(class_weight="balanced", max_iter=2000).fit(xa, ya)
    pred_lr = model.predict(xb)
    pred_rule = np.array([r["score"] > th for r in vb], dtype=int)

    def metrics(pred):
        rec = float(pred[yb == 1].mean())
        spec = float((1 - pred[yb == 0]).mean())
        prod = [i for i, r in enumerate(vb) if r["kind"] == "active" and r["exercise"] in PRODUCT]
        return {"recall_active": rec, "rest_rate": spec, "balanced_accuracy": (rec + spec) / 2,
                "recall_product": float(pred[prod].mean())}
    return {"windows": int(len(yb)), "rule": metrics(pred_rule), "logistic": metrics(pred_lr)}


def pct_table(d: dict) -> str:
    return "\n".join(f"| {k} | {v['windows']} | " + " | ".join(f"{v[f'p{q}']:.3f}" for q in (1, 5, 10, 25, 50, 75, 90)) + " |"
                     for k, v in d.items())


def pct(x) -> str:
    return "n/d" if x is None else f"{100 * x:.1f}%"


def cmd_analyze() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    base = RestConfig()
    cal = load_windows(CALIBRATION, base)
    meas = load_windows(MEASUREMENT, base)
    write_csv(cal + meas, OUT / "window_scores.csv")
    c = curve(cal)
    (OUT / "calibration_curve.json").write_text(json.dumps(c, indent=1), encoding="utf-8")
    best = pick_threshold(c)
    th = best["threshold"]
    # ponto médio até o próximo score observado, para não colar o limiar num valor exato
    above = sorted(r["score"] for r in valid(cal) if r["score"] > th)
    th = float((th + above[0]) / 2) if above else th
    cfg = RestConfig(threshold=round(th, 5))
    th = cfg.threshold
    cal_conf, meas_conf = confusion(cal, th), confusion(meas, th)
    cal_ex, meas_ex = recall_by_exercise(cal, th), recall_by_exercise(meas, th)
    cal_int, meas_int = interval_rest_fraction(cal, th), interval_rest_fraction(meas, th)
    per_workout = {w: {"confusion": confusion([r for r in meas if r["workout"] == w], th),
                       "recall_by_exercise": recall_by_exercise([r for r in meas if r["workout"] == w], th),
                       "intervals": interval_rest_fraction([r for r in meas if r["workout"] == w], th)} for w in MEASUREMENT}
    sm = simulate_state_machine(cfg, read_labels(STRETCH_WORKOUT), plan_workout(STRETCH_WORKOUT)[-1]["start"], th)
    lr = logistic_comparison(cal, meas, th)

    def vstats(rows):
        v = valid(rows)
        return {"windows": len(rows), "windows_with_score": len(v),
                "mean_no_pose_fraction": float(np.mean([r["no_pose"] for r in rows])) if rows else None}

    result = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "calibration_workouts": CALIBRATION, "measurement_workouts": MEASUREMENT, "forbidden_workouts": sorted(FORBIDDEN),
        "threshold": th,
        "calibration": {"workouts": CALIBRATION, "windows": vstats(cal), "chosen_point": best, "confusion": cal_conf,
                        "recall_by_exercise": cal_ex, "intervals": cal_int,
                        "recall_product_windows": best["recall_product"]},
        "measurement": {"workouts": MEASUREMENT, "windows": vstats(meas), "confusion": meas_conf,
                        "recall_by_exercise": meas_ex, "intervals": meas_int, "per_workout": per_workout},
        "score_percentiles": {"calibration": score_percentiles(cal), "measurement": score_percentiles(meas)},
        "state_machine": sm, "logistic": lr, "curve_points": len(c),
    }
    (OUT / "results.json").write_text(json.dumps(result, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    write_outputs(result, c, cfg, cal, meas)
    print(json.dumps({k: result[k] for k in ("threshold",)}, indent=1))


def write_outputs(result: dict, c: list[dict], cfg: RestConfig, cal: list[dict], meas: list[dict]) -> None:
    models = REPO / "models" / "rest_detector_v1.json"
    cm = result["measurement"]
    config = {
        "threshold": cfg.threshold, "window_seconds": cfg.window_seconds, "enter_rest_seconds": cfg.enter_rest_seconds,
        "exit_rest_seconds": cfg.exit_rest_seconds, "min_visibility": cfg.min_visibility,
        "min_valid_fraction": cfg.min_valid_fraction, "min_joints": cfg.min_joints,
        "statistic": "segundo maior desvio-padrao 2D entre 12 articulacoes principais, em comprimentos de tronco",
        "calibration": {"workouts": CALIBRATION, "forbidden_never_opened": sorted(FORBIDDEN),
                        "windows": result["calibration"]["windows"]["windows_with_score"],
                        "product_active_recall": result["calibration"]["recall_product_windows"],
                        "balanced_accuracy": result["calibration"]["chosen_point"]["balanced_accuracy"],
                        "interval_rest_rate": result["calibration"]["chosen_point"]["rest_rate"],
                        "min_product_recall_constraint": 0.98},
        "measurement": {"workouts": MEASUREMENT, "windows": cm["windows"]["windows_with_score"],
                        "confusion": cm["confusion"],
                        "recall_by_exercise": {k: v["recall"] for k, v in cm["recall_by_exercise"].items()},
                        "interval_mean_rest_fraction": cm["intervals"]["mean_rest_fraction"],
                        "state_machine": {k: result["state_machine"][k] for k in
                                          ("labelled_series", "detected_periods", "labelled_matched",
                                           "labelled_split_in_several", "extra_periods_without_label")}},
        "generated": result["generated"], "script": "scripts/calibrate_rest_detector.py",
    }
    models.parent.mkdir(exist_ok=True)
    models.write_text(json.dumps(config, indent=2, ensure_ascii=False, default=float) + "\n", encoding="utf-8")

    def ex_table(d):
        return "\n".join(f"| {k}{' (produto)' if k in PRODUCT else ''} | {v['windows']} | {pct(v['recall'])} |" for k, v in d.items())

    lines = [
        "# Detector de repouso v1: calibração e medição", "",
        f"Gerado por `scripts/calibrate_rest_detector.py` em {result['generated']}. Todos os números abaixo saem de "
        "`data/processed/rest_detector/results.json` (não versionado).", "",
        "## Método", "",
        "- Estatística (`src/live/rest_detector.py`): em janelas de 1 s (30 quadros, passo 0,5 s), segundo maior desvio-padrão 2D entre "
        "12 articulações principais (ombros, cotovelos, punhos, quadris, joelhos, tornozelos), dividido pelo comprimento do tronco. "
        "Janela sem pose suficiente tem score indefinido e não é repouso.",
        f"- Pose: MediaPipe PoseLandmarker full (float16 oficial), modo VIDEO, CPU, 1 pessoa, 30 FPS, lado maior {LONG_SIDE} px.",
        f"- Amostra: até {MAX_SERIES} séries rotuladas (uma por exercício, depois extras de agachamento, rosca e polichinelo) e até "
        f"{MAX_INTERVALS} intervalos por treino, até {MAX_SECONDS} s cada. Intervalo = entre séries consecutivas, cortando {EDGE_CUT_SECONDS} s de cada borda, "
        f"mantendo só os com pelo menos {MIN_INTERVAL_SECONDS} s depois do corte.",
        f"- Calibração (limiar escolhido só aqui): {', '.join(CALIBRATION)}. Medição (limiar congelado): {', '.join(MEASUREMENT)} "
        "(w17 é o participante de validação). Proibidos e nunca abertos: w13, w18, w20 (o script aborta se aparecerem).",
        "- Critério: maximizar a acurácia balanceada (recall ativo + taxa de repouso nos intervalos)/2, com a restrição de pelo menos 98% "
        "das janelas ativas dos 3 exercícios do produto acima do limiar. O limiar final é o ponto médio até o próximo score observado.", "",
        "## Limiar", "", f"**threshold = {cfg.threshold}** (comprimentos de tronco por janela de 1 s). "
        f"Curva completa ({result['curve_points']} pontos) em `data/processed/rest_detector/calibration_curve.json`.", "",
        "## Calibração", "",
        f"Janelas com score: {result['calibration']['windows']['windows_with_score']} de {result['calibration']['windows']['windows']}. "
        f"Recall dos exercícios do produto: {pct(result['calibration']['recall_product_windows'])}; "
        f"intervalos classificados como repouso: {pct(result['calibration']['chosen_point']['rest_rate'])} das janelas; "
        f"acurácia balanceada: {pct(result['calibration']['chosen_point']['balanced_accuracy'])}.", "",
        "| Exercício | Janelas | Recall ativo |", "|---|---|---|", ex_table(result["calibration"]["recall_by_exercise"]), "",
        "Percentis do score por janela (calibração):", "",
        "| Grupo | Janelas | p1 | p5 | p10 | p25 | p50 | p75 | p90 |", "|---|---|---|---|---|---|---|---|---|",
        pct_table(result["score_percentiles"]["calibration"]), "",
        "## Medição (limiar congelado)", "",
        f"Janelas com score: {cm['windows']['windows_with_score']} de {cm['windows']['windows']}.", "",
        "Matriz de confusão por janela:", "",
        "| Verdade \\ Previsto | Ativo | Repouso | Sem score |", "|---|---|---|---|",
        f"| Série rotulada | {cm['confusion']['active_as_active']} | {cm['confusion']['active_as_rest']} | {cm['confusion']['windows_without_score_active']} |",
        f"| Intervalo | {cm['confusion']['interval_as_active']} | {cm['confusion']['interval_as_rest']} | {cm['confusion']['windows_without_score_interval']} |", "",
        "Recall ativo por exercício (w17 + w12 juntos):", "", "| Exercício | Janelas | Recall ativo |", "|---|---|---|", ex_table(cm["recall_by_exercise"]), "",
        "Percentis do score por janela (medição):", "",
        "| Grupo | Janelas | p1 | p5 | p10 | p25 | p50 | p75 | p90 |", "|---|---|---|---|---|---|---|---|---|",
        pct_table(result["score_percentiles"]["measurement"]), "",
        "Por treino:", "",
    ]
    for w, d in cm["per_workout"].items():
        lines += [f"- {w}: recall dos exercícios: " + ", ".join(f"{k} {pct(v['recall'])} ({v['windows']} jan.)" for k, v in d["recall_by_exercise"].items())
                  + f"; intervalos: média de {pct(d['intervals']['mean_rest_fraction'])} das janelas em repouso, "
                  f"{d['intervals']['segments_majority_rest']} de {d['intervals']['segments']} com maioria em repouso, "
                  f"{d['intervals']['segments_never_rest']} nunca em repouso."]
    lines += ["", f"Intervalos (w17 + w12): média de {pct(cm['intervals']['mean_rest_fraction'])} das janelas em repouso; "
              f"{cm['intervals']['segments_majority_rest']} de {cm['intervals']['segments']} intervalos com maioria em repouso; "
              f"{cm['intervals']['segments_fully_rest']} totalmente em repouso; {cm['intervals']['segments_never_rest']} nunca em repouso.", "",
              "**Ressalva sobre os intervalos:** os intervalos do MM-Fit incluem caminhar, pegar e largar o peso, ajustar a posição e mexer "
              "no equipamento. Não são repouso puro (nos percentis acima, os intervalos têm uma cauda de scores muito baixos, pessoa parada, e uma massa bem acima do limiar, pessoa andando ou manuseando peso); portanto uma taxa de repouso baixa nos intervalos não significa que o detector falhe em "
              "reconhecer uma pessoa parada, e a medição aqui subestima a especificidade para repouso real. Além disso, o alinhamento fino dos "
              "rótulos com o vídeo não está totalmente confirmado em `docs/dataset.md` (offset de origem não resolvido); o corte de 2 s nas "
              "bordas reduz mas não elimina esse risco.", ""]
    sm = result["state_machine"]
    lines += ["## Máquina de estados", "",
              f"Trecho contínuo de {sm['stretch_seconds']:.0f} s de {STRETCH_WORKOUT} (séries + intervalos), entrar em repouso após "
              f"{sm['enter_rest_seconds']} s e sair após {sm['exit_rest_seconds']} s, decisões a cada 0,5 s, estado inicial repouso.", "",
              f"- Séries rotuladas no trecho: {sm['labelled_series']}; períodos ativos detectados: {sm['detected_periods']}.",
              f"- Séries rotuladas com período detectado correspondente: {sm['labelled_matched']}; divididas em mais de um período: {sm['labelled_split_in_several']}.",
              f"- Períodos ativos sem série rotulada: {sm['extra_periods_without_label']} (durações em s: {sm['extra_period_seconds']}).",
              f"- Erro mediano absoluto do início: {sm['median_abs_start_error_s']:.1f} s; do fim: {sm['median_abs_end_error_s']:.1f} s.",
              f"- Séries rotuladas (s, relativo ao trecho): {[s['label'] for s in sm['series']]}",
              f"- Períodos detectados (s): {sm['periods']}", ""]
    if result["logistic"]:
        lg = result["logistic"]
        lines += ["## Comparação opcional: regressão logística", "",
                  f"Treinada nas janelas de calibração com os 12 desvios por articulação; avaliada em {lg['windows']} janelas de w17+w12.", "",
                  "| Método | Recall ativo | Repouso nos intervalos | Acurácia balanceada | Recall produto |", "|---|---|---|---|---|"]
        for name, key in (("Regra (limiar)", "rule"), ("Regressão logística", "logistic")):
            m = lg[key]
            lines.append(f"| {name} | {pct(m['recall_active'])} | {pct(m['rest_rate'])} | {pct(m['balanced_accuracy'])} | {pct(m['recall_product'])} |")
        lines.append("")
    lines += ["## Limitações", "",
              "- Amostra pequena (7 treinos, poucos participantes; sem os 3 do teste reservado) e cenário de academia com câmera fixa; "
              "celular em mãos, outro ângulo e roupas diferentes podem deslocar a escala do score.",
              "- Janelas de séries só incluem os trechos centrais de séries rotuladas; transições e pausas dentro de uma série não são medidas.",
              "- Detectores de pose tremem em pessoas paradas; o limiar absorve esse ruído só para as condições vistas.",
              "- Exercícios com pouco movimento aparente (por exemplo, rosca com pouca amplitude ou tríceps) são os candidatos a serem "
              "confundidos com repouso; veja o recall por exercício acima.",
              "- w12 não contém todos os exercícios (a lista no CSV termina antes), então o recall por exercício na medição vem sobretudo de w17.", ""]
    report = REPO / "docs" / "reports" / "rest_detector_v1.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    e = sub.add_parser("extract")
    e.add_argument("workout")
    e.add_argument("--only")
    r = sub.add_parser("run")
    r.add_argument("--workers", type=int, default=3)
    sub.add_parser("analyze")
    a = p.parse_args()
    {"plan": cmd_plan, "extract": lambda: cmd_extract(a.workout, a.only), "run": lambda: cmd_run(a.workers),
     "analyze": cmd_analyze}[a.cmd]()


if __name__ == "__main__":
    main()
