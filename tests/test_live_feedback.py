"""Feedback do LLM por série no ao vivo: pool próprio, erros amigáveis, sem rede (cliente falso)."""

import json
import struct
import threading
import time

import numpy as np
import pytest

pytest.importorskip("fastapi", reason="Instale requirements-api-dev.txt.")
pytest.importorskip("httpx2", reason="Instale requirements-api-dev.txt.")
from fastapi.testclient import TestClient

from src.api import llm
from src.api.live_feedback import ERROR_MESSAGE, feedback_enabled
from src.api.main import build_api
from src.api.settings import Settings
from src.features.extraction import FEATURE_NAMES
from src.live.engine import LiveAnalysis
from src.live_camera_llm.coach import Feedback, FeedbackPoint

START = json.dumps({"type": "start", "protocol": "live/1", "facing": "user"})
STOP = json.dumps({"type": "stop"})
OPENAI = {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "sk-test"}
GOOD = Feedback("Boa execução.", (FeedbackPoint("ok", "Joelho dobra bem", "Chegou a 80°."),
                                  FeedbackPoint("attention", "Tronco", "Mantenha o peito aberto.")))


def arrays(n=60):
    rng = np.random.default_rng(0)
    return {"frame_features": rng.uniform(20, 170, (n, len(FEATURE_NAMES))),
            "frame_features_valid": np.ones((n, len(FEATURE_NAMES)), dtype=bool)}


class FakeClient:
    def __init__(self, answer=GOOD, gate=None):
        self.answer, self.gate, self.calls = answer, gate, []

    def feedback(self, exercise, repetitions, measures, notes=None):
        self.calls.append((exercise, repetitions, measures))
        if self.gate is not None:
            self.gate.wait(5)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class FakeSession:
    """Cada quadro devolve um `state`; o quadro `close` fecha uma série chamando o gancho como a real."""

    def __init__(self, analysis):
        self.analysis, self.finished, self.stats, self.on_set_kept, self.n = analysis, False, {}, None, 0

    def on_frame(self, t_ms, jpeg):
        out = [{"type": "state", "t": t_ms, "state": "waiting", "exercise": None, "repetitions": None,
                "current_set": None, "rest_elapsed_s": None, "sets": [], "tip": None, "measured_fps": None}]
        if jpeg == b"close" and self.on_set_kept:
            self.n += 1
            self.on_set_kept({"index": self.n, "exercise": "squats", "repetitions": 3, "duration_s": 9.0},
                             self.analysis, (640, 480))
        return out

    def stop(self):
        return {"type": "closed", "sets": []}


def make(env=OPENAI, client=None, analysis=None, mode="real"):
    api = build_api(Settings(mode=mode), ready_engine=lambda path: None)
    api.state.engine_available = True
    api.state.llm_settings = lambda: llm.llm_settings(env)
    client = client or FakeClient()
    api.state.llm_client_factory = lambda config: client
    session = FakeSession(analysis or LiveAnalysis("squats", 3, 5, None, arrays=arrays()))
    api.state.live_session_factory = lambda: (session, lambda: None)
    return TestClient(api), client, session


def frame(t, payload=b"x"):
    return struct.pack("<d", t) + payload


def until(ws, kind, limit=40):
    seen = []
    for _ in range(limit):
        message = ws.receive_json()
        seen.append(message)
        if message["type"] == kind:
            return message, seen
    raise AssertionError(f"sem {kind}: {seen}")


def feedback_messages(seen):
    return [m for m in seen if m["type"] == "feedback"]


def test_success_sends_pending_then_feedback_once():
    client, fake, _ = make()
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        ws.receive_json()
        ws.send_bytes(frame(1, b"close"))
        pending, _ = until(ws, "feedback")
        assert pending == {"type": "feedback", "set": 1, "status": "pending"}
        done, _ = until(ws, "feedback")
        assert done["set"] == 1 and done["status"] == "success" and done["summary"] == "Boa execução."
        assert done["points"] == [{"level": "ok", "title": "Joelho dobra bem", "detail": "Chegou a 80°."},
                                  {"level": "attention", "title": "Tronco", "detail": "Mantenha o peito aberto."}]
        assert done["model"] == "gpt-4.1-mini" and "Experimental" in done["message"]
        ws.send_text(STOP)
        _, seen = until(ws, "closed")
        assert feedback_messages(seen) == []
    assert len(fake.calls) == 1
    exercise, reps, measures = fake.calls[0]
    assert exercise == "squats" and reps == 3 and measures  # resumo de ângulos, nunca quadros


@pytest.mark.parametrize("answer", [RuntimeError("rede"), ValueError("JSON ruim"), TimeoutError()])
def test_failure_sends_friendly_error_and_session_continues(answer):
    client, _, _ = make(client=FakeClient(answer))
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        ws.receive_json()
        ws.send_bytes(frame(1, b"close"))
        until(ws, "feedback")
        error, _ = until(ws, "feedback")
        assert error["status"] == "error" and error["message"] == ERROR_MESSAGE
        assert error["summary"] is None and error["points"] == []
        ws.send_bytes(frame(2))  # a sessão segue viva
        until(ws, "state")


def test_no_measures_is_error_without_calling_llm():
    empty = LiveAnalysis("squats", 3, 5, None, arrays={
        "frame_features": np.zeros((3, len(FEATURE_NAMES))),
        "frame_features_valid": np.zeros((3, len(FEATURE_NAMES)), bool)})
    client, fake, _ = make(analysis=empty)
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        ws.receive_json()
        ws.send_bytes(frame(1, b"close"))
        until(ws, "feedback")
        error, _ = until(ws, "feedback")
        assert error["status"] == "error" and "corpo" in error["message"]
    assert fake.calls == []


@pytest.mark.parametrize("env,flag", [({}, "1"), (OPENAI, "0")])
def test_disabled_makes_no_calls(monkeypatch, env, flag):
    monkeypatch.setenv("LIVE_LLM_FEEDBACK", flag)
    client, fake, session = make(env=env)
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        ws.receive_json()
        ws.send_bytes(frame(1, b"close"))
        until(ws, "state")
        assert session.on_set_kept is None
        ws.send_text(STOP)
        _, seen = until(ws, "closed")
        assert feedback_messages(seen) == []
    assert fake.calls == []


def test_demo_mode_disables_feedback():
    client, fake, session = make(mode="demo")
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        ws.receive_json()
        ws.send_bytes(frame(1, b"close"))
        until(ws, "state")
    assert session.on_set_kept is None and fake.calls == []


def test_feedback_enabled_rules():
    on, off = llm.llm_settings(OPENAI), llm.llm_settings({})
    assert feedback_enabled(on, env={}) and feedback_enabled(on, env={"LIVE_LLM_FEEDBACK": "1"})
    assert not feedback_enabled(on, env={"LIVE_LLM_FEEDBACK": "0"})
    assert not feedback_enabled(off, env={}) and not feedback_enabled(on, demo=True, env={})


def test_slow_llm_does_not_block_frames_and_pending_is_dropped_after_close():
    gate = threading.Event()
    client, fake, _ = make(client=FakeClient(gate=gate))
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        ws.receive_json()
        ws.send_bytes(frame(1, b"close"))
        until(ws, "feedback")  # pending
        for t in (2, 3, 4):  # o LLM segue preso e os quadros continuam sendo processados
            ws.send_bytes(frame(t))
            until(ws, "state")
        ws.send_text(STOP)
        _, seen = until(ws, "closed")
        assert feedback_messages(seen) == []
    gate.set()  # libera o cliente depois que a sessão acabou: nada a enviar, nada quebra
    time.sleep(0.2)
    assert len(fake.calls) == 1
    with client.websocket_connect("/api/v1/live") as ws:  # servidor segue saudável
        ws.send_text(START)
        assert ws.receive_json()["type"] == "ready"
