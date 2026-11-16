"""Nove atributos XY por frame e agregação local, sem treino/normalização estatística."""

from dataclasses import dataclass
import math
import numpy as np

from src.features.geometry import angle_degrees, to_pixels


ANGLE_SPECS = (
    ("left_knee_angle_deg", (23, 25, 27)), ("right_knee_angle_deg", (24, 26, 28)),
    ("left_elbow_angle_deg", (11, 13, 15)), ("right_elbow_angle_deg", (12, 14, 16)),
    ("left_shoulder_angle_deg", (23, 11, 13)), ("right_shoulder_angle_deg", (24, 12, 14)),
)
FEATURE_NAMES = tuple(name for name, _ in ANGLE_SPECS) + (
    "ankle_distance_body", "hip_vertical_displacement_body", "hip_vertical_velocity_body_per_s",
)
AGGREGATIONS = ("mean", "std", "min", "max")
TORSO_IDS = (11, 12, 23, 24)


@dataclass(frozen=True)
class GeometryPolicy:
    min_vector_length_px: float = 1.0
    min_body_scale_px: float = 20.0

    def __post_init__(self):
        if not all(math.isfinite(v) and v > 0 for v in (self.min_vector_length_px, self.min_body_scale_px)):
            raise ValueError("Limites geométricos devem ser finitos e positivos.")


def feature_schema():
    result = [{"name": name, "unit": "degrees", "landmarks": ids, "vertex": ids[1],
               "mask": "all three static masks and both vectors >= min_vector_length_px"} for name, ids in ANGLE_SPECS]
    result += [
        {"name": FEATURE_NAMES[6], "unit": "reference_torso_lengths", "landmarks": (27, 28),
         "normalization_reference_landmarks": TORSO_IDS, "mask": "both ankles valid and causal body reference available"},
        {"name": FEATURE_NAMES[7], "unit": "reference_torso_lengths_per_frame_step", "landmarks": (23, 24),
         "normalization_reference_landmarks": TORSO_IDS, "mask": "both hips at both consecutive frames; XY temporal masks; reference available at both frames",
         "direction": "positive downward in the image; current minus previous hip midpoint Y"},
        {"name": FEATURE_NAMES[8], "unit": "reference_torso_lengths_per_second", "landmarks": (23, 24),
         "normalization_reference_landmarks": TORSO_IDS, "mask": "same as displacement; positive timestamp difference",
         "direction": "positive downward; displacement divided by actual dt"},
    ]
    return result


def validate_sequence(frame_index, time_msec):
    frames, times = np.asarray(frame_index), np.asarray(time_msec)
    if frames.ndim != 1 or frames.dtype.kind not in "iu" or not len(frames) or (frames < 0).any() or not (np.diff(frames) > 0).all():
        raise ValueError("Frames devem ser inteiros não negativos, ordenados e sem duplicatas.")
    if times.shape != frames.shape or not np.isfinite(times).all() or (times < 0).any() or not (np.diff(times) > 0).all():
        raise ValueError("Timestamps devem ser finitos, não negativos e crescentes.")


def compute_frame_features(xy_normalized, static_mask, temporal_mask_xy, frame_index, time_msec,
                           width, height, policy=GeometryPolicy()):
    validate_sequence(frame_index, time_msec)
    xy = np.asarray(xy_normalized, dtype=float)
    static_mask, temporal_mask_xy = np.asarray(static_mask), np.asarray(temporal_mask_xy)
    n = len(frame_index)
    if xy.shape != (n, 33, 2) or any(m.shape != (n, 33) or m.dtype != np.bool_ for m in (static_mask, temporal_mask_xy)):
        raise ValueError("Esperados apenas XY (N,33,2) e máscaras booleanas (N,33).")
    pixels = to_pixels(xy, width, height)
    available = static_mask & np.isfinite(pixels).all(axis=-1)
    values = np.full((n, len(FEATURE_NAMES)), np.nan)
    valid = np.zeros_like(values, dtype=bool)
    for j, (_, ids) in enumerate(ANGLE_SPECS):
        values[:, j], valid[:, j] = angle_degrees(pixels[:, ids[0]], pixels[:, ids[1]], pixels[:, ids[2]],
                                                available[:, ids].all(axis=1), policy.min_vector_length_px)
    # Referência causal fixa do primeiro tronco válido; não usa mediana global,
    # classe, avaliação futura nem estatísticas de outros segmentos.
    reference_index, scale = None, None
    for i in range(n):
        if not available[i, TORSO_IDS].all():
            continue
        lengths = np.array([np.linalg.norm(pixels[i, 11] - pixels[i, 23]), np.linalg.norm(pixels[i, 12] - pixels[i, 24])])
        candidate = float(lengths.mean())
        if (lengths >= policy.min_vector_length_px).all() and candidate >= policy.min_body_scale_px:
            reference_index, scale = i, candidate
            break
    normalization = {"method": "first_valid_causal_torso_anchor_per_segment", "reference_landmarks": TORSO_IDS,
                     "reference_frame": None, "reference_timestamp_msec": None, "scale_px": scale,
                     "future_frames_or_other_segments_used": False}
    if reference_index is not None:
        normalization.update(reference_frame=int(frame_index[reference_index]), reference_timestamp_msec=float(time_msec[reference_index]))
        scale_ready = np.arange(n) >= reference_index
        valid[:, 6] = scale_ready & available[:, (27, 28)].all(axis=1)
        distances = np.linalg.norm(pixels[:, 27] - pixels[:, 28], axis=-1)
        values[valid[:, 6], 6] = distances[valid[:, 6]] / scale
        pair_valid = np.zeros(n, dtype=bool)
        pair_valid[1:] = (scale_ready[1:] & scale_ready[:-1]
                          & available[1:, (23, 24)].all(axis=1) & available[:-1, (23, 24)].all(axis=1)
                          & temporal_mask_xy[1:, (23, 24)].all(axis=1) & (np.diff(frame_index) == 1))
        hip_y = pixels[:, (23, 24), 1].mean(axis=1)
        dy, dt = np.full(n, np.nan), np.full(n, np.nan)
        dy[1:] = np.diff(hip_y) / scale
        dt[1:] = np.diff(time_msec) / 1000
        valid[:, 7] = valid[:, 8] = pair_valid
        values[pair_valid, 7] = dy[pair_valid]
        values[pair_valid, 8] = dy[pair_valid] / dt[pair_valid]
    return {"values": values, "valid": valid, "normalization": normalization}


def validate_window_parameters(window_frames, stride_frames=None, min_coverage=.8):
    stride_frames = window_frames if stride_frames is None else stride_frames
    if any(type(v) is not int or v <= 0 for v in (window_frames, stride_frames)):
        raise ValueError("Tamanho e passo da janela devem ser inteiros positivos.")
    if not math.isfinite(min_coverage) or not 0 < min_coverage <= 1:
        raise ValueError("Cobertura mínima deve estar em (0,1].")
    return stride_frames


def aggregate_windows(values, valid, frame_index, time_msec, window_frames=30, stride_frames=None, min_coverage=.8):
    """Janelas completas, sem cruzar lacunas. Ausência permanece NaN + máscara."""
    stride_frames = validate_window_parameters(window_frames, stride_frames, min_coverage)
    validate_sequence(frame_index, time_msec)
    values, valid = np.asarray(values), np.asarray(valid)
    if values.shape != (len(frame_index), len(FEATURE_NAMES)) or valid.shape != values.shape or valid.dtype != np.bool_:
        raise ValueError("Esquema de atributos/máscaras inválido.")
    if not np.isfinite(values[valid]).all() or not np.isnan(values[~valid]).all():
        raise ValueError("Válidos devem ser finitos e ausentes devem ser NaN.")
    boundaries = [0, *list(np.flatnonzero(np.diff(frame_index) != 1) + 1), len(frame_index)]
    rows, covered = [], np.zeros(len(frame_index), dtype=bool)
    for left, right in zip(boundaries, boundaries[1:]):
        for first in range(left, right - window_frames + 1, stride_frames):
            end = first + window_frames
            counts = valid[first:end].sum(axis=0)
            coverage = counts / window_frames
            eligible = (counts > 0) & (coverage >= min_coverage)
            aggregate = np.full((len(FEATURE_NAMES), len(AGGREGATIONS)), np.nan)
            for j in np.flatnonzero(eligible):
                data = values[first:end, j][valid[first:end, j]]
                aggregate[j] = (data.mean(), data.std(ddof=0), data.min(), data.max())
            rows.append({"start_offset": first, "end_offset": end - 1, "frame_start": int(frame_index[first]),
                         "frame_end": int(frame_index[end - 1]), "timestamp_start_msec": float(time_msec[first]),
                         "timestamp_end_msec": float(time_msec[end - 1]), "frame_count": window_frames,
                         "values": aggregate.ravel(), "valid": np.repeat(eligible, len(AGGREGATIONS)),
                         "valid_count": counts, "coverage": coverage})
            covered[first:end] = True
    return {"rows": rows, "uncovered_frames": np.asarray(frame_index)[~covered].tolist(),
            "window_frames": window_frames, "stride_frames": stride_frames, "min_coverage": min_coverage,
            "overlapping": stride_frames < window_frames, "aggregation_names": AGGREGATIONS,
            "feature_names": [f"{name}__{stat}" for name in FEATURE_NAMES for stat in AGGREGATIONS]}
