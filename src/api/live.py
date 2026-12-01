"""WebSocket `/api/v1/live` (beta), conforme `docs/live_contract_v1.md`.

Rota experimental e aditiva: o contrato REST v1 não muda. Uma sessão por vez; o MediaPipe roda
numa thread dedicada por sessão (fora do loop de eventos) e os quadros em excesso são descartados.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import struct
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, WebSocket
from starlette.websockets import WebSocketDisconnect, WebSocketState

from src.live.session import MAX_MESSAGE_BYTES, PROTOCOL, LiveSession

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_QUEUE = 3
START_TIMEOUT_SECONDS = 15.0
READY = {"type": "ready", "protocol": PROTOCOL, "max_side": 960, "target_fps": 30, "jpeg_quality": 0.6}
FACINGS = {"user", "environment"}
MESSAGES = {
    "BUSY": "Outra pessoa está usando o treino ao vivo agora. Tente em instantes.",
    "BAD_MESSAGE": "Não entendi o pedido do aplicativo. Atualize a página e tente de novo.",
    "ENGINE_UNAVAILABLE": "A análise ao vivo está indisponível agora. Tente novamente em instantes.",
    "INTERNAL": "Algo deu errado na análise ao vivo. Tente começar de novo.",
}
_assets_lock = Lock()
# Limiar de "parado" do ao vivo. O calibrado no MM-Fit (0,018, models/rest_detector_v1.json) fica abaixo
# do ruído da pose com a webcam perto: parado na frente do PC, o movimento medido foi 0,018-0,038
# (teste de 30/11), então a série não fechava. Exercício fica em 0,10-0,50. LIVE_REST_THRESHOLD muda.
LIVE_REST_THRESHOLD = 0.045
# Tempo parado para fechar a série. O calibrado (2,0 s) inclui a janela de 1 s do movimento, então ~1 s
# de pé entre dois agachamentos já fechava a série e a seguinte recomeçava em "Reconhecendo" (teste de
# 30/11). 3,0 s exige ~2 s realmente parado; descanso entre séries passa disso. LIVE_ENTER_REST_SECONDS muda.
LIVE_ENTER_REST_SECONDS = 3.0


def live_rest_config():
    """Configuração de repouso do ao vivo: a calibrada com os ajustes da webcam (limiar e tempo)."""
    from src.live.rest_detector import load_config

    return replace(load_config(),
                   threshold=float(os.environ.get("LIVE_REST_THRESHOLD", LIVE_REST_THRESHOLD)),
                   enter_rest_seconds=float(os.environ.get("LIVE_ENTER_REST_SECONDS", LIVE_ENTER_REST_SECONDS)))


def real_session_factory(app):
    """Cria (sessão, encerrar) com o detector MediaPipe em modo VIDEO; roda na thread dedicada."""
    from src.live.exercise_gate import load_gate, load_segmenter
    from src.models.video_engine import DEFAULT_MODEL, load_assets
    from src.pose.extraction import mediapipe_detector

    with _assets_lock:
        assets = getattr(app.state, "live_assets", None)
        if assets is None:
            predictor, _, model = load_assets(DEFAULT_MODEL)
            # Padrão: regra "parado × se mexendo" (a série começa no início do movimento e conta desde ali).
            # O filtro e o segmentador funcionam no MM-Fit, mas no teste com a câmera do celular não
            # generalizaram (probabilidade oscilando no agachamento, séries reais seriam apagadas):
            # ficam opcionais, com LIVE_GATE=1 e LIVE_SEGMENTER=1 (este exige o filtro).
            # LIVE_GATE_MODEL=caminho/gate_vN.joblib troca o modelo do filtro (ex.: models/exercise_gate_v2/gate_v2.joblib).
            model_path = os.environ.get("LIVE_GATE_MODEL")
            gate = ((load_gate(Path(model_path)) if model_path else load_gate())
                    if os.environ.get("LIVE_GATE", "0") == "1" else None)
            segmenter = load_segmenter() if gate is not None and os.environ.get("LIVE_SEGMENTER", "0") == "1" else None
            assets = app.state.live_assets = (predictor, model, gate, segmenter)
    predictor, model, gate, segmenter = assets
    context = mediapipe_detector(model)
    detect = context.__enter__()
    analysis = ThreadPoolExecutor(max_workers=1, thread_name_prefix="live-analysis")

    def release() -> None:
        analysis.shutdown(wait=False, cancel_futures=True)
        context.__exit__(None, None, None)

    config = live_rest_config()
    require_count = os.environ.get("LIVE_REQUIRE_COUNT", "1") == "1"
    return LiveSession(detect, predictor, config, executor=analysis, gate=gate, segmenter=segmenter,
                       require_count=require_count), release


async def _send(websocket: WebSocket, message: dict) -> bool:
    if websocket.application_state != WebSocketState.CONNECTED:
        return False
    try:
        await websocket.send_json(message)
        return True
    except (WebSocketDisconnect, RuntimeError):
        return False


async def _refuse(websocket: WebSocket, code: str) -> None:
    await _send(websocket, {"type": "error", "code": code, "message": MESSAGES[code]})
    await _close(websocket)


async def _close(websocket: WebSocket) -> None:
    if websocket.application_state == WebSocketState.CONNECTED:
        try:
            await websocket.close()
        except RuntimeError:
            pass


def _valid_start(text: str) -> bool:
    try:
        message = json.loads(text)
    except ValueError:
        return False
    return (isinstance(message, dict) and message.get("type") == "start"
            and message.get("protocol") == PROTOCOL and message.get("facing") in FACINGS)


@router.websocket("/api/v1/live")
async def live(websocket: WebSocket) -> None:
    app = websocket.app
    await websocket.accept()
    slot: Lock | None = getattr(app.state, "live_slot", None)
    if slot is None:  # sem await até aqui: não há corrida entre conexões
        slot = app.state.live_slot = Lock()
    if not slot.acquire(blocking=False):
        await _refuse(websocket, "BUSY")
        return
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="live-pose")
    loop = asyncio.get_running_loop()
    release = None
    try:
        try:
            first = await asyncio.wait_for(websocket.receive(), START_TIMEOUT_SECONDS)
        except (asyncio.TimeoutError, WebSocketDisconnect):
            await _refuse(websocket, "BAD_MESSAGE")
            return
        if first.get("type") == "websocket.disconnect":
            return
        if first.get("text") is None or not _valid_start(first["text"]):
            await _refuse(websocket, "BAD_MESSAGE")
            return
        factory = getattr(app.state, "live_session_factory", None)
        if factory is None and not getattr(app.state, "engine_available", False):
            await _refuse(websocket, "ENGINE_UNAVAILABLE")
            return
        try:
            session, release = await loop.run_in_executor(executor, factory or (lambda: real_session_factory(app)))
        except Exception:
            logger.exception("live: falha ao criar a sessão")
            await _refuse(websocket, "ENGINE_UNAVAILABLE")
            return
        await _send(websocket, READY)
        feedback = _make_feedback(app, websocket, loop)
        if feedback is not None:
            session.on_set_kept = feedback.submit
        try:
            await _serve(websocket, session, executor, loop)
        finally:
            if feedback is not None:
                feedback.close()  # feedback pendente é descartado em silêncio
    finally:
        if release is not None:
            try:
                await loop.run_in_executor(executor, release)
            except Exception:
                logger.exception("live: falha ao encerrar o detector")
        executor.shutdown(wait=False)
        slot.release()
        await _close(websocket)


def _make_feedback(app, websocket: WebSocket, loop):
    """Feedback do LLM por série, ou None (LLM sem configuração, demonstração ou LIVE_LLM_FEEDBACK=0)."""
    from src.api.live_feedback import LiveFeedback, feedback_enabled

    try:
        settings = app.state.llm_settings()
        demo = app.state.analysis_settings.mode == "demo"
        if not feedback_enabled(settings, demo):
            return None
        return LiveFeedback(settings, app.state.llm_client_factory, lambda message: _send(websocket, message), loop)
    except Exception:
        logger.exception("live: feedback do LLM indisponível")
        return None


async def _serve(websocket: WebSocket, session: LiveSession, executor, loop) -> None:
    queue: deque[tuple[float, bytes]] = deque()
    wake = asyncio.Event()
    state = {"stop": False, "gone": False, "dropped": 0, "bad": False}

    async def reader() -> None:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                state["gone"] = True
                break
            data, text = message.get("bytes"), message.get("text")
            if data is not None:
                if len(data) <= 8:
                    state["bad"] = True
                    break
                queue.append((struct.unpack("<d", data[:8])[0], data[8:]))
                while len(queue) > MAX_QUEUE:
                    queue.popleft()  # descarta os mais antigos e conta a perda
                    state["dropped"] += 1
            elif text is not None:
                try:
                    kind = json.loads(text).get("type")
                except (ValueError, AttributeError):
                    kind = None
                if kind != "stop":
                    state["bad"] = True
                    break
                state["stop"] = True
                break
            wake.set()
        wake.set()

    async def worker() -> None:
        while True:
            await wake.wait()
            while queue:
                t_ms, jpeg = queue.popleft()
                try:
                    messages = await loop.run_in_executor(executor, session.on_frame, t_ms, jpeg)
                except Exception:
                    logger.exception("live: falha ao processar quadro")
                    await _refuse(websocket, "INTERNAL")
                    return
                for message in messages:
                    if not await _send(websocket, message):
                        return
                    if message["type"] == "error":
                        await _close(websocket)
                        return
            wake.clear()
            if queue:
                continue
            if state["stop"] or state["gone"] or state["bad"]:
                return

    read, work = asyncio.create_task(reader()), asyncio.create_task(worker())
    try:
        await asyncio.wait({read, work}, return_when=asyncio.FIRST_COMPLETED)
        if work.done() and not read.done():
            read.cancel()
        else:
            await work
    finally:
        for task in (read, work):
            task.cancel()
        await asyncio.gather(read, work, return_exceptions=True)
    if state["bad"]:
        await _refuse(websocket, "BAD_MESSAGE")
    elif state["stop"]:
        closed = await loop.run_in_executor(executor, session.stop)
        await _send(websocket, closed)
        await _close(websocket)
    if state["dropped"]:
        logger.info("live: %d quadros descartados por fila cheia", state["dropped"])
    logger.info("live: sessão encerrada %s", {k: round(v, 3) if isinstance(v, float) else v for k, v in session.stats.items()})
