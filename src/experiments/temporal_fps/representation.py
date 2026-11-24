"""Geometria e janelas temporais experimentais. Não acopla o motor do MVP."""

from dataclasses import dataclass
import hashlib
import math
import warnings

import numpy as np

from src.data.supervised_processing import MAJOR_JOINTS
from src.features.extraction import AGGREGATIONS, FEATURE_NAMES, compute_frame_features
from src.features.geometry import to_pixels

EPS = 1e-9
SEED = 42
RATES = (5, 10, 15, 20, 24, 25, 30)
SCENARIOS = ("native", *(str(rate) for rate in RATES[:-1]), "vfr_10_20", "random_loss_15", "burst_loss_15")
MAX_GAP = .25
MIN_TIME = .65
MIN_VALID = .75
MIN_HISTORY = 8


@dataclass(frozen=True)
class Variant:
    duration: float = 1.
    displacement: str = "equivalent"
    weights: str = "time"
    filtering: str = "rolling"


def timeline(times):
    times = np.asarray(times, dtype=float)
    if (times.ndim != 1 or not len(times) or not np.isfinite(times).all()
            or times[0] < 0 or (np.diff(times) <= 0).any()):
        raise ValueError("PTS reais, finitos e estritamente crescentes são obrigatórios.")
    return times


def _select(times, ticks):
    idx = np.searchsorted(times, ticks - EPS)
    return np.unique(idx[idx < len(times)])


def sample_indices(times, duration, scenario, identity, seed=SEED):
    times = timeline(times)
    if duration <= times[-1]:
        raise ValueError("Duração não cobre as amostras de origem.")
    if scenario == "native":
        return np.arange(len(times))
    if scenario not in SCENARIOS or len(times) < 2:
        raise ValueError("Cenário inválido ou cadência da fonte indefinida.")
    rate = int(scenario) if scenario.isdecimal() else 20 if scenario == "vfr_10_20" else 15
    if rate > 1 / np.median(np.diff(times)) + 1e-6:
        raise ValueError("O alvo ultrapassa a taxa observada da fonte.")
    if scenario == "vfr_10_20":
        ticks = np.concatenate([a + np.arange(5 if i % 2 == 0 else 10) / (10 if i % 2 == 0 else 20)
                                for i, a in enumerate(np.arange(0, duration - EPS, .5))])
        return _select(times, ticks[ticks < duration - EPS])
    idx = _select(times, np.arange(0, duration - EPS, 1 / rate))
    if scenario.isdecimal():
        return idx
    entropy = hashlib.sha256(f"{seed}:{identity}:{scenario}".encode()).digest()[:8]
    rng = np.random.default_rng(int.from_bytes(entropy, "big"))
    if scenario == "random_loss_15":
        return idx[rng.random(len(idx)) >= .2]
    start = rng.uniform(0, max(0, duration - .35))
    return idx[(times[idx] < start) | (times[idx] >= start + .35)]


def pair_speeds(clip, indices):
    pts = clip.times[indices]
    xy = to_pixels(clip.landmarks[indices, :, :2], clip.width, clip.height)
    dt = np.diff(pts)
    pair = clip.static[indices][1:] & clip.static[indices][:-1] & (dt <= MAX_GAP + EPS)[:, None]
    with np.errstate(invalid="ignore"):
        diff = np.linalg.norm(np.diff(xy, axis=0), axis=2)
    v = diff / (dt[:, None] * np.hypot(clip.width, clip.height))
    return pts, xy, np.where(pair, v, np.nan)


def _threshold(data):
    if len(data) < MIN_HISTORY:
        return np.ones(33)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        center = np.nanmedian(data, axis=0)
        spread = np.nanmedian(np.abs(data - center), axis=0)
    return np.where(np.isfinite(data).sum(axis=0) >= MIN_HISTORY, np.maximum(1., center + 6 * 1.4826 * spread), 1.)


def pair_mask(speeds, ends, policy, fixed=None):
    if policy == "batch":
        return np.isfinite(speeds) & (speeds <= _threshold(speeds))
    if policy == "fixed":
        if fixed is None or fixed.shape != (33,):
            raise ValueError("Limiar fixo sem calibração exclusiva de treino.")
        return np.isfinite(speeds) & (speeds <= fixed)
    if policy not in ("rolling", "history"):
        raise ValueError("Política de filtro desconhecida.")
    cutoffs = np.searchsorted(ends, ends - 2 - EPS) if policy == "rolling" else np.zeros(len(ends), int)
    return np.array([np.isfinite(v) & (v <= _threshold(speeds[start:i]))
                     for i, (start, v) in enumerate(zip(cutoffs, speeds, strict=True))], dtype=bool).reshape(-1, 33)


def calibrate_fixed(clips):
    if not clips or any(clip.group != "train" for clip in clips):
        raise ValueError("Calibração fixa exige somente a partição de treino.")
    pool = np.concatenate([pair_speeds(c, np.arange(len(c.frames)))[2] for c in clips])
    return np.array([max(1., float(np.quantile(col[np.isfinite(col)], .99)))
                     if np.isfinite(col).any() else 1. for col in pool.T])


def observations(clip, ids, filtering, fixed=None):
    if len(ids) == 0:
        return np.empty((0, 9)), np.empty(0), np.empty(0)
    t, xy, speed = pair_speeds(clip, ids)
    source_mask = clip.static[ids]
    static = compute_frame_features(clip.landmarks[ids, :, :2], source_mask, np.zeros_like(source_mask),
                                    clip.frames[ids], t * 1000, clip.width, clip.height)
    values = static["values"]
    anchor = static["normalization"]
    motion = np.full(len(t), np.nan)
    if anchor["scale_px"] is None:
        return values, motion, t
    accepted = pair_mask(speed, t[1:], filtering, fixed)
    anchor_ready = clip.frames[ids] >= anchor["reference_frame"]
    accepted &= anchor_ready[:-1, None] & anchor_ready[1:, None]
    hip = accepted[:, [23, 24]].all(axis=1)
    dy = np.diff(xy[:, [23, 24], 1].mean(axis=1)) / anchor["scale_px"]
    values[1:, 7] = np.where(hip, dy, np.nan)
    values[1:, 8] = np.where(hip, dy / np.diff(t), np.nan)
    keep = accepted[:, MAJOR_JOINTS]
    observed = (keep.sum(axis=1) >= 6) & (accepted[:, 15] | accepted[:, 16])
    normalized = np.where(keep, speed[:, MAJOR_JOINTS], -np.inf) * np.hypot(clip.width, clip.height) / anchor["scale_px"]
    motion[1:] = np.where(observed, normalized.max(axis=1), np.nan)
    return values, motion, t


def schema(variant):
    if variant.displacement not in ("raw", "equivalent", "accumulated"):
        raise ValueError("Deslocamento desconhecido.")
    # Nomes distintos evitam tratar a versão experimental como input histórico.
    base = (*FEATURE_NAMES[:7], f"exp_hip_displacement_{variant.displacement}", FEATURE_NAMES[8])
    units = ("degrees",) * 6 + ("torso_lengths", {
        "raw": "torso_lengths_per_observed_pair",
        "equivalent": "torso_lengths_per_reference_1_30_second",
        "accumulated": "signed_torso_lengths_since_window_start",
    }[variant.displacement], "torso_lengths_per_second")
    return {
        "id": "rf_temporal_v1", "duration_s": variant.duration,
        "weights": variant.weights, "filtering": variant.filtering,
        "columns": [{"name": f"{name}__{stat}", "unit": unit, "dtype": "float64"}
                    for name, unit in zip(base, units, strict=True) for stat in AGGREGATIONS],
    }


def validate_matrix(X, names, expected):
    if (list(names) != [col["name"] for col in expected["columns"]] or X.ndim != 2 or X.shape[1] != 36
            or X.dtype != np.dtype("float64") or not np.isfinite(X).all()):
        raise ValueError("Matriz, ordem ou finitude do schema experimental divergente.")


def window_targets(clip, duration):
    starts = np.arange(math.floor((clip.duration + EPS) / duration)) * duration
    valid_source_frames = {f for first, stop in clip.approved.items() for f in range(first, stop + 1)}
    targets = []
    for left in starts:
        right = left + duration
        ids = clip.frames[(clip.times >= left - EPS) & (clip.times < right - EPS)]
        if not len(ids) or any(int(f) not in valid_source_frames for f in ids):
            continue
        if duration == 1. and clip.approved.get(int(ids[0])) != int(ids[-1]):
            raise ValueError("Alinhamento da janela de 1 segundo divergiu do baseline.")
        targets.append((float(left), float(right), int(ids[0]), int(ids[-1])))
    return targets


def _aggregate(x, weights, method):
    w = weights if method == "time" else np.ones(len(x))
    avg = np.average(x, weights=w)
    return avg, np.sqrt(np.average((x - avg) ** 2, weights=w)), x.min(), x.max()


def windows(values, motion, times, targets, variant):
    if variant.weights not in ("time", "observation"):
        raise ValueError("Peso desconhecido.")
    previous = np.r_[np.nan, times[:-1]] if len(times) else np.empty(0)
    before = np.vstack([np.full((1, 9), np.nan), values[:-1]]) if len(times) else values
    for left, right, first, last in targets:
        duration = right - left
        idx = np.flatnonzero((times >= left - EPS) & (times < right - EPS))
        now, prev = times[idx], previous[idx]
        x = values[idx].copy()
        if variant.displacement == "equivalent":
            x[:, 7] = x[:, 8] / 30
        elif variant.displacement == "accumulated":
            inside = np.isfinite(x[:, 7]) & (prev >= left - EPS)
            x[:, 7] = np.where(inside, np.cumsum(np.where(inside, x[:, 7], 0.)), np.nan)
        weight = np.where((now - prev <= MAX_GAP + EPS) & np.isfinite(prev),
                          np.maximum(now - np.maximum(prev, left), 0.), 0.)
        finite = np.isfinite(x)
        support = finite.copy()
        support[:, :7] &= np.isfinite(before[idx, :7])
        exposure = weight[:, None] * support
        time_coverage = exposure.sum(axis=0) / duration
        valid_fraction = finite.mean(axis=0) if len(idx) else np.zeros(9)
        enough = (time_coverage >= MIN_TIME - EPS) & (valid_fraction >= MIN_VALID - EPS)
        reasons = []
        if len(idx) < math.ceil(4 * duration - EPS):
            reasons.append("insufficient_observations")
        if np.diff(np.r_[left, now, right]).max() > MAX_GAP + EPS:
            reasons.append("excessive_gap")
        if not enough.all():
            reasons.append("feature_coverage")
        moving = np.isfinite(motion[idx])
        if weight[moving].sum() < MIN_TIME * duration - EPS:
            reasons.append("movement_unobservable")
        elif weight[moving & (motion[idx] >= .15)].sum() < .20 * weight[moving].sum() - EPS:
            reasons.append("insufficient_movement")
        summary = np.full((9, 4), np.nan)
        for j in np.flatnonzero(enough):
            support_j = finite[:, j]
            summary[j] = _aggregate(x[support_j, j], exposure[support_j, j], variant.weights)
        yield {"first": first, "last": last, "values": summary.ravel(), "reasons": reasons,
               "counts": finite.sum(axis=0), "time_coverage": time_coverage}
