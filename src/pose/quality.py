"""Auditoria de poses já extraídas: estatísticas, máscaras e alertas, sem corrigir dados."""

from dataclasses import dataclass
from datetime import datetime, UTC
import json
import math
from pathlib import Path

import numpy as np

from src.pose.extraction import FIELDS, LANDMARK_NAMES, validate_arrays


REASON_BITS = {"no_pose": 1, "nonfinite_xyz": 2, "missing_score": 4,
               "low_visibility": 8, "low_presence": 16, "outside_image": 32, "score_out_of_range": 64}
REVIEW_STATUSES = ("aprovado", "aprovado_com_ressalvas", "reprovado", "pendente")
JOINT_GROUPS = {"squats": ("hip", "knee", "ankle"),
                "bicep_curls": ("shoulder", "elbow", "wrist"),
                "jumping_jacks": ("shoulder", "wrist", "hip", "ankle")}


@dataclass(frozen=True)
class QualityPolicy:
    visibility_min: float = .5
    presence_min: float = .5
    mad_multiplier: float = 6.0
    xy_speed_floor: float = 1.0  # frações da diagonal da imagem / segundo
    z_speed_floor: float = 2.0   # unidades Z normalizadas / segundo; não metros
    min_motion_samples: int = 20

    def __post_init__(self):
        if not all(math.isfinite(v) and 0 <= v <= 1 for v in (self.visibility_min, self.presence_min)):
            raise ValueError("Limiares de score devem estar entre 0 e 1.")
        if not all(math.isfinite(v) and v > 0 for v in (self.mad_multiplier, self.xy_speed_floor, self.z_speed_floor)):
            raise ValueError("Limiares de movimento devem ser finitos e positivos.")
        if type(self.min_motion_samples) is not int or self.min_motion_samples < 2:
            raise ValueError("Número mínimo de amostras inválido.")


def finite_stats(values):
    values = np.asarray(values)
    finite = values[np.isfinite(values)]
    if not finite.size:
        return {"count": 0, "min": None, "max": None, "mean": None, "median": None, "p05": None, "p95": None, "std": None}
    return {"count": int(finite.size), "min": float(finite.min()), "max": float(finite.max()),
            "mean": float(finite.mean()), "median": float(np.median(finite)),
            "p05": float(np.percentile(finite, 5)), "p95": float(np.percentile(finite, 95)), "std": float(finite.std())}


def load_extracted_segment(directory, segment):
    """Valida esquema e igualdade exata NPZ/JSONL, inclusive ausências opcionais."""
    directory = Path(directory)
    with np.load(directory / "landmarks.npz", allow_pickle=False) as archive:
        arrays = {key: archive[key] for key in archive.files}
    start, end = segment["video_frames"]["start"], segment["video_frames"]["end"]
    n = end - start + 1
    required = {"frame_index", "timestamp_ms", "timestamp_msec_raw", "timestamp_source", "timestamp_fallback_reason",
                "session", "segment_id", "exercise", "pose_detected", "landmarks", "world_landmarks",
                "in_frame_xy", "score_available", "low_visibility", "low_presence", "usable_for_overlay"}
    if not required <= arrays.keys():
        raise ValueError("Campos obrigatórios ausentes no NPZ.")
    if arrays["pose_detected"].shape != (n,) or arrays["pose_detected"].dtype != np.bool_:
        raise ValueError("Esquema da máscara de pose inválido.")
    validate_arrays(arrays, start, end)
    for key in ("frame_index", "timestamp_ms"):
        if arrays[key].dtype.kind not in "iu":
            raise ValueError("Índices e timestamps devem ser inteiros.")
    for key in ("landmarks", "world_landmarks", "timestamp_msec_raw"):
        if arrays[key].dtype.kind != "f":
            raise ValueError("Coordenadas/scores/PTS devem ser arrays de ponto flutuante.")
    for key, shape in (("in_frame_xy", (n, 33)), ("score_available", (n, 33, 2)),
                       ("low_visibility", (n, 33)), ("low_presence", (n, 33)), ("usable_for_overlay", (n, 33))):
        if arrays[key].dtype != np.bool_ or arrays[key].shape != shape:
            raise ValueError(f"Máscara inválida: {key}.")
    identities = {"session": segment["session"], "segment_id": segment["id"], "exercise": segment["exercise"]}
    if any(arrays[key].dtype.kind != "U" for key in (*identities, "timestamp_source", "timestamp_fallback_reason")):
        raise ValueError("Identificação/origem temporal devem ser strings Unicode.")
    if any(not np.all(arrays[key] == value) for key, value in identities.items()):
        raise ValueError("Identificação do segmento divergente.")
    rows = []
    with (directory / "raw_results.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            rows.append(json.loads(line))
    if len(rows) != n:
        raise ValueError("Quantidade de registros JSONL divergente.")
    for i, row in enumerate(rows):
        expected = {**identities, "frame_index": int(arrays["frame_index"][i]),
                    "timestamp_ms": int(arrays["timestamp_ms"][i]), "pose_detected": bool(arrays["pose_detected"][i]),
                    "timestamp_source": str(arrays["timestamp_source"][i]),
                    "timestamp_fallback_reason": str(arrays["timestamp_fallback_reason"][i]) or None}
        if any(row.get(key) != value for key, value in expected.items()):
            raise ValueError("Identificação/tempo/detecção divergente entre JSONL e NPZ.")
        raw_time = np.nan if row["timestamp_msec_raw"] is None else row["timestamp_msec_raw"]
        if not np.array_equal(np.asarray(raw_time), arrays["timestamp_msec_raw"][i], equal_nan=True):
            raise ValueError("PTS bruto divergente.")
        for source, target in (("pose_landmarks", "landmarks"), ("pose_world_landmarks", "world_landmarks")):
            poses = row["result"][source]
            if len(poses) > 1 or (poses and len(poses[0]) != 33):
                raise ValueError("JSONL deve conter zero/uma pose de 33 pontos.")
            if source == "pose_landmarks" and bool(poses) != expected["pose_detected"]:
                raise ValueError("Detecção JSONL inconsistente.")
            values = np.full((33, 5), np.nan)
            if poses:
                values = np.asarray([[np.nan if p.get(k) is None else p[k] for k in FIELDS] for p in poses[0]], dtype=float)
            if not np.array_equal(values, arrays[target][i], equal_nan=True):
                raise ValueError("Valores brutos JSONL/NPZ divergentes.")
    return arrays


def landmark_masks(landmarks, detected, policy=QualityPolicy()):
    lm = np.asarray(landmarks)
    detected = np.asarray(detected)
    if lm.ndim != 3 or lm.shape[1:] != (33, 5) or detected.shape != (len(lm),) or detected.dtype != np.bool_:
        raise ValueError("Esquema de landmarks/detecção inválido.")
    scores = lm[..., 3:5]
    finite_scores = np.isfinite(scores)
    finite_xy = np.isfinite(lm[..., :2]).all(axis=-1)
    outside = finite_xy & ((lm[..., :2] < 0).any(axis=-1) | (lm[..., :2] > 1).any(axis=-1))
    flags = {
        "no_pose": np.broadcast_to(~detected[:, None], lm.shape[:2]),
        "nonfinite_xyz": ~np.isfinite(lm[..., :3]).all(axis=-1),
        "missing_score": ~finite_scores.all(axis=-1),
        "low_visibility": finite_scores[..., 0] & (lm[..., 3] < policy.visibility_min),
        "low_presence": finite_scores[..., 1] & (lm[..., 4] < policy.presence_min),
        "outside_image": outside,
        "score_out_of_range": (finite_scores & ((scores < 0) | (scores > 1))).any(axis=-1),
    }
    reason_bits = np.zeros(lm.shape[:2], dtype=np.uint16)
    for name, flag in flags.items():
        reason_bits[flag] |= REASON_BITS[name]
    return {**flags, "reason_bits": reason_bits, "valid_landmark": reason_bits == 0}


def robust_motion_threshold(values, floor, policy):
    finite = np.asarray(values)[np.isfinite(values)]
    median = float(np.median(finite)) if finite.size else None
    mad = float(np.median(np.abs(finite - median))) if finite.size else None
    enough = finite.size >= policy.min_motion_samples
    limit = max(floor, median + policy.mad_multiplier * 1.4826 * mad) if enough else floor
    return {"threshold": float(limit), "median": median, "mad": mad, "samples": int(finite.size),
            "baseline": "median_mad_with_floor" if enough else "absolute_floor_insufficient_samples"}


def temporal_analysis(arrays, width, height, policy=QualityPolicy()):
    """Transição i-1 -> i; não conecta lacunas, ausência de pose ou segmentos."""
    if not all(math.isfinite(v) and v > 0 for v in (width, height)):
        raise ValueError("Dimensões da imagem inválidas.")
    raw_pts = arrays["timestamp_msec_raw"]
    use_raw = bool(np.isfinite(raw_pts).all() and (raw_pts >= 0).all() and (np.diff(raw_pts) > 0).all())
    time_ms = raw_pts.copy() if use_raw else arrays["timestamp_ms"].astype(float)
    if not np.isfinite(time_ms).all() or not (np.diff(time_ms) > 0).all():
        raise ValueError("Timestamps inválidos para análise temporal.")
    xyz = arrays["landmarks"][..., :3]
    n = len(xyz)
    observed = np.zeros((n, 33), dtype=bool)
    observed[1:] = (np.isfinite(xyz[1:]).all(axis=-1) & np.isfinite(xyz[:-1]).all(axis=-1)
                    & arrays["pose_detected"][1:, None] & arrays["pose_detected"][:-1, None]
                    & (np.diff(arrays["frame_index"]) == 1)[:, None])
    delta = np.full_like(xyz, np.nan, dtype=float)
    with np.errstate(invalid="ignore"):
        delta[1:] = np.diff(xyz, axis=0)
    delta[~observed] = np.nan
    xy_speed = np.full((n, 33), np.nan)
    z_speed = np.full((n, 33), np.nan)
    dt = np.diff(time_ms)[:, None] / 1000
    xy_speed[1:] = np.hypot(delta[1:, :, 0] * width, delta[1:, :, 1] * height) / math.hypot(width, height) / dt
    z_speed[1:] = np.abs(delta[1:, :, 2]) / dt
    thresholds_xy, thresholds_z = [], []
    alert_xy, alert_z = np.zeros_like(observed), np.zeros_like(observed)
    for j in range(33):
        xy = robust_motion_threshold(xy_speed[:, j], policy.xy_speed_floor, policy)
        z = robust_motion_threshold(z_speed[:, j], policy.z_speed_floor, policy)
        thresholds_xy.append(xy)
        thresholds_z.append(z)
        alert_xy[:, j] = observed[:, j] & (xy_speed[:, j] > xy["threshold"])
        alert_z[:, j] = observed[:, j] & (z_speed[:, j] > z["threshold"])
    return {"time_ms": time_ms, "time_source": "opencv_pts" if use_raw else "mediapipe_timestamp_ms",
            "observed_pair": observed, "delta_xyz": delta, "xy_speed": xy_speed, "z_speed": z_speed,
            "thresholds_xy": thresholds_xy, "thresholds_z": thresholds_z,
            "candidate_jump_xy": alert_xy, "candidate_jump_z": alert_z}


def analyze_arrays(arrays, width, height, policy=QualityPolicy()):
    masks = landmark_masks(arrays["landmarks"], arrays["pose_detected"], policy)
    motion = temporal_analysis(arrays, width, height, policy)
    temporal_valid = np.zeros_like(masks["valid_landmark"])
    temporal_valid[1:] = masks["valid_landmark"][1:] & masks["valid_landmark"][:-1]
    temporal_xy = temporal_valid & motion["observed_pair"] & ~motion["candidate_jump_xy"]
    temporal_valid = temporal_xy & ~motion["candidate_jump_z"]
    derived = {"frame_index": arrays["frame_index"].copy(), "timestamp_ms": arrays["timestamp_ms"].copy(),
               "reason_bits": masks["reason_bits"], "valid_landmark": masks["valid_landmark"],
               "valid_world_coordinates": masks["valid_landmark"] & np.isfinite(arrays["world_landmarks"][..., :3]).all(axis=-1),
               "observed_pair": motion["observed_pair"], "candidate_jump_xy": motion["candidate_jump_xy"],
               "candidate_jump_z": motion["candidate_jump_z"], "valid_temporal_pair_xy": temporal_xy,
               "valid_temporal_pair": temporal_valid}
    joints, events = {}, []
    for j, name in enumerate(LANDMARK_NAMES):
        lm = arrays["landmarks"][:, j]
        joints[name] = {
            "landmark_index": j, "visibility": finite_stats(lm[:, 3]), "presence": finite_stats(lm[:, 4]),
            "coordinates_image": {k: finite_stats(lm[:, axis]) for axis, k in enumerate("xyz")},
            "coordinates_world": {k: finite_stats(arrays["world_landmarks"][:, j, axis]) for axis, k in enumerate("xyz")},
            "abs_delta_image": {k: finite_stats(np.abs(motion["delta_xyz"][:, j, axis])) for axis, k in enumerate("xyz")},
            "xy_speed_diagonals_per_second": finite_stats(motion["xy_speed"][:, j]),
            "abs_z_speed_units_per_second": finite_stats(motion["z_speed"][:, j]),
            "flags_frames": {key: int(masks[key][:, j].sum()) for key in REASON_BITS},
            "valid_landmark_frames": int(derived["valid_landmark"][:, j].sum()),
            "valid_temporal_pairs_xy": int(temporal_xy[:, j].sum()),
            "valid_temporal_pairs": int(temporal_valid[:, j].sum()),
            "xy_threshold": motion["thresholds_xy"][j], "z_threshold": motion["thresholds_z"][j],
            "candidate_jump_xy_count": int(motion["candidate_jump_xy"][:, j].sum()),
            "candidate_jump_z_count": int(motion["candidate_jump_z"][:, j].sum()),
        }
        for i in np.flatnonzero(motion["candidate_jump_xy"][:, j] | motion["candidate_jump_z"][:, j]):
            events.append({"landmark": name, "from_frame": int(arrays["frame_index"][i - 1]),
                           "to_frame": int(arrays["frame_index"][i]), "candidate_xy": bool(motion["candidate_jump_xy"][i, j]),
                           "candidate_z": bool(motion["candidate_jump_z"][i, j]),
                           "xy_speed": float(motion["xy_speed"][i, j]), "abs_z_speed": float(motion["z_speed"][i, j]),
                           "endpoints_pass_static_mask": bool(masks["valid_landmark"][i, j] and masks["valid_landmark"][i - 1, j]),
                           "status": "candidate_requires_visual_review"})
    summary = {"frames": len(arrays["frame_index"]), "frames_with_pose": int(arrays["pose_detected"].sum()),
               "landmark_observations": int(masks["valid_landmark"].size),
               "valid_landmark_observations": int(masks["valid_landmark"].sum()),
               "flag_counts": {key: int(masks[key].sum()) for key in REASON_BITS},
               "candidate_transitions": len(events), "candidate_frame_transitions": len({e["to_frame"] for e in events}),
               "candidate_xy": int(motion["candidate_jump_xy"].sum()),
               "candidate_z": int(motion["candidate_jump_z"].sum()), "time_source": motion["time_source"],
               "joints": joints, "temporal_candidates": sorted(events, key=lambda e: (e["to_frame"], e["landmark"]))}
    return summary, derived, motion


def validate_review(review, report, report_sha256):
    """Valida registro manual, sem converter scores em aprovação humana."""
    if review.get("schema_version") != 1 or review.get("quality_report_sha256") != report_sha256:
        raise ValueError("Versão ou vínculo do relatório de revisão inválido.")
    entries = review.get("segments", [])
    expected = {s["segment"]["id"] for s in report["segments"]}
    if len(entries) != len(expected) or {e.get("segment_id") for e in entries} != expected:
        raise ValueError("A revisão deve cobrir exatamente os três segmentos.")
    for entry in entries:
        if entry.get("status") not in REVIEW_STATUSES:
            raise ValueError("Status de revisão inválido.")
        if entry["status"] != "pendente":
            if entry.get("decision_origin") != "explicit_human_review":
                raise ValueError("Decisão deve ser explicitamente humana.")
            if any(not isinstance(entry.get(k), str) or not entry[k].strip() for k in ("reviewer", "reason", "recorded_at")):
                raise ValueError("Decisão exige revisor, justificativa e data de registro.")
            try:
                date = datetime.fromisoformat(entry["recorded_at"])
            except ValueError as error:
                raise ValueError("Data de registro inválida.") from error
            if date.tzinfo is None or date.utcoffset() is None:
                raise ValueError("Data de registro deve ter fuso horário.")
    return True
