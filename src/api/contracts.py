"""Adaptador REST para AnalysisResult; sem importar processamento científico."""

from dataclasses import asdict
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.pipeline.contract import AnalysisResult, Exercise, Status

AnalysisMode = Literal["real", "demo"]


class AnalysisResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, allow_inf_nan=False,
        json_schema_extra={"allOf": [
            {"if": {"properties": {"status": {"const": "success"}}},
             "then": {"properties": {"exercise": {"type": "string"}}}},
            {"if": {"properties": {"status": {"const": "error"}}},
             "then": {"properties": {
                 key: {"type": "null"} for key in ("exercise", "repetitions", "confidence")
             }}},
        ]},
    )

    status: Status
    exercise: Exercise | None
    repetitions: int | None = Field(ge=0)
    confidence: float | None = Field(ge=0, le=1)
    duration_seconds: float | None = Field(ge=0)
    processed_frames: int | None = Field(ge=0)
    warnings: list[str] = Field(description="Até três dicas em português, com prefixo TIP_ ou INFO_ no modo real.")
    message: str = Field(min_length=1, description="Mensagem em português. Erros preservam o prefixo [CODIGO].")

    @model_validator(mode="after")
    def obey_python_contract(self) -> Self:
        # Uma única fonte para as invariantes de classe/erro e ausência.
        AnalysisResult(**self.model_dump())
        return self

    @classmethod
    def from_result(cls, result: AnalysisResult) -> Self:
        return cls.model_validate(asdict(result))


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Literal["ok"]
    api_version: Literal["v1"]
    analysis_mode: AnalysisMode
    engine_available: bool


class ExerciseItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: Exercise
    name: str = Field(min_length=1)


class ExercisesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    exercises: list[ExerciseItem]


SUPPORTED_EXERCISES = ExercisesResponse(exercises=[
    ExerciseItem(id="squats", name="Agachamento"),
    ExerciseItem(id="bicep_curls", name="Rosca bíceps"),
    ExerciseItem(id="jumping_jacks", name="Polichinelo"),
])
