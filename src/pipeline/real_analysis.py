"""Conexão local dos motores existentes; independente de Streamlit e HTTP."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from time import perf_counter

import numpy as np

from src.pipeline.contract import AnalysisResult
from src.pipeline.user_messages import friendly_error, friendly_warnings
from src.models.video_engine import VideoClassification, classify_video
from src.models.temporal_grid import TemporalMode
from src.counting.counter import temporal_feature_mask
from src.counting.counter_v2 import RefinedCountResult, count_repetitions_v2
from src.features.extraction import ANGLE_SPECS, FEATURE_NAMES, GeometryPolicy


@dataclass(slots=True)
class AnalysisDiagnostics:
    """Resultado e diagnósticos para uso Python local. A fachada retorna só result."""

    result: AnalysisResult
    classification: VideoClassification
    counting: RefinedCountResult | None
    timings_seconds: dict[str, float]
    technical_warnings: list[str] = field(default_factory=list)
    short_curl_forearm: bool = False


def analyze_video_impl(
    video_path: str, *, temporal_mode: TemporalMode = "grid30",
    on_diagnostics: Callable[[AnalysisDiagnostics], None] | None = None,
) -> AnalysisResult:
    details = analyze_video_detailed(video_path, temporal_mode=temporal_mode)
    if on_diagnostics is not None:
        on_diagnostics(details)
    return details.result


def _short_curl_forearm(analysis: VideoClassification, count: RefinedCountResult) -> bool:
    """Diagnostica um vetor projetado curto em um ponto de reset do contador."""
    if analysis.result.exercise != "bicep_curls" or count.repetitions is not None:
        return False
    resets = count.diagnostics.get("reset")
    if resets is None or not np.any(resets):
        return False
    arrays = analysis.arrays
    video = analysis.metadata["video"]
    size = np.array([video["pose_input_width"], video["pose_input_height"]])
    for column, arm in ((2, "left"), (3, "right")):
        if count.per_arm[arm]["repetitions"] is not None:
            continue
        _, joints = ANGLE_SPECS[column]
        frames = resets & ~arrays["frame_features_valid"][:, column]
        frames &= arrays["mask_valid_landmark"][:, joints].all(axis=1)
        xy = arrays["landmarks"][frames][:, joints, :2] * size
        if np.any(np.linalg.norm(xy[:, 2] - xy[:, 1], axis=1) < GeometryPolicy().min_vector_length_px):
            return True
    return False


def count_classification(analysis: VideoClassification) -> RefinedCountResult:
    """Contador v2 sobre uma classificação bem-sucedida (compartilhado por upload e ao vivo)."""
    arrays = analysis.arrays
    return count_repetitions_v2(
        analysis.result.exercise,
        arrays["frame_features"],
        arrays["timestamp_msec_raw"],
        arrays["frame_features_valid"],
        feature_names=FEATURE_NAMES,
        frame_index=arrays["frame_index"],
        temporal_valid=temporal_feature_mask(arrays["mask_valid_temporal_pair_xy"]),
    )


def analyze_video_detailed(video_path: str, *, temporal_mode: TemporalMode = "grid30") -> AnalysisDiagnostics:
    """Reúne votos, janelas, eventos e tempos sem executar novamente a pose."""
    started = perf_counter()
    analysis = classify_video(video_path, temporal_mode=temporal_mode)
    classification_finished = perf_counter()
    timings = {"classification": classification_finished - started}
    classified = analysis.result
    if classified.status == "error":
        if (classified.message.startswith("[NO_ELIGIBLE_WINDOWS]")
                and analysis.metadata.get("frames_with_pose") == 0):
            classified = replace(classified, message="[INSUFFICIENT_POSE]")
        result = replace(classified, warnings=[], message=friendly_error(classified.message, temporal_mode=temporal_mode))
        timings["total"] = perf_counter() - started
        return AnalysisDiagnostics(result, analysis, None, timings, list(classified.warnings))

    count = count_classification(analysis)
    timings["counting"] = perf_counter() - classification_finished
    warnings = list(classified.warnings)
    warnings += count.warnings
    warnings.append("[COUNTING_PRELIMINARY] Contador v2 preliminar, com divergências nas referências locais.")
    if count.status != "ok":
        warnings.append("[COUNTING_INCONCLUSIVE] Exercício classificado, mas a contagem não está disponível com qualidade suficiente.")
    if count.motion_mode:
        descriptions = {
            "alternating": "alternada",
            "bilateral": "bilateral simultânea",
            "bilateral_partial": "bilateral simultânea; movimento sem par não contado",
            "left_only": "somente braço esquerdo",
            "right_only": "somente braço direito",
            "mixed": "mista/inconclusiva",
            "no_complete_cycle": "nenhum ciclo completo observado",
            "undetermined_quality": "inconclusiva por qualidade",
            "undetermined_pairing": "inconclusiva por pareamento",
        }
        warnings.append(f"[CURL_MODE] Modalidade estimada de rosca: {descriptions.get(count.motion_mode, count.motion_mode)}.")
    short_forearm = _short_curl_forearm(analysis, count)
    result = AnalysisResult(
        status="success",
        exercise=classified.exercise,
        repetitions=count.repetitions if count.status == "ok" else None,
        confidence=None,
        message="Encontramos o exercício no vídeo.",
        warnings=friendly_warnings(analysis, count, short_curl_forearm=short_forearm),
        duration_seconds=classified.duration_seconds,
        processed_frames=classified.processed_frames,
    )
    timings["total"] = perf_counter() - started
    return AnalysisDiagnostics(result, analysis, count, timings, list(dict.fromkeys(warnings)), short_forearm)
