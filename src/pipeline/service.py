"""Ponto de entrada reservado: não lê vídeos, não extrai poses e não prevê."""

from src.pipeline.contract import AnalysisResult


def analyze_video(video_path: str) -> AnalysisResult:
    """Retorna indisponibilidade explícita até RA-05; nunca usa o mock."""
    if not isinstance(video_path, str):
        raise TypeError("video_path deve ser str")
    if not video_path.strip():
        return AnalysisResult(status="error", message="[INVALID_PATH] Informe um caminho local.")
    return AnalysisResult(
        status="error",
        message="[BACKEND_NOT_READY] Pipeline e classificador ainda em desenvolvimento (RA-05).",
    )
