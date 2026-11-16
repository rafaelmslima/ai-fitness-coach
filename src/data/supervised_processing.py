"""Preparação multissessão: validação, janelas e alertas descritivos; sem treino."""

from dataclasses import asdict, dataclass
import math

import numpy as np

from src.data.selection import approved_segments
from src.features.extraction import AGGREGATIONS, FEATURE_NAMES, GeometryPolicy, aggregate_windows, compute_frame_features
from src.features.pipeline import validate_masks
from src.pose.quality import QualityPolicy, analyze_arrays

WINDOW_NAMES = tuple(f"{name}__{stat}" for name in FEATURE_NAMES for stat in AGGREGATIONS)
MAJOR_JOINTS = (11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)


@dataclass(frozen=True)
class MotionReviewPolicy:
    low_speed_body_per_second: float = .15
    low_motion_fraction: float = .8
    minimum_pair_coverage: float = .8
    minimum_visible_joints: int = 6

    def __post_init__(self):
        if (not math.isfinite(self.low_speed_body_per_second) or self.low_speed_body_per_second <= 0
                or not 0 < self.low_motion_fraction <= 1 or not 0 < self.minimum_pair_coverage <= 1
                or not 1 <= self.minimum_visible_joints <= len(MAJOR_JOINTS)):
            raise ValueError("Política de alerta de movimento inválida.")


def plan_session(manifest, participant_id, split):
    if type(participant_id) is not int or participant_id < 0 or split not in ("train", "validation", "test"):
        raise ValueError("Participante/grupo inválido.")
    selected = approved_segments(manifest)
    entries = {e["id"]: e for e in manifest["entries"]}
    result = []
    for segment in selected:
        entry = entries[segment["id"]]
        if segment["session"] != manifest["session"] or segment["repetitions"] is not None:
            raise ValueError("Identificação/repetições inválidas.")
        result.append({"segment": segment, "participant_id": participant_id, "split": split,
                       "source_csv_record": entry["source_csv_record"],
                       "human_review": entry["human_review"],
                       "human_motion_interruption": bool(entry["human_review"].get("motion_interruption_reported", False))})
    return result


def identities(plan, n):
    s = plan["segment"]
    return {"participant_id": np.full(n, plan["participant_id"], dtype=np.int64),
            "session": np.full(n, s["session"]), "segment_id": np.full(n, s["id"]),
            "exercise": np.full(n, s["exercise"]), "source_csv_record": np.full(n, plan["source_csv_record"], dtype=np.int64)}


def derive_features(arrays, width, height, plan):
    quality, masks, motion = analyze_arrays(arrays, width, height, QualityPolicy())
    validate_masks(arrays, masks)
    computed = compute_frame_features(arrays["landmarks"][..., :2], masks["valid_landmark"], masks["valid_temporal_pair_xy"],
                                      arrays["frame_index"], motion["time_ms"], width, height, GeometryPolicy())
    aggregation = aggregate_windows(computed["values"], computed["valid"], arrays["frame_index"], motion["time_ms"], 30, 30, .8)
    frames = {**identities(plan, len(arrays["frame_index"])), "frame_index": arrays["frame_index"].copy(),
              "timestamp_msec": motion["time_ms"].copy(), "timestamp_ms": arrays["timestamp_ms"].copy(),
              "values": computed["values"], "valid": computed["valid"], "feature_names": np.asarray(FEATURE_NAMES)}
    rows = aggregation["rows"]
    windows = identities(plan, len(rows))
    for key in ("frame_start", "frame_end", "frame_count", "timestamp_start_msec", "timestamp_end_msec"):
        windows[key] = np.asarray([r[key] for r in rows], dtype=float if "timestamp" in key else np.int64)
    for key, columns, dtype in (("values", 36, float), ("valid", 36, bool), ("valid_count", 9, np.int64), ("coverage", 9, float)):
        windows[key] = np.asarray([r[key] for r in rows], dtype=dtype).reshape(len(rows), columns)
    windows["feature_names"] = np.asarray(WINDOW_NAMES)
    return {"quality": quality, "masks": masks, "motion": motion, "normalization": computed["normalization"],
            "frames": frames, "windows": windows, "uncovered_frames": aggregation["uncovered_frames"]}


def validate_feature_table(table, window=False):
    expected = WINDOW_NAMES if window else FEATURE_NAMES
    n = len(table["values"])
    if tuple(table["feature_names"]) != expected or table["values"].shape != (n, len(expected)):
        raise ValueError("Ordem/esquema dos atributos divergente.")
    valid = table["valid"]
    if valid.shape != table["values"].shape or valid.dtype != np.bool_:
        raise ValueError("Máscara de atributos inválida.")
    if not np.isfinite(table["values"][valid]).all() or not np.isnan(table["values"][~valid]).all():
        raise ValueError("Ausentes devem permanecer NaN; válidos devem ser finitos.")
    if any(v.dtype.hasobject for v in table.values()):
        raise ValueError("Dados com objetos/pickle não são aceitos.")
    if window:
        if table["coverage"].shape != (n, 9) or table["valid_count"].shape != (n, 9):
            raise ValueError("Cobertura de janelas inválida.")
        if not np.array_equal(table["coverage"], table["valid_count"] / 30):
            raise ValueError("Contagens/coberturas inconsistentes.")
        if not np.array_equal(valid, np.repeat(table["coverage"] >= .8, 4, axis=1)):
            raise ValueError("Elegibilidade deve seguir 80% por atributo.")
        if not np.all(table["frame_end"] - table["frame_start"] + 1 == 30):
            raise ValueError("Janelas devem conter exatamente 30 frames.")


def combine_tables(tables, window=False):
    if not tables:
        raise ValueError("Nenhum segmento concluído para consolidar.")
    for table in tables:
        validate_feature_table(table, window)
    keys = set(tables[0])
    if any(set(t) != keys for t in tables):
        raise ValueError("Colunas divergentes entre segmentos.")
    result = {key: (tables[0][key].copy() if key == "feature_names" else np.concatenate([t[key] for t in tables])) for key in tables[0]}
    validate_feature_table(result, window)
    return result


def check_participant_split(table):
    people = {}
    for person, split in zip(table["participant_id"], table["split"]):
        if str(split) not in ("train", "validation", "test"):
            raise ValueError("Grupo desconhecido.")
        previous = people.setdefault(int(person), str(split))
        if previous != str(split):
            raise ValueError("Vazamento: participante aparece em mais de um grupo.")
    return people


def motion_review(arrays, masks, time_ms, normalization, width, height, windows, *, human_interruption=False,
                  policy=MotionReviewPolicy()):
    """Pouco movimento é candidato de revisão, nunca nova classe/resto confirmado."""
    n = len(arrays["frame_index"])
    speed = np.full(n, np.nan)
    scale = normalization["scale_px"]
    if scale is not None:
        reference = normalization["reference_frame"]
        xy = arrays["landmarks"][..., :2] * np.array([width, height])
        dt = np.diff(time_ms) / 1000
        pairs = masks["valid_temporal_pair_xy"][1:, MAJOR_JOINTS].copy()
        pairs &= (arrays["frame_index"][1:] >= reference)[:, None]
        pairs &= (arrays["frame_index"][:-1] >= reference)[:, None]
        values = np.linalg.norm(np.diff(xy[:, MAJOR_JOINTS], axis=0), axis=-1) / scale / dt[:, None]
        values[~pairs] = np.nan
        # Ao menos um punho e seis pontos: corpo parado com braços não observáveis
        # não pode ser interpretado automaticamente como pausa.
        enough = (pairs.sum(axis=1) >= policy.minimum_visible_joints) & pairs[:, (4, 5)].any(axis=1)
        for i in np.flatnonzero(enough):
            speed[i + 1] = np.nanmax(values[i])
    events = []
    for i in range(len(windows["values"])):
        start, end = int(windows["frame_start"][i]), int(windows["frame_end"][i])
        observed = (arrays["frame_index"] >= start) & (arrays["frame_index"] <= end)
        frame_speeds = speed[observed]
        # Não usar a transição do frame anterior à janela.
        frame_speeds = frame_speeds[1:]
        finite = frame_speeds[np.isfinite(frame_speeds)]
        coverage = len(finite) / max(1, len(frame_speeds))
        low_fraction = float((finite < policy.low_speed_body_per_second).mean()) if len(finite) else None
        low_motion = coverage >= policy.minimum_pair_coverage and low_fraction >= policy.low_motion_fraction
        reasons = []
        if human_interruption:
            reasons.append("human_reported_pause_or_transition_unlocalized")
        if low_motion:
            reasons.append("low_motion_candidate_not_confirmed_pause")
        if coverage < policy.minimum_pair_coverage:
            reasons.append("insufficient_motion_observability")
        events.append({"frame_start": start, "frame_end": end, "motion_pair_coverage": coverage,
                       "low_motion_fraction": low_fraction, "max_joint_speed_median_body_per_s": float(np.median(finite)) if len(finite) else None,
                       "reasons": reasons, "label_status": "needs_review" if reasons else "segment_label_candidate",
                       "original_segment_label_unchanged": True})
    return {"policy": asdict(policy), "frame_max_joint_speed_body_per_s": speed, "windows": events}
