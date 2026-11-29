"""Conexão local dos motores existentes; independente de Streamlit e HTTP."""

from dataclasses import dataclass, replace
from time import perf_counter

from src.pipeline.contract import AnalysisResult
from src.models.video_engine import VideoClassification, classify_video
from src.models.temporal_grid import TemporalMode
from src.counting.counter import temporal_feature_mask
from src.counting.counter_v2 import RefinedCountResult, count_repetitions_v2
from src.features.extraction import FEATURE_NAMES


@dataclass(slots=True)
class AnalysisDiagnostics:
    """Resultado e diagnósticos para uso Python local. A fachada retorna só result."""

    result: AnalysisResult
    classification: VideoClassification
    counting: RefinedCountResult | None
    timings_seconds: dict[str, float]


def analyze_video_impl(video_path: str, *, temporal_mode: TemporalMode = "grid30") -> AnalysisResult:
    return analyze_video_detailed(video_path, temporal_mode=temporal_mode).result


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
            classified = replace(classified, message="[INSUFFICIENT_POSE] Nenhuma pose foi detectada no vídeo.")
        timings["total"] = perf_counter() - started
        return AnalysisDiagnostics(classified, analysis, None, timings)

    arrays = analysis.arrays
    count = count_repetitions_v2(
        classified.exercise,
        arrays["frame_features"],
        arrays["timestamp_msec_raw"],
        arrays["frame_features_valid"],
        feature_names=FEATURE_NAMES,
        frame_index=arrays["frame_index"],
        temporal_valid=temporal_feature_mask(arrays["mask_valid_temporal_pair_xy"]),
    )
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
    result = AnalysisResult(
        status="success",
        exercise=classified.exercise,
        repetitions=count.repetitions if count.status == "ok" else None,
        confidence=None,
        message="Análise real concluída com os modelos locais.",
        warnings=list(dict.fromkeys(warnings)),
        duration_seconds=classified.duration_seconds,
        processed_frames=classified.processed_frames,
    )
    timings["total"] = perf_counter() - started
    return AnalysisDiagnostics(result, analysis, count, timings)
