"""Feedback do LLM ("coach") para cada série mantida do treino ao vivo.

Aditivo e experimental. Reaproveita o resumo de ângulos e o cliente do upload (`src/api/llm.py`): o LLM
recebe só estatísticas numéricas da série, exercício e repetições do motor local, nunca quadros. A chamada
roda em um pool próprio (nem o executor da análise nem o loop de eventos), com o timeout do cliente.
Falha vira `status: "error"` com mensagem amigável; nunca há texto de feedback inventado.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor

from src.api.llm import MotionSummary, summarize_motion

logger = logging.getLogger(__name__)

ERROR_MESSAGE = "Não foi possível gerar a avaliação desta série agora."
NO_DATA_MESSAGE = "Não vimos o corpo por tempo suficiente para avaliar esta série."


def feedback_enabled(settings, demo: bool = False, env=None) -> bool:
    """Liga só com o LLM configurado, fora do modo demonstração e sem `LIVE_LLM_FEEDBACK=0`."""
    env = os.environ if env is None else env
    return not demo and not settings.problem and env.get("LIVE_LLM_FEEDBACK", "1") != "0"


class LiveFeedback:
    """Uma instância por sessão. `submit` pode ser chamado de qualquer thread."""

    def __init__(self, settings, client_factory: Callable, send: Callable[[dict], Awaitable[bool]],
                 loop: asyncio.AbstractEventLoop):
        self.settings, self.client_factory, self.send, self.loop = settings, client_factory, send, loop
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="live-llm")
        self._closed = False

    def submit(self, kept: dict, analysis, shape) -> None:
        """Avisa que a série está sendo avaliada e agenda a chamada ao LLM (não bloqueia)."""
        if self._closed or analysis.arrays is None:
            return
        index = kept["index"]
        self._emit({"type": "feedback", "set": index, "status": "pending"})
        self._pool.submit(self._run, index, kept["exercise"], kept["repetitions"], analysis.arrays, shape)

    def close(self) -> None:
        """Fim da sessão: descarta o que estiver pendente, sem enviar nada."""
        self._closed = True
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _emit(self, message: dict) -> None:
        if self._closed:
            return
        try:
            future = asyncio.run_coroutine_threadsafe(self._send_open(message), self.loop)
            future.add_done_callback(lambda f: f.cancelled() or f.exception())  # consome erros
        except RuntimeError:  # loop já fechado
            pass

    async def _send_open(self, message: dict) -> None:
        if not self._closed:
            await self.send(message)

    def _run(self, index: int, exercise, repetitions, arrays, shape) -> None:
        model = self.settings.model
        base = {"type": "feedback", "set": index, "model": model}
        error = {**base, "status": "error", "summary": None, "points": [], "message": ERROR_MESSAGE}
        try:
            measures = summarize_motion(arrays, exercise, shape)
            if not measures:
                result = {**error, "message": NO_DATA_MESSAGE}
            else:
                motion = MotionSummary(exercise, repetitions, measures, [])
                client = self.client_factory(self.settings)
                feedback = client.feedback(motion.exercise, motion.repetitions, motion.measures, motion.notes)
                result = {**base, "status": "success", "summary": feedback.summary,
                          "points": [{"level": p.level, "title": p.title, "detail": p.detail} for p in feedback.points],
                          "message": "Feedback gerado pelo LLM a partir dos ângulos medidos. Experimental."}
        except Exception as exc:
            logger.info("live: feedback do LLM falhou (%s)", type(exc).__name__)
            result = error
        self._emit(result)
