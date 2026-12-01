"""Rotas experimentais `/api/v1/llm/*`: feedback de execução feito por um LLM ("coach").

Aditivo ao contrato v1: `/analyze` não muda. O vídeo é processado localmente pelo mesmo motor
(MediaPipe, Random Forest e contador). O exercício e as repetições vêm do motor; o LLM recebe só
um resumo numérico dos ângulos e devolve pontos de atenção sobre a execução. O vídeo e os quadros
não saem do servidor. Sem LLM configurado a rota responde 503; nunca há feedback inventado nem
resultado de demonstração.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import logging
import os
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import JSONResponse

from src.api.uploads import UploadError, check_video, temporary_video, uploaded_file
from src.pipeline.contract import Exercise
from src.pipeline.user_messages import friendly_error

logger = logging.getLogger(__name__)
router = APIRouter()

ROOT = Path(__file__).resolve().parents[2]
# Arquivos locais ignorados pelo Git; variáveis do ambiente têm precedência.
ENV_FILES = (ROOT / ".env", ROOT / "src/live_camera_llm/.env")
DEFAULT_OPENAI_MODEL = "gpt-4.1-mini"
MIN_FRAMES = 10
Provider = Literal["openai", "compatible"]
Level = Literal["ok", "attention", "risk"]

# Rótulos enviados ao LLM, na ordem de FEATURE_NAMES (src/features/extraction.py).
MEASURE_LABELS = {
    "left_knee_angle_deg": "joelho esquerdo (graus)", "right_knee_angle_deg": "joelho direito (graus)",
    "left_elbow_angle_deg": "cotovelo esquerdo (graus)", "right_elbow_angle_deg": "cotovelo direito (graus)",
    "left_shoulder_angle_deg": "ombro esquerdo (graus)", "right_shoulder_angle_deg": "ombro direito (graus)",
    "ankle_distance_body": "distância entre tornozelos (comprimentos de tronco)",
    "hip_vertical_velocity_body_per_s": "velocidade vertical do quadril (troncos/s)",
}


@dataclass(frozen=True)
class MotionSummary:
    """O que o motor encontrou no vídeo, já resumido para o LLM."""
    exercise: Exercise
    repetitions: int | None
    measures: dict[str, dict[str, float]]
    notes: list[str]


class LLMStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    available: bool
    provider: Provider | None
    model: str | None
    message: str = Field(min_length=1)


class LLMFeedbackPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    level: Level = Field(description="ok = bom; attention = dá para melhorar; risk = pode sobrecarregar articulações.")
    title: str = Field(min_length=1)
    detail: str = Field(min_length=1)


class LLMFeedbackResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    experimental: Literal[True] = True
    status: Literal["success", "error"]
    exercise: Exercise | None = Field(description="Do motor (Random Forest), não do LLM.")
    repetitions: int | None = Field(ge=0, description="Do contador do motor, não do LLM.")
    summary: str | None
    points: list[LLMFeedbackPoint]
    provider: Provider | None
    model: str | None
    message: str = Field(min_length=1, description="Português. Erros começam com [CODIGO].")


class LLMSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Provider | None
    model: str | None
    base_url: str | None
    api_key: str
    problem: str | None


def read_env_files(paths=ENV_FILES) -> dict[str, str]:
    values: dict[str, str] = {}
    for path in paths:
        if not Path(path).is_file():
            continue
        for raw in Path(path).read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            if name.strip() and name.strip() not in values:
                values[name.strip()] = value.strip().strip('"').strip("'")
    return values


def llm_settings(env: Mapping[str, str] | None = None) -> LLMSettings:
    values = {**read_env_files(), **os.environ} if env is None else dict(env)
    key = values.get("OPENAI_API_KEY") or values.get("LLM_API_KEY") or ""
    provider = values.get("LLM_PROVIDER") or ("openai" if values.get("OPENAI_API_KEY") else "")
    if provider == "openai":
        placeholder = not key or key.startswith("YOUR_") or key.startswith("COLE_")
        problem = "Defina OPENAI_API_KEY no .env do servidor." if placeholder else None
        return LLMSettings(provider="openai", model=values.get("LLM_MODEL") or DEFAULT_OPENAI_MODEL,
                           base_url=None, api_key=key, problem=problem)
    if provider == "compatible":
        return LLMSettings(provider="compatible", model=values.get("LLM_MODEL") or "llama3.2:3b",
                           base_url=values.get("LLM_BASE_URL") or "http://127.0.0.1:11434/v1", api_key=key, problem=None)
    problem = ("Defina LLM_PROVIDER como openai ou compatible." if provider
               else "LLM não configurado: defina LLM_PROVIDER e OPENAI_API_KEY no .env do servidor.")
    return LLMSettings(provider=None, model=None, base_url=None, api_key=key, problem=problem)


def make_client(config: LLMSettings):
    from src.live_camera_llm.llm import OpenAIClient, OpenAICompatibleClient

    if config.provider == "openai":
        return OpenAIClient(api_key=config.api_key, model=config.model)
    return OpenAICompatibleClient(base_url=config.base_url, model=config.model, api_key=config.api_key)


# Ângulo ombro-quadril-joelho: tronco em relação à coxa. Por ser relativo ao próprio corpo, não muda
# quando a câmera treme ou se desloca (a velocidade do quadril, medida na imagem, muda).
TRUNK_THIGH = {"tronco × coxa esquerdo (graus)": (11, 23, 25), "tronco × coxa direito (graus)": (12, 24, 26)}
# Velocidade do quadril só entra no agachamento, onde o quadril realmente sobe e desce.
HIP_VELOCITY_EXERCISES = {"squats"}


def percentiles(series) -> dict[str, float] | None:
    import numpy as np

    series = np.asarray(series, dtype=float)
    series = series[np.isfinite(series)]
    if len(series) < MIN_FRAMES:
        return None
    p5, median, p95 = (float(x) for x in np.percentile(series, [5, 50, 95]))
    return {"p5": p5, "mediana": median, "p95": p95, "amplitude": p95 - p5}


def summarize_motion(arrays: Mapping[str, Any], exercise: str, size: tuple[int, int] | None = None) -> dict[str, dict[str, float]]:
    """Percentis por medida no vídeo inteiro (p5/p95 evitam picos de ruído da pose).

    Só lê os arrays do motor; não altera nada usado pela classificação ou pela contagem.
    """
    from src.features.extraction import FEATURE_NAMES
    from src.features.geometry import angle_degrees, to_pixels

    values, valid = arrays["frame_features"], arrays["frame_features_valid"]
    measures = {}
    for column, name in enumerate(FEATURE_NAMES):
        if name not in MEASURE_LABELS:
            continue
        if name == "hip_vertical_velocity_body_per_s" and exercise not in HIP_VELOCITY_EXERCISES:
            continue
        stats = percentiles(values[valid[:, column], column])
        if stats:
            measures[MEASURE_LABELS[name]] = stats
    if size is not None and "landmarks" in arrays and "mask_valid_landmark" in arrays:
        points = to_pixels(arrays["landmarks"][..., :2], *size)
        visible = arrays["mask_valid_landmark"]
        for label, (shoulder, hip, knee) in TRUNK_THIGH.items():
            angles, ok = angle_degrees(points[:, shoulder], points[:, hip], points[:, knee],
                                       visible[:, [shoulder, hip, knee]].all(axis=1))
            stats = percentiles(angles[ok])
            if stats:
                measures[label] = stats
    return measures


def real_motion_summary(path: str, temporal_mode: str) -> MotionSummary | str:
    """Vídeo -> exercício, repetições e resumo dos ângulos pelo motor, ou a mensagem de erro dele."""
    from src.pipeline.real_analysis import analyze_video_detailed

    details = analyze_video_detailed(path, temporal_mode=temporal_mode)
    if details.result.status != "success":
        return details.result.message
    notes = [w.split("] ", 1)[-1] for w in details.technical_warnings if w.startswith("[CURL_MODE]")]
    video = details.classification.metadata.get("video", {})
    size = (video["pose_input_width"], video["pose_input_height"]) if "pose_input_width" in video else None
    return MotionSummary(details.result.exercise, details.result.repetitions,
                         summarize_motion(details.classification.arrays, details.result.exercise, size), notes)


def failure(status: int, message: str, config: LLMSettings | None = None,
            motion: MotionSummary | None = None) -> JSONResponse:
    body = LLMFeedbackResponse(
        status="error", exercise=motion.exercise if motion else None,
        repetitions=motion.repetitions if motion else None, summary=None, points=[],
        provider=config.provider if config else None, model=config.model if config else None, message=message,
    )
    return JSONResponse(body.model_dump(mode="json"), status_code=status)


LLM_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"description": description, "model": LLMFeedbackResponse}
    for code, description in {
        400: "EMPTY_UPLOAD", 413: "FILE_TOO_LARGE", 415: "UNSUPPORTED_FORMAT",
        422: "INVALID_REQUEST / INVALID_VIDEO / VIDEO_TOO_LONG / INSUFFICIENT_POSE / NO_ELIGIBLE_WINDOWS / TIED_VOTES / NOT_ENOUGH_MOTION",
        500: "INTERNAL_ERROR", 502: "LLM_FAILED", 503: "LLM_UNAVAILABLE / MODEL_UNAVAILABLE / SERVICE_BUSY",
    }.items()
}


@router.get("/api/v1/llm/status", operation_id="getLlmStatus", tags=["llm (experimental)"],
            response_model=LLMStatusResponse)
async def llm_status(request: Request) -> LLMStatusResponse:
    """Indica se o servidor tem um LLM configurado. Não chama o LLM nem expõe a chave."""
    app = request.app
    config = app.state.llm_settings()
    if app.state.analysis_settings.mode == "demo":
        return LLMStatusResponse(available=False, provider=config.provider, model=config.model,
                                 message="Indisponível no modo demonstração.")
    if config.problem:
        return LLMStatusResponse(available=False, provider=config.provider, model=config.model, message=config.problem)
    return LLMStatusResponse(available=True, provider=config.provider, model=config.model,
                             message="LLM configurado. Feedback experimental, não é orientação profissional.")


@router.post("/api/v1/llm/feedback", operation_id="getLlmFeedback", tags=["llm (experimental)"],
             response_model=LLMFeedbackResponse, responses=LLM_RESPONSES,
             openapi_extra={"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
                 "type": "object", "required": ["file"], "additionalProperties": False,
                 "properties": {"file": {"type": "string", "format": "binary"}}}}}}})
async def llm_feedback(request: Request) -> JSONResponse:
    """Mesmo upload de `/analyze`. O motor identifica exercício e repetições; o LLM avalia a execução."""
    app = request.app
    settings = app.state.analysis_settings
    config: LLMSettings = app.state.llm_settings()
    if settings.mode == "demo":
        return failure(503, "[LLM_UNAVAILABLE] O feedback do LLM não existe no modo demonstração.", config)
    if config.problem:
        return failure(503, f"[LLM_UNAVAILABLE] {config.problem}", config)
    summarize: Callable[[str, str], MotionSummary | str] | None = getattr(app.state, "llm_motion_summary", None)
    if summarize is None and not app.state.engine_available:
        return failure(503, friendly_error("[MODEL_UNAVAILABLE] O motor científico local está indisponível."), config)
    slot = app.state.analysis_slot
    if not slot.acquire(blocking=False):
        return failure(503, friendly_error("[SERVICE_BUSY] Já existe uma análise em andamento."), config)

    def process(upload: UploadFile) -> JSONResponse:
        with temporary_video(upload, settings.max_upload_bytes) as path:
            check_video(path, settings.max_video_seconds, measured=settings.temporal_mode == "grid30")
            motion = (summarize or real_motion_summary)(str(path), settings.temporal_mode)
        if isinstance(motion, str):
            return failure(422, motion if motion.startswith("[") and "] " in motion else friendly_error(motion), config)
        if not motion.measures:
            return failure(422, "[NOT_ENOUGH_MOTION] Não vimos o corpo por tempo suficiente para avaliar a execução.",
                           config, motion)
        client = app.state.llm_client_factory(config)
        try:
            feedback = client.feedback(motion.exercise, motion.repetitions, motion.measures, motion.notes)
        except (RuntimeError, ValueError) as exc:
            logger.info("llm: feedback inválido (%s)", type(exc).__name__)
            return failure(502, "[LLM_FAILED] O LLM não respondeu de forma válida. Tente novamente.", config, motion)
        body = LLMFeedbackResponse(
            status="success", exercise=motion.exercise, repetitions=motion.repetitions,
            summary=feedback.summary,
            points=[LLMFeedbackPoint(level=p.level, title=p.title, detail=p.detail) for p in feedback.points],
            provider=config.provider, model=config.model,
            message="Feedback gerado pelo LLM a partir dos ângulos medidos. Experimental.",
        )
        return JSONResponse(body.model_dump(mode="json"))

    try:
        async with uploaded_file(request, settings.max_upload_bytes) as upload:
            return await run_in_threadpool(process, upload)
    except UploadError as exc:
        return failure(exc.http_status, friendly_error(str(exc)), config)
    except Exception as exc:
        logger.error("llm: falha interna (%s)", type(exc).__name__)
        return failure(500, "[INTERNAL_ERROR] Não foi possível concluir o feedback com o LLM.", config)
    finally:
        slot.release()
