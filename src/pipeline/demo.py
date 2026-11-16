"""DEMONSTRAÇÃO: cenários fixos para desenvolver a UI; nenhum vídeo é analisado."""

from typing import Literal

from src.pipeline.contract import AnalysisResult

Scenario = Literal["success", "error", "low_quality"]
DEMO_WARNING = "DEMONSTRAÇÃO: dados sintéticos fixos; o vídeo não foi analisado."


def analyze_video_demo(video_path: str, *, scenario: Scenario = "success") -> AnalysisResult:
    """Usa a assinatura de caminho da fachada, sem acessar o arquivo ou o modelo."""
    if not isinstance(video_path, str):
        raise TypeError("video_path deve ser str")
    if scenario == "success":
        return AnalysisResult(
            status="success", exercise="squats", repetitions=5,
            message="DEMONSTRAÇÃO: exemplo de resultado de sucesso.",
            warnings=[DEMO_WARNING],
        )
    if scenario == "error":
        return AnalysisResult(
            status="error", message="[INVALID_VIDEO] DEMONSTRAÇÃO: exemplo de vídeo inválido.",
            warnings=[DEMO_WARNING],
        )
    if scenario == "low_quality":
        return AnalysisResult(
            status="success", exercise="jumping_jacks", repetitions=None,
            message="DEMONSTRAÇÃO: exemplo com contagem indisponível por baixa qualidade.",
            warnings=[DEMO_WARNING, "Enquadramento insuficiente no cenário sintético; contagem indisponível."],
        )
    raise ValueError(f"Cenário de demonstração desconhecido: {scenario}")
