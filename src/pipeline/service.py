"""Fachada estável: valida caminho e carrega a análise real apenas sob demanda."""

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from src.pipeline.contract import AnalysisResult, VIDEO_MIME_TYPES

if TYPE_CHECKING:
    from src.models.temporal_grid import TemporalMode

logger = logging.getLogger(__name__)


def analyze_video(video_path: str, *, temporal_mode: "TemporalMode" = "grid30") -> AnalysisResult:
    """Executa classificação e contador v2 locais; nunca usa demonstração implícita."""
    if not isinstance(video_path, str):
        raise TypeError("video_path deve ser str")
    if temporal_mode not in {"grid30", "strict"}:
        raise ValueError("temporal_mode deve ser grid30 ou strict.")
    if not video_path.strip():
        return AnalysisResult(status="error", message="[INVALID_PATH] Informe um caminho local.")
    if "://" in video_path:
        return AnalysisResult(status="error", message="[INVALID_PATH] Informe um arquivo local, não uma URL.")
    try:
        path = Path(video_path)
        if path.suffix.lower() not in VIDEO_MIME_TYPES or not path.is_file():
            return AnalysisResult(status="error", message="[INVALID_VIDEO] Informe um vídeo MP4 ou MOV local e legível.")
    except OSError:
        return AnalysisResult(status="error", message="[INVALID_VIDEO] Não foi possível acessar o MP4 local.")

    try:
        from src.pipeline.real_analysis import analyze_video_impl
        return analyze_video_impl(video_path, temporal_mode=temporal_mode)
    except ImportError:
        logger.exception("Dependência da análise real indisponível")
        return AnalysisResult(status="error", message="[MODEL_UNAVAILABLE] Dependências da análise real indisponíveis.")
    except Exception:
        logger.exception("Falha interna na análise de vídeo")
        return AnalysisResult(status="error", message="[INTERNAL_ERROR] Não foi possível concluir a análise do vídeo.")
