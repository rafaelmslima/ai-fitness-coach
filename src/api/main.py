"""API REST v1. O modo real usa a fachada científica da RA-05."""

import asyncio
from collections.abc import Callable
from contextlib import asynccontextmanager
from functools import partial
import logging
from pathlib import Path
from threading import BoundedSemaphore
from time import perf_counter

from anyio import CancelScope
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders, UploadFile
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.api.analysis_logging import record_analysis
from src.api.contracts import (
    SUPPORTED_EXERCISES,
    AnalysisMode,
    AnalysisResponse,
    ExercisesResponse,
    HealthResponse,
)
from src.api.settings import Settings
from src.api.live import router as live_router
from src.api.llm import llm_settings, make_client, router as llm_router
from src.api.real_engine import check_real_engine
from src.api.uploads import UploadError, check_video, temporary_video, uploaded_file
from src.pipeline import analyze_video
from src.pipeline.contract import AnalysisResult, VIDEO_MIME_TYPES
from src.pipeline.user_messages import friendly_error

Engine = Callable[[str], AnalysisResult]
logger = logging.getLogger(__name__)
MODE_HEADER = "X-Analysis-Mode"
MODE_HEADERS = {
    MODE_HEADER: {
        "description": "Modo do servidor. O valor demo exige exibição de DEMONSTRAÇÃO.",
        "schema": {"type": "string", "enum": ["real", "demo"]},
    }
}
ANALYSIS_ERRORS = {
    400: "EMPTY_UPLOAD",
    413: "FILE_TOO_LARGE",
    415: "UNSUPPORTED_FORMAT",
    422: "INVALID_REQUEST / INVALID_VIDEO / VIDEO_TOO_LONG / UNSUPPORTED_FPS / UNSUPPORTED_TIMING / UNRELIABLE_TIMESTAMPS / análise inconclusiva",
    500: "INTERNAL_ERROR",
    503: "BACKEND_NOT_READY / MODEL_UNAVAILABLE / SERVICE_BUSY",
}
UPLOAD_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "additionalProperties": False,
                    "properties": {"file": {"type": "string", "format": "binary"}},
                },
                "encoding": {"file": {"contentType": ", ".join((*VIDEO_MIME_TYPES.values(), "application/octet-stream"))}},
            }
        },
    }
}


class AnalysisModeHeader:
    def __init__(self, app: ASGIApp, mode: AnalysisMode):
        self.app = app
        self.mode = mode

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_with_mode(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[MODE_HEADER] = self.mode
            await send(message)

        await self.app(scope, receive, send_with_mode)


def error_response(status: int, message: str, *, headers: dict[str, str] | None = None) -> JSONResponse:
    result = AnalysisResult(status="error", message=friendly_error(message))
    body = AnalysisResponse.from_result(result).model_dump(mode="json")
    return JSONResponse(body, status_code=status, headers=headers)


def analysis_http_status(result: AnalysisResponse) -> int:
    if result.status == "success":
        return 200
    code = result.message.split("]", maxsplit=1)[0]
    if code in {"[BACKEND_NOT_READY", "[MODEL_UNAVAILABLE", "[SERVICE_BUSY"}:
        return 503
    if code in {"[INTERNAL_ERROR", "[POSE_FAILURE"}:
        return 500
    return 422


async def process_in_worker(process: Callable[[UploadFile], AnalysisResponse], upload: UploadFile) -> AnalysisResponse:
    """Mantenha o arquivo e o slot com o worker mesmo se a espera for cancelada."""
    worker = asyncio.create_task(run_in_threadpool(process, upload))
    try:
        return await asyncio.shield(worker)
    except asyncio.CancelledError:
        with CancelScope(shield=True):
            while not worker.done():
                try:
                    await asyncio.shield(worker)
                except asyncio.CancelledError:
                    continue
                except Exception:
                    break
        if not worker.cancelled():
            worker.exception()  # Consome erro do worker sem substituir o cancelamento original.
        raise


def build_api(settings: Settings, *, ready_engine: Engine | None = None) -> FastAPI:
    """Use a fachada real por padrão e permita injeção explícita nos testes HTTP."""
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.mode == "real" and ready_engine is None:
            app.state.engine_available = await run_in_threadpool(check_real_engine)
        yield

    api = FastAPI(
        title="AI Fitness Coach API",
        version="1.0.0",
        description="Contrato REST v1. A análise real usa o pipeline científico local.",
        servers=[{"url": "http://127.0.0.1:8000"}],
        lifespan=lifespan,
    )
    # Um slot cobre upload e processamento para limitar uso simultâneo de disco e CPU.
    slot = BoundedSemaphore()
    # Compartilhados com a rota experimental /api/v1/llm (mesmo slot: um vídeo por vez).
    api.state.analysis_slot = slot
    api.state.analysis_settings = settings
    api.state.llm_settings = llm_settings
    api.state.llm_client_factory = make_client
    api.state.engine_available = settings.mode == "real" and ready_engine is not None
    engine = partial(
        analyze_video, temporal_mode=settings.temporal_mode,
        on_diagnostics=partial(record_analysis, logger=logger),
    ) if ready_engine is None else ready_engine
    if settings.mode == "demo":
        from src.pipeline.demo import analyze_video_demo

        engine = analyze_video_demo

    @api.exception_handler(UploadError)
    async def upload_error(_request: Request, exc: UploadError) -> JSONResponse:
        return error_response(exc.http_status, str(exc))

    @api.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return error_response(422, "[INVALID_REQUEST] A requisição não segue o contrato da API.")

    @api.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        return error_response(
            exc.status_code,
            "[INVALID_REQUEST] Método, rota ou dados da requisição inválidos.",
            headers=exc.headers,
        )

    @api.get(
        "/api/v1/health", operation_id="getHealth", tags=["system"],
        response_model=HealthResponse, responses={200: {"headers": MODE_HEADERS}},
    )
    async def health() -> HealthResponse:
        return HealthResponse(
            status="ok", api_version="v1", analysis_mode=settings.mode,
            engine_available=api.state.engine_available,
        )

    @api.get(
        "/api/v1/exercises", operation_id="listExercises", tags=["analysis"],
        response_model=ExercisesResponse, responses={200: {"headers": MODE_HEADERS}},
    )
    async def exercises() -> ExercisesResponse:
        return SUPPORTED_EXERCISES

    def process(upload: UploadFile) -> AnalysisResponse:
        with temporary_video(upload, settings.max_upload_bytes) as path:
            check_video(path, settings.max_video_seconds, measured=settings.mode == "real" and settings.temporal_mode == "grid30")
            if settings.mode == "real" and not api.state.engine_available:
                raise UploadError(503, "MODEL_UNAVAILABLE", "O motor científico local está indisponível.")
            started = perf_counter()
            result = engine(str(path))
            if settings.mode == "real":
                elapsed_ms = (perf_counter() - started) * 1000
                logger.info("pipeline_real_ms=%.2f status=%s", elapsed_ms, result.status)
                if result.status == "error" and result.message.startswith("[MODEL_UNAVAILABLE]"):
                    api.state.engine_available = False
            return AnalysisResponse.from_result(result)

    @api.post(
        "/api/v1/analyze", operation_id="analyzeVideo", tags=["analysis"],
        response_model=AnalysisResponse,
        responses={
            200: {"headers": MODE_HEADERS},
            **{code: {"description": description, "model": AnalysisResponse, "headers": MODE_HEADERS}
               for code, description in ANALYSIS_ERRORS.items()},
        },
        openapi_extra=UPLOAD_BODY,
    )
    async def analyze(request: Request) -> JSONResponse:
        """Valida um vídeo MP4 ou MOV de até 100 MiB e 30 s em uma solicitação síncrona."""
        if not slot.acquire(blocking=False):
            raise UploadError(503, "SERVICE_BUSY", "Já existe uma análise em andamento. Tente novamente.")
        try:
            async with uploaded_file(request, settings.max_upload_bytes) as upload:
                result = await process_in_worker(process, upload)
            return JSONResponse(result.model_dump(mode="json"), status_code=analysis_http_status(result))
        except (UploadError, HTTPException, RequestValidationError):
            raise
        except Exception as exc:
            logger.error("Falha interna na análise HTTP (%s)", type(exc).__name__)
            return error_response(500, "[INTERNAL_ERROR] Não foi possível concluir a análise.")
        finally:
            slot.release()

    api.include_router(live_router)  # WebSocket beta /api/v1/live; antes dos arquivos estáticos
    api.include_router(llm_router)  # REST experimental /api/v1/llm; antes dos arquivos estáticos

    if settings.static_dir and (Path(settings.static_dir) / "index.html").is_file():
        # Registrado por último: as rotas /api/v1 têm prioridade sobre os arquivos estáticos.
        api.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="frontend")

    return api


def create_app(settings: Settings | None = None, *, ready_engine: Engine | None = None) -> ASGIApp:
    settings = Settings.from_env() if settings is None else settings
    api = build_api(settings, ready_engine=ready_engine)
    # CORS externo aplica cabeçalhos também às respostas de erro da aplicação.
    cors = CORSMiddleware(
        api, allow_origins=settings.cors_origins, allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"], expose_headers=[MODE_HEADER], allow_credentials=False,
    )
    return AnalysisModeHeader(cors, settings.mode)


app = create_app()


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    settings = Settings.from_env()
    uvicorn.run(app, host=settings.host, port=settings.port, access_log=False)
