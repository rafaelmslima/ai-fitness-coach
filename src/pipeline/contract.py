"""Contrato preliminar v1, independente de bibliotecas de ML e interface."""

from dataclasses import dataclass, field
from math import isfinite
from typing import Literal

Status = Literal["success", "error"]
Exercise = Literal["squats", "bicep_curls", "jumping_jacks"]
VIDEO_MIME_TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime"}


@dataclass(slots=True, kw_only=True)
class AnalysisResult:
    """Saída serializável com dataclasses.asdict; ausências são None, nunca NaN."""

    status: Status
    message: str
    exercise: Exercise | None = None
    repetitions: int | None = None
    confidence: float | None = None
    warnings: list[str] = field(default_factory=list)
    duration_seconds: float | None = None
    processed_frames: int | None = None

    def __post_init__(self) -> None:
        if self.status not in ("success", "error"):
            raise ValueError("status deve ser success ou error")
        if self.exercise is not None and self.exercise not in (
            "squats", "bicep_curls", "jumping_jacks"
        ):
            raise ValueError("exercise desconhecido")
        if not isinstance(self.message, str) or not self.message.strip():
            raise ValueError("message deve ser uma string não vazia")
        if not isinstance(self.warnings, list) or any(
            not isinstance(item, str) or not item.strip() for item in self.warnings
        ):
            raise ValueError("warnings deve ser uma lista de strings não vazias")
        for name in ("repetitions", "processed_frames"):
            value = getattr(self, name)
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError(f"{name} deve ser int não negativo ou None")
        for name in ("confidence", "duration_seconds"):
            value = getattr(self, name)
            if value is not None and (
                type(value) is not float or not isfinite(value) or value < 0
            ):
                raise ValueError(f"{name} deve ser float finito não negativo ou None")
        if self.confidence is not None and self.confidence > 1:
            raise ValueError("confidence deve estar entre 0 e 1")
        if self.status == "error" and any(
            value is not None for value in (self.exercise, self.repetitions, self.confidence)
        ):
            raise ValueError("erro não deve conter previsão ou contagem")
        if self.status == "success" and self.exercise is None:
            raise ValueError("sucesso exige exercise; dados insuficientes devem gerar erro")
