"""Fachada estável: valida caminho e carrega a análise real apenas sob demanda."""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from src.pipeline.contract import AnalysisResult, VIDEO_MIME_TYPES
from src.pipeline.user_messages import friendly_error

if TYPE_CHECKING:
    from src.models.temporal_grid import TemporalMode
    from src.pipeline.real_analysis import AnalysisDiagnostics

logger = logging.getLogger(__name__)


def analyze_video(
    video_path: str, *, temporal_mode: "TemporalMode" = "grid30",
    on_diagnostics: "Callable[[AnalysisDiagnostics], None] | None" = None,
) -> AnalysisResult:
    """Executa classificação e contador v2 locais; nunca usa demonstração implícita."""
    if not isinstance(video_path, str):
        raise TypeError("video_path deve ser str")
    if temporal_mode not in {"grid30", "strict"}:
        raise ValueError("temporal_mode deve ser grid30 ou strict.")
    if not video_path.strip():
        return AnalysisResult(status="error", message=friendly_error("[INVALID_PATH]"))
    if "://" in video_path:
        return AnalysisResult(status="error", message=friendly_error("[INVALID_PATH]"))
    try:
        path = Path(video_path)
        if path.suffix.lower() not in VIDEO_MIME_TYPES or not path.is_file():
            return AnalysisResult(status="error", message=friendly_error("[INVALID_VIDEO]"))
    except OSError:
        return AnalysisResult(status="error", message=friendly_error("[INVALID_VIDEO]"))

    try:
        from src.pipeline.real_analysis import analyze_video_impl
        if on_diagnostics is None:
            return analyze_video_impl(video_path, temporal_mode=temporal_mode)
        return analyze_video_impl(video_path, temporal_mode=temporal_mode, on_diagnostics=on_diagnostics)
    except ImportError:
        logger.exception("Dependência da análise real indisponível")
        return AnalysisResult(status="error", message=friendly_error("[MODEL_UNAVAILABLE]"))
    except Exception:
        logger.exception("Falha interna na análise de vídeo")
        return AnalysisResult(status="error", message=friendly_error("[INTERNAL_ERROR]"))
