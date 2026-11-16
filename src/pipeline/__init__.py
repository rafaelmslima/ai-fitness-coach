"""Fachada pública estável; a implementação real será entregue em RA-05."""

from src.pipeline.contract import AnalysisResult, Exercise, Status
from src.pipeline.service import analyze_video

__all__ = ["AnalysisResult", "Exercise", "Status", "analyze_video"]
