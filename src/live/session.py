"""Sessão ao vivo: um fluxo de quadros JPEG -> poses -> estados, séries e contagem.

Uma sessão por conexão. A pose de cada quadro é calculada uma única vez; a série em andamento é
reanalisada a cada ~1 s com `analyze_pose_sequence` (mesmo pós-pose do upload). O repouso vem do
`motion_score` (regra calibrável, fora do Random Forest). Não é thread-safe: o chamador serializa.
"""

from __future__ import annotations

import logging
import math
import os
import time
from collections import deque
from collections.abc import Callable
from time import perf_counter

import cv2
import numpy as np

from src.live.engine import LiveAnalysis, analyze_pose_sequence, window_features
from src.live.rest_detector import RestConfig, motion_score
from src.pose.extraction import result_arrays, to_rgb

logger = logging.getLogger(__name__)

PROTOCOL = "live/1"
MAX_MESSAGE_BYTES = 1 << 20  # 1 MiB por mensagem binária (8 bytes de cabeçalho + JPEG)
MAX_SESSION_MS = 15 * 60 * 1000
MAX_SET_MS = 120 * 1000
MIN_SET_SECONDS = 2.0
NO_PERSON_MS = 1000.0
NO_OBSERVATION_MS = 3000.0  # pose sem articulações suficientes por 3 s: fecha a série (como sem pessoa)
PRE_ROLL_MS = 4000.0  # quadros mantidos fora de série para começar a série um pouco antes do movimento
REANALYSIS_SECONDS = 1.0
STATE_INTERVAL_SECONDS = 1.0
MAX_POSE_SIDE = 960
FPS_WINDOW_MS = 3000.0
TIP_STEP_BACK = "TIP_STEP_BACK"
WINDOW_MARGIN_MS = 100.0  # quadros extras antes da janela de 1 s do segmentador (usa as 30 últimas posições)
DEBUG_SEGMENTER = os.environ.get("LIVE_DEBUG") == "1"  # diagnóstico: uma linha por passo do segmentador

EMPTY_LANDMARKS = np.full((33, 5), np.nan)


def _error(code: str, message: str) -> dict:
    return {"type": "error", "code": code, "message": message}


class LiveSession:
    def __init__(self, detector: Callable, predictor, config: RestConfig, clock: Callable[[], float] = time.monotonic,
                 analyze: Callable = analyze_pose_sequence, executor=None, gate=None, segmenter=None,
                 require_count: bool = False):
        """`executor` (um worker) roda a reanálise de 1 s fora da thread da pose, para os quadros não
        enfileirarem durante a análise; sem ele a reanálise é síncrona (testes, replay em processo).
        `gate` (ExerciseGate) descarta, ao fechar, séries que não foram um dos 3 exercícios (andar,
        pegar peso); sem ele, nenhuma série é filtrada. `segmenter` (SegmenterParams, exige `gate`)
        troca a regra "parado × se mexendo" pelo segmentador exercício × repouso: a cada 0,5 s o filtro
        avalia a última janela de 1 s e a série é o trecho contínuo em exercício (andar e pegar peso
        viram repouso). Sem ele, vale a regra de movimento."""
        self.detector, self.predictor, self.config, self.clock, self.analyze = detector, predictor, config, clock, analyze
        self.executor = executor
        self.gate = gate
        # Chamado (thread de análise) com (série mantida, LiveAnalysis final, (largura, altura)) logo após
        # a série entrar em `sets`; usado pelo feedback do LLM. Nunca pode bloquear nem derrubar a sessão.
        self.on_set_kept: Callable | None = None
        self.require_count = require_count  # descarta séries sem repetição contada (padrão no ao vivo real)
        self.segmenter = segmenter if gate is not None else None
        self._ema, self._pending_steps, self._boundary, self._next_sample = 0.0, 0, None, None
        self._pending = None  # (futuro, geração da série)
        self._generation = 0
        self.finished = False
        self.stats = {"frames": 0, "analyses": 0, "analysis_seconds": 0.0, "analysis_max_seconds": 0.0,
                      "frame_seconds": 0.0, "frame_max_seconds": 0.0, "gate_rejected": 0}
        self._frames: deque = deque()  # (t_ms, pose); só quadros do tamanho atual
        self._shape: tuple[int, int] | None = None  # (largura, altura)
        self._first_t = self._last_t = self._last_pose_t = None
        self._detector_ts = -1
        self._state = "waiting"
        self._low_since = self._high_since = None
        self._rest_start = None
        self._set_start = self._moving_since = None
        self._analysis: LiveAnalysis | None = None
        self._next_analysis = 0.0
        self._sets: list[dict] = []
        self._unobserved_since = None
        self._emitted = None  # (relógio, estado, nº de séries)
        self._recent: deque = deque()  # instantes de captura processados, para o FPS medido

    # ---- entrada -----------------------------------------------------------------------------
    def on_frame(self, t_ms: float, jpeg: bytes) -> list[dict]:
        """Processa um quadro e devolve as mensagens `pose`/`state` (ou `error`) do contrato."""
        if self.finished:
            return []
        if len(jpeg) + 8 > MAX_MESSAGE_BYTES:
            return self._fail(_error("FRAME_TOO_LARGE", "O quadro da câmera ficou grande demais. Tente de novo."))
        if not math.isfinite(t_ms) or (self._last_t is not None and t_ms <= self._last_t):
            return []  # fora de ordem ou repetido
        if self._first_t is not None and t_ms - self._first_t > MAX_SESSION_MS:
            return self._fail(_error("SESSION_TOO_LONG", "O treino ao vivo chegou ao limite de 15 minutos. Inicie outro."))
        bgr = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        if bgr is None:
            logger.warning("live: JPEG inválido descartado (%d bytes)", len(jpeg))
            return []
        started = perf_counter()
        height, width = bgr.shape[:2]
        if max(height, width) > MAX_POSE_SIDE * 4 // 3:
            scale = MAX_POSE_SIDE / max(height, width)
            bgr = cv2.resize(bgr, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
            height, width = bgr.shape[:2]
        if self._first_t is None:
            self._first_t = t_ms
        if self._shape is not None and self._shape != (width, height):
            self._change_geometry(t_ms)
        self._shape = (width, height)
        self._detector_ts = max(self._detector_ts + 1, int(round(t_ms - self._first_t)))
        detected, landmarks, world = result_arrays(self.detector(to_rgb(bgr), self._detector_ts))
        self._last_t = t_ms
        self._record_rate(t_ms)
        self.stats["frames"] += 1
        out = [{"type": "pose", "t": t_ms, "landmarks": self._pose_message(detected, landmarks)}]
        self._frames.append((t_ms, (detected, landmarks, world)))
        if detected:
            self._last_pose_t = t_ms
        self._advance(t_ms)
        state = self._maybe_state(t_ms)
        if state is not None:
            out.append(state)
        elapsed = perf_counter() - started
        self.stats["frame_seconds"] += elapsed
        self.stats["frame_max_seconds"] = max(self.stats["frame_max_seconds"], elapsed)
        return out

    def stop(self) -> dict:
        """Fecha a série atual e devolve a mensagem `closed` (a série fechada aqui não pede feedback)."""
        self.on_set_kept = None
        if not self.finished and self._state == "active" and self._last_t is not None:
            self._close_set(self._last_t)
        self.finished = True
        return {"type": "closed", "sets": list(self._sets)}

    # ---- máquina de estados ------------------------------------------------------------------
    def _advance(self, t: float) -> None:
        self._collect_analysis()
        window_ms = self.config.window_seconds * 1000
        reference = self._last_pose_t if self._last_pose_t is not None else self._first_t
        if t - reference >= NO_PERSON_MS:
            if self._state != "no_person":
                if self._state == "active":
                    self._close_set(reference)
                self._state, self._rest_start = "no_person", None
                self._low_since = self._high_since = None
            self._trim(t)
            return
        if self._state == "no_person":  # pessoa voltou: decidir de novo, sem herdar contadores
            self._state = "waiting"
            self._low_since = self._high_since = None
            self._reset_segmenter()
        if self.segmenter is not None:
            if self._next_sample is None or t >= self._next_sample:
                self._next_sample = t + self.segmenter.step_ms
                self._sample(t)
            self._tick(t)
            return
        score = self._score(t)
        if score is None and self._frames[0][0] <= t - window_ms:
            if self._unobserved_since is None:
                self._unobserved_since = t
            if t - self._unobserved_since >= NO_OBSERVATION_MS:
                # pose existe, mas sem articulações suficientes para medir movimento (corpo saiu do
                # quadro, foi até o PC): não fica preso no último estado
                if self._state == "active":
                    self._close_set(self._unobserved_since)
                if self._state != "no_person":
                    self._state, self._rest_start = "no_person", None
                    self._low_since = self._high_since = None
                self._trim(t)
                return
        else:
            self._unobserved_since = None
        if DEBUG_SEGMENTER and t - getattr(self, "_debug_t", -1e9) >= 500:
            self._debug_t = t
            logger.info("live-mov: t=%.1f movimento=%s limiar=%.3f estado=%s", t / 1000,
                        None if score is None else round(score, 3), self.config.threshold, self._state)
        if score is None:
            self._low_since = self._high_since = None
        elif score < self.config.threshold:
            self._high_since = None
            if self._low_since is None:
                self._low_since = t
        else:
            self._low_since = None
            if self._high_since is None:
                self._high_since = t
        enter_ms, exit_ms = self.config.enter_rest_seconds * 1000, self.config.exit_rest_seconds * 1000
        if self._state != "active" and self._high_since is not None and t - self._high_since >= exit_ms:
            self._state, self._rest_start = "active", None
            self._set_start = max(self._high_since - window_ms, self._frames[0][0])
            # o primeiro score alto cai em algum ponto da janela: o início do movimento fica no meio dela
            self._moving_since = self._high_since - window_ms / 2
            self._generation += 1
            self._analysis, self._next_analysis = None, 0.0
        elif (self._state != "rest" and self._low_since is not None
              and t - self._low_since + window_ms >= enter_ms):
            # a janela do primeiro score baixo já está toda parada: o repouso começou uma janela antes
            self._rest_start = self._low_since - window_ms
            if self._state == "active":
                self._close_set(self._rest_start)
            self._state = "rest"
        self._tick(t)

    def _tick(self, t: float) -> None:
        """Série ativa: corte em 120 s, memória limitada e reanálise de ~1 s; fora dela, só apara."""
        if self._state == "active":
            if t - self._set_start >= MAX_SET_MS:
                self._close_set(t)
                self._set_start = self._moving_since = t
                self._generation += 1
                self._analysis, self._next_analysis = None, 0.0
            else:
                while len(self._frames) > 1 and self._frames[0][0] < self._set_start - PRE_ROLL_MS:
                    self._frames.popleft()  # memória limitada: no máximo uma série e o pré-roll
                if self.clock() >= self._next_analysis:
                    self._reanalyze(t)
        else:
            self._trim(t)

    # ---- segmentador exercício × repouso (S) -------------------------------------------------
    def _reset_segmenter(self) -> None:
        self._ema, self._pending_steps, self._boundary, self._next_sample = 0.0, 0, None, None

    def _sample(self, t: float) -> None:
        """Um passo de 0,5 s do segmentador, idêntico ao medido offline (relatório exercise_segmenter_v1)."""
        params = self.segmenter
        window = params.window_ms
        if self._frames[0][0] > t - window:
            return  # ainda sem 1 s de quadros
        center = t - window / 2
        score = self._score(t)
        if score is not None and score < self.config.threshold:  # parado: repouso na hora
            if DEBUG_SEGMENTER:
                logger.info("live-seg: t=%.1f parado (movimento=%.3f)", t / 1000, score)
            if self._state == "active":
                self._close_set(center)
            self._to_rest(center)
            self._ema, self._pending_steps = 0.0, 0
            return
        # margem: com FPS irregular, o 1º quadro de "1 s" cai depois do início e a grade teria 29 posições
        times, poses = self._frames_between(t - window - WINDOW_MARGIN_MS, t)
        row = window_features(times, poses, *self._shape, self.predictor)
        probability = self.gate.probability(row)
        alpha = 2 / (params.smooth + 1)
        if row is not None:
            self._ema = alpha * probability + (1 - alpha) * self._ema
        if DEBUG_SEGMENTER:
            logger.info("live-seg: t=%.1f quadros=%d movimento=%s janela_valida=%s p=%.2f media=%.2f estado=%s",
                        t / 1000, len(times), None if score is None else round(score, 3), row is not None,
                        probability, self._ema, self._state)
        if row is None:
            # Janela inválida (articulação não vista ou buraco de quadros, comuns no celular) é "sem
            # informação": a média e a contagem de passos ficam paradas, em vez de tratar como "não é
            # exercício". Antes, isso atrasava o início e fechava séries no meio por um engasgo de rede.
            return
        active = self._state == "active"
        if not (self._ema < params.off if active else self._ema >= params.on):
            self._pending_steps = 0
            if not active:
                self._to_rest(center)
            return
        if not self._pending_steps:
            self._boundary = center
        self._pending_steps += 1
        if active and self._pending_steps >= params.off_steps:
            self._pending_steps = 0
            self._close_set(self._boundary)
            self._to_rest(self._boundary)
        elif not active and self._pending_steps >= params.on_steps:
            self._pending_steps = 0
            self._state, self._rest_start = "active", None
            self._set_start = max(self._boundary, self._frames[0][0])
            self._moving_since = self._boundary
            self._generation += 1
            self._analysis, self._next_analysis = None, 0.0
        elif not active:
            self._to_rest(center)

    def _to_rest(self, at: float) -> None:
        """Fora de exercício vira `rest` (parado ou em movimento); antes da primeira série fica `waiting`."""
        if self._state == "rest" or (self._state == "waiting" and self._generation == 0):
            return
        self._state, self._rest_start = "rest", at

    def _score(self, t: float) -> float | None:
        """motion_score da última janela; None até haver quadros suficientes cobrindo a janela."""
        window_ms = self.config.window_seconds * 1000
        if self._frames[0][0] > t - window_ms:
            return None
        recent = [pose for ft, pose in self._frames if ft > t - window_ms]
        if len(recent) < 2:
            return None
        landmarks = np.stack([pose[1] if pose[0] else EMPTY_LANDMARKS for pose in recent])
        return motion_score(landmarks, *self._shape, self.config)

    def _frames_between(self, start: float, end: float) -> tuple[np.ndarray, list]:
        chosen = [(ft, pose) for ft, pose in self._frames if start <= ft <= end]
        return np.asarray([ft for ft, _ in chosen], dtype=np.float64), [pose for _, pose in chosen]

    def _reanalyze(self, t: float) -> None:
        if self._pending is not None:
            return  # a anterior ainda está rodando; tenta no próximo quadro
        times, poses = self._frames_between(self._set_start, t)
        shape = self._shape
        if self.executor is None:
            self._apply_analysis(*self._timed_analysis(times, poses, shape))
        else:
            self._pending = (self.executor.submit(self._timed_analysis, times, poses, shape), self._generation)

    def _timed_analysis(self, times, poses, shape):
        started = perf_counter()
        analysis = self._run_analysis(times, poses, shape)
        return analysis, perf_counter() - started

    def _apply_analysis(self, analysis: LiveAnalysis, cost: float) -> None:
        self._analysis = analysis
        self.stats["analyses"] += 1
        self.stats["analysis_seconds"] += cost
        self.stats["analysis_max_seconds"] = max(self.stats["analysis_max_seconds"], cost)
        # Quando a reanálise fica cara (séries longas), espaça mais para não atrasar os quadros.
        self._next_analysis = self.clock() + max(REANALYSIS_SECONDS, 2.0 * cost)

    def _collect_analysis(self) -> None:
        """Recolhe a reanálise assíncrona pronta; descarta a de uma série que já terminou."""
        if self._pending is None or not self._pending[0].done():
            return
        future, generation = self._pending
        self._pending = None
        try:
            analysis, cost = future.result()
        except Exception:
            logger.exception("live: falha na reanálise da série")
            self._next_analysis = self.clock() + REANALYSIS_SECONDS
            return
        if generation == self._generation and self._state == "active":
            self._apply_analysis(analysis, cost)

    def _run_analysis(self, times: np.ndarray, poses: list, shape=None) -> LiveAnalysis:
        if len(times) < 2:
            return LiveAnalysis(None, None, 0, None)
        return self.analyze(times, poses, *(shape or self._shape), self.predictor)

    def _close_set(self, end_t: float) -> None:
        """Análise final da série; descarta séries curtas, sem exercício reconhecido ou recusadas pelo filtro."""
        start, moving = self._set_start, self._moving_since
        self._set_start = self._moving_since = None
        self._analysis = None
        if start is None:
            return
        duration = max(0.0, (end_t - moving) / 1000)
        if duration < MIN_SET_SECONDS:
            return
        times, poses = self._frames_between(start, end_t)
        final = self._run_analysis(times, poses)
        if final.exercise is None:
            return
        if self.require_count and not final.repetitions:
            # Sem nenhuma repetição contada: quase sempre andar/ajustar posição (o RF sempre escolhe
            # uma das 3 classes). Na webcam o contador acerta as séries reais; um engasgo forte de
            # rede que deixe uma série real inconclusiva também a tiraria da lista.
            self.stats["no_count_rejected"] = self.stats.get("no_count_rejected", 0) + 1
            logger.info("live: trecho de %.1f s sem repetições contadas descartado", duration)
            return
        if self.gate is not None and not self.gate.accepts(final.features):
            self.stats["gate_rejected"] += 1
            logger.info("live: trecho de %.1f s descartado pelo filtro de exercício", duration)
            return
        kept = {"index": len(self._sets) + 1, "exercise": final.exercise,
                "repetitions": final.repetitions, "duration_s": round(duration, 1)}
        self._sets.append(kept)
        if self.on_set_kept is not None:
            try:
                self.on_set_kept(dict(kept), final, self._shape)
            except Exception:
                logger.exception("live: falha ao pedir o feedback da série")

    def _change_geometry(self, t: float) -> None:
        """Tamanho do quadro mudou (ex.: girou o celular): fecha a série e recomeça sem misturar geometrias."""
        if self._state == "active":
            self._close_set(self._last_t)
        self._frames.clear()
        self._state, self._low_since, self._high_since, self._rest_start = "waiting", None, None, None
        self._last_pose_t = None
        self._first_t = t
        self._reset_segmenter()

    def _trim(self, t: float) -> None:
        while len(self._frames) > 1 and self._frames[0][0] < t - PRE_ROLL_MS:
            self._frames.popleft()

    # ---- saída -------------------------------------------------------------------------------
    @staticmethod
    def _pose_message(detected: bool, landmarks: np.ndarray):
        if not detected:
            return None
        return [[round(float(v), 4) if math.isfinite(v) else 0.0 for v in row[[0, 1, 3]]] for row in landmarks]

    def _record_rate(self, t: float) -> None:
        self._recent.append(t)
        while self._recent and self._recent[0] < t - FPS_WINDOW_MS:
            self._recent.popleft()

    def _measured_fps(self) -> float | None:
        if len(self._recent) < 5 or self._recent[-1] <= self._recent[0]:
            return None
        return round((len(self._recent) - 1) * 1000 / (self._recent[-1] - self._recent[0]), 1)

    def _maybe_state(self, t: float) -> dict | None:
        now = self.clock()
        key = (self._state, len(self._sets))
        if self._emitted is not None and self._emitted[1:] == key and now - self._emitted[0] < STATE_INTERVAL_SECONDS:
            return None
        self._emitted = (now, *key)
        return self._state_message(t)

    def _state_message(self, t: float) -> dict:
        active = self._state == "active"
        analysis = self._analysis if active else None
        tip = TIP_STEP_BACK if self._state == "no_person" else (analysis.tip if analysis else None)
        return {"type": "state", "t": t, "state": self._state,
                "exercise": analysis.display_exercise if analysis else None,
                "repetitions": analysis.repetitions if analysis else None,
                "current_set": ({"index": len(self._sets) + 1, "elapsed_s": round((t - self._moving_since) / 1000, 1)}
                                if active else None),
                "rest_elapsed_s": round((t - self._rest_start) / 1000, 1) if self._state == "rest" else None,
                "sets": list(self._sets), "tip": tip, "measured_fps": self._measured_fps()}

    def _fail(self, message: dict) -> list[dict]:
        self.finished = True
        return [message]
