"""Grade de 30 Hz para poses, planejada exclusivamente com PTS reais."""

from dataclasses import dataclass
from typing import Literal

import numpy as np

TemporalMode = Literal["grid30", "strict"]
GRID_FPS = 30.0
MIN_FPS = 15
MAX_GAP_MS = 70.0
PTS_TOLERANCE_MS = .5
NEAREST_MAX_MS = 1000 / 120
SLOT_KINDS = ("snap", "nearest", "interp", "empty")


class GridError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class GridPlan:
    measured_fps: float
    constant: bool
    max_gap_ms: float
    slot_times_ms: np.ndarray
    timestamps_msec_raw: np.ndarray
    slot_kind: np.ndarray
    src_lo: np.ndarray
    src_hi: np.ndarray
    weight: np.ndarray
    needed_frames: np.ndarray

    @property
    def counts(self) -> dict[str, int]:
        return {kind: int(np.count_nonzero(self.slot_kind == kind)) for kind in SLOT_KINDS}


def plan_grid(pts_ms) -> GridPlan:
    pts = np.asarray(pts_ms, dtype=np.float64)
    if pts.ndim != 1 or len(pts) < 2:
        raise GridError("UNRELIABLE_TIMESTAMPS", "São necessários pelo menos dois PTS para medir o FPS.")
    intervals = np.diff(pts)
    if not np.all(np.isfinite(pts)) or pts[0] < 0 or np.any(intervals <= 0):
        raise GridError("UNRELIABLE_TIMESTAMPS", "PTS ausente, negativo, repetido ou regressivo.")
    median = float(np.median(intervals))
    fps = 1000 / median
    if fps < MIN_FPS - 1e-9:
        raise GridError("UNSUPPORTED_FPS", f"Vídeo de {fps:.1f} FPS medido. O mínimo é {MIN_FPS} FPS.")

    offsets = pts - pts[0]
    nominal = np.arange(len(pts)) * 1000 / GRID_FPS
    if np.all(np.abs(offsets - nominal) <= PTS_TOLERANCE_MS):
        # Preserva a última amostra CFR quando seu PTS foi quantizado para baixo.
        slots = pts[0] + nominal
    else:
        n = int(np.floor(offsets[-1] * GRID_FPS / 1000 + 1e-10)) + 1
        slots = pts[0] + np.arange(n) * 1000 / GRID_FPS

    kinds = np.full(len(slots), "empty", dtype="<U7")
    src_lo = np.full(len(slots), -1, dtype=np.int64)
    src_hi = src_lo.copy()
    weight = np.zeros(len(slots))
    times = slots.copy()
    for i, (slot, right) in enumerate(zip(slots, np.searchsorted(pts, slots))):
        lo, hi = max(0, right - 1), min(right, len(pts) - 1)
        closest = lo if slot - pts[lo] <= pts[hi] - slot and lo != hi else hi
        distance = abs(pts[closest] - slot)
        if distance <= PTS_TOLERANCE_MS:
            kinds[i] = "snap"
        elif median < 25 and distance <= NEAREST_MAX_MS:
            kinds[i] = "nearest"
        elif 0 < right < len(pts) and pts[hi] - pts[lo] <= MAX_GAP_MS:
            kinds[i], src_lo[i], src_hi[i] = "interp", lo, hi
            weight[i] = (slot - pts[lo]) / (pts[hi] - pts[lo])
            continue
        else:
            continue
        src_lo[i] = src_hi[i] = closest
        times[i] = pts[closest]
    needed = np.unique(np.concatenate((src_lo[src_lo >= 0], src_hi[src_hi >= 0])))
    constant = bool(np.all(np.abs(intervals - median) <= 2 * PTS_TOLERANCE_MS))
    return GridPlan(fps, constant, float(intervals.max()), slots, times, kinds, src_lo, src_hi, weight, needed)


def detector_timestamps(pts_ms: np.ndarray, needed_frames: np.ndarray) -> np.ndarray:
    """Usa tempo decorrido real e corrige somente colisões do arredondamento."""
    timestamps = np.empty(len(needed_frames), dtype=np.int64)
    previous = -1
    for i, frame in enumerate(needed_frames):
        previous = max(previous + 1, round(float(pts_ms[frame] - pts_ms[0])))
        timestamps[i] = previous
    return timestamps


def assemble_grid(plan: GridPlan, poses: dict) -> dict:
    """Copia poses observadas e interpola só entre duas detecções válidas."""
    n = len(plan.slot_kind)
    landmarks = np.full((n, 33, 5), np.nan)
    world = np.full_like(landmarks, np.nan)
    detected = np.zeros(n, dtype=bool)
    actual_kind = plan.slot_kind.copy()
    for slot, kind in enumerate(plan.slot_kind):
        if kind == "empty":
            continue
        lo, hi = poses[plan.src_lo[slot]], poses[plan.src_hi[slot]]
        if kind != "interp":
            detected[slot], landmarks[slot], world[slot] = lo
        elif lo[0] and hi[0]:
            alpha = plan.weight[slot]
            detected[slot] = True
            for target, a, b in ((landmarks, lo[1], hi[1]), (world, lo[2], hi[2])):
                target[slot, :, :3] = a[:, :3] + alpha * (b[:, :3] - a[:, :3])
                target[slot, :, 3:] = np.minimum(a[:, 3:], b[:, 3:])
        else:
            actual_kind[slot] = "empty"
    return {
        "landmarks": landmarks, "world_landmarks": world, "pose_detected": detected,
        "frame_index": np.arange(n, dtype=np.int64),
        "timestamp_msec_raw": plan.timestamps_msec_raw,
        "timestamp_ms": detector_timestamps(plan.timestamps_msec_raw, np.arange(n)),
        "slot_times_ms": plan.slot_times_ms, "slot_kind": actual_kind,
        "slot_kind_planned": plan.slot_kind, "src_lo": plan.src_lo, "src_hi": plan.src_hi,
        "weight": plan.weight, "needed_frames": plan.needed_frames,
    }
