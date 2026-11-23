"""Fachada pública estável para análise local de vídeo."""

from src.pipeline.contract import AnalysisResult, Exercise, Status
from src.pipeline.service import analyze_video

__all__ = ["AnalysisResult", "Exercise", "Status", "analyze_video"]
