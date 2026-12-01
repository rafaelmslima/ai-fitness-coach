"""Rota WebSocket /api/v1/live com sessão falsa (sem MediaPipe)."""

import json
import struct

import pytest

pytest.importorskip("fastapi", reason="Instale requirements-api-dev.txt.")
pytest.importorskip("httpx2", reason="Instale requirements-api-dev.txt.")
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.api.main import build_api
from src.api.settings import Settings

START = json.dumps({"type": "start", "protocol": "live/1", "facing": "user"})


class FakeSession:
    def __init__(self):
        self.frames, self.finished = [], False
        self.stats = {}

    def on_frame(self, t_ms, jpeg):
        self.frames.append((t_ms, jpeg))
        return [{"type": "pose", "t": t_ms, "landmarks": None},
                {"type": "state", "t": t_ms, "state": "waiting", "exercise": None, "repetitions": None,
                 "current_set": None, "rest_elapsed_s": None, "sets": [], "tip": None, "measured_fps": None}]

    def stop(self):
        self.finished = True
        return {"type": "closed", "sets": []}


def make_client(factory="fake", engine_available=True):
    api = build_api(Settings(), ready_engine=lambda path: None)
    api.state.engine_available = engine_available
    sessions = []

    def build():
        session = FakeSession()
        sessions.append(session)
        return session, lambda: None

    if factory == "fake":
        api.state.live_session_factory = build
    return TestClient(api), api, sessions


def frame(t, payload=b"jpeg"):
    return struct.pack("<d", t) + payload


def test_ws_start_ready_frames_stop_closed():
    client, _, sessions = make_client()
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        ready = ws.receive_json()
        assert ready == {"type": "ready", "protocol": "live/1", "max_side": 960, "target_fps": 30, "jpeg_quality": 0.6}
        ws.send_bytes(frame(1234.5))
        assert ws.receive_json()["type"] == "pose"
        assert ws.receive_json()["type"] == "state"
        ws.send_text(json.dumps({"type": "stop"}))
        assert ws.receive_json() == {"type": "closed", "sets": []}
    assert sessions[0].frames == [(1234.5, b"jpeg")] and sessions[0].finished


def test_ws_second_client_busy():
    client, _, _ = make_client()
    with client.websocket_connect("/api/v1/live") as first:
        first.send_text(START)
        assert first.receive_json()["type"] == "ready"
        with client.websocket_connect("/api/v1/live") as second:
            error = second.receive_json()
            assert error["type"] == "error" and error["code"] == "BUSY"
            assert "Tente em instantes" in error["message"]
        first.send_text(json.dumps({"type": "stop"}))
        assert first.receive_json()["type"] == "closed"
    with client.websocket_connect("/api/v1/live") as third:  # slot liberado ao encerrar
        third.send_text(START)
        assert third.receive_json()["type"] == "ready"


@pytest.mark.parametrize("first", [
    "não é json", json.dumps({"type": "start", "protocol": "live/9", "facing": "user"}),
    json.dumps({"type": "start", "protocol": "live/1", "facing": "back"}), json.dumps({"type": "stop"}),
])
def test_ws_bad_first_message(first):
    client, _, _ = make_client()
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(first)
        error = ws.receive_json()
        assert error["type"] == "error" and error["code"] == "BAD_MESSAGE"


def test_ws_binary_first_message_is_bad_message():
    client, _, _ = make_client()
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_bytes(frame(1.0))
        assert ws.receive_json()["code"] == "BAD_MESSAGE"


def test_ws_engine_unavailable():
    client, _, _ = make_client(factory=None, engine_available=False)
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        error = ws.receive_json()
        assert error["code"] == "ENGINE_UNAVAILABLE" and "indisponível" in error["message"]


def test_ws_session_creation_failure_is_engine_unavailable():
    client, api, _ = make_client()

    def broken():
        raise OSError("modelo ausente")

    api.state.live_session_factory = broken
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        assert ws.receive_json()["code"] == "ENGINE_UNAVAILABLE"


def test_ws_frame_processing_failure_is_internal_error():
    client, api, _ = make_client()

    class Boom(FakeSession):
        def on_frame(self, t_ms, jpeg):
            raise RuntimeError("falha do SDK")

    api.state.live_session_factory = lambda: (Boom(), lambda: None)
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        ws.receive_json()
        ws.send_bytes(frame(1.0))
        error = ws.receive_json()
        assert error["code"] == "INTERNAL" and "falha do SDK" not in error["message"]


def test_ws_session_error_message_closes_connection():
    client, api, _ = make_client()

    class Oversize(FakeSession):
        def on_frame(self, t_ms, jpeg):
            return [{"type": "error", "code": "FRAME_TOO_LARGE", "message": "grande"}]

    api.state.live_session_factory = lambda: (Oversize(), lambda: None)
    with client.websocket_connect("/api/v1/live") as ws:
        ws.send_text(START)
        ws.receive_json()
        ws.send_bytes(frame(1.0))
        assert ws.receive_json()["code"] == "FRAME_TOO_LARGE"
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_live_rest_config_waits_longer_than_calibrated_only_in_live(monkeypatch):
    """Pausa de pé entre agachamentos não fecha a série: o ao vivo exige 3 s; o calibrado segue 2 s."""
    from src.api.live import live_rest_config
    from src.live.rest_detector import load_config

    monkeypatch.delenv("LIVE_ENTER_REST_SECONDS", raising=False)
    monkeypatch.delenv("LIVE_REST_THRESHOLD", raising=False)
    config = live_rest_config()
    assert (config.enter_rest_seconds, config.threshold) == (3.0, 0.045)
    assert load_config().enter_rest_seconds == 2.0
    monkeypatch.setenv("LIVE_ENTER_REST_SECONDS", "2.5")
    assert live_rest_config().enter_rest_seconds == 2.5
