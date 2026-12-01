"""Rota experimental /api/v1/llm: sem rede, com resumo do motor e cliente LLM injetados."""

from pathlib import Path

import cv2
import numpy as np
import pytest

pytest.importorskip("fastapi", reason="Instale requirements-api-dev.txt.")
pytest.importorskip("httpx2", reason="Instale requirements-api-dev.txt.")
from fastapi.testclient import TestClient

from src.api import llm
from src.api.main import build_api
from src.api.settings import Settings
from src.features.extraction import FEATURE_NAMES
from src.live_camera_llm.coach import Feedback, FeedbackPoint

ROUTE = "/api/v1/llm/feedback"
FIELDS = {"experimental", "status", "exercise", "repetitions", "summary", "points", "provider", "model", "message"}
OPENAI = {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "sk-test"}
MOTION = llm.MotionSummary("bicep_curls", 3, {"cotovelo esquerdo (graus)": {"p5": 40.0, "p95": 170.0}}, [])


def mp4(path: Path) -> bytes:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (96, 64))
    for index in range(60):
        writer.write(np.full((64, 96, 3), index % 256, dtype=np.uint8))
    writer.release()
    return path.read_bytes()


class FakeClient:
    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def feedback(self, exercise, repetitions, measures, notes=None):
        self.calls.append((exercise, repetitions, measures))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


GOOD = Feedback("Boa execução.", (FeedbackPoint("ok", "Braço estica bem", "Chegou a 170°."),
                                  FeedbackPoint("risk", "Tronco balançando", "Segure o abdômen.")))


def app_with(env, *, answer=GOOD, mode="real", motion=MOTION):
    api = build_api(Settings(mode=mode))
    client = FakeClient(answer)
    api.state.llm_settings = lambda: llm.llm_settings(env)
    api.state.llm_client_factory = lambda config: client
    api.state.llm_motion_summary = lambda path, temporal_mode: motion
    return TestClient(api), client


def post(test_client, data):
    return test_client.post(ROUTE, files={"file": ("treino.mp4", data, "video/mp4")})


@pytest.fixture
def video(tmp_path):
    return mp4(tmp_path / "v.mp4")


def test_settings_from_env_never_expose_key():
    assert llm.llm_settings({}).problem.startswith("LLM não configurado")
    assert llm.llm_settings({"OPENAI_API_KEY": "sk"}).model == "gpt-4.1-mini"
    assert llm.llm_settings({"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "COLE_SUA_CHAVE_AQUI"}).problem
    local = llm.llm_settings({"LLM_PROVIDER": "compatible"})
    assert (local.provider, local.model, local.problem) == ("compatible", "llama3.2:3b", None)
    client, _ = app_with(OPENAI)
    response = client.get("/api/v1/llm/status")
    assert response.json()["available"] is True and "sk-test" not in response.text


def test_feedback_uses_engine_exercise_and_llm_points(video):
    client, fake = app_with(OPENAI)
    response = post(client, video)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == FIELDS and body["experimental"] is True
    assert (body["exercise"], body["repetitions"], body["summary"]) == ("bicep_curls", 3, "Boa execução.")
    assert [p["level"] for p in body["points"]] == ["ok", "risk"]
    assert fake.calls == [("bicep_curls", 3, MOTION.measures)]


def test_unconfigured_or_demo_never_calls_llm(video):
    client, fake = app_with({})
    response = post(client, video)
    assert response.status_code == 503 and response.json()["message"].startswith("[LLM_UNAVAILABLE]")
    client, fake = app_with(OPENAI, mode="demo")
    assert client.get("/api/v1/llm/status").json()["available"] is False
    assert post(client, video).status_code == 503 and fake.calls == []


def test_llm_failure_keeps_engine_result_without_invented_feedback(video):
    client, _ = app_with(OPENAI, answer=ValueError("json"))
    response = post(client, video)
    body = response.json()
    assert response.status_code == 502 and body["message"].startswith("[LLM_FAILED]")
    assert (body["exercise"], body["summary"], body["points"]) == ("bicep_curls", None, [])


def test_engine_errors_are_passed_through(video):
    client, fake = app_with(OPENAI, motion="[INSUFFICIENT_POSE] Não encontramos uma pessoa no vídeo.")
    response = post(client, video)
    assert response.status_code == 422 and response.json()["message"].startswith("[INSUFFICIENT_POSE]")
    client, fake = app_with(OPENAI, motion=llm.MotionSummary("squats", None, {}, []))
    response = post(client, video)
    assert response.status_code == 422 and response.json()["message"].startswith("[NOT_ENOUGH_MOTION]")
    assert fake.calls == []


def test_upload_errors_use_llm_shape():
    client, _ = app_with(OPENAI)
    response = client.post(ROUTE, files={"file": ("a.txt", b"oi", "text/plain")})
    assert response.status_code in {400, 415, 422} and set(response.json()) == FIELDS


def test_motion_summary_uses_valid_frames_and_skips_short_series():
    n = 40
    values = np.zeros((n, len(FEATURE_NAMES)))
    values[:, 2] = np.linspace(30, 170, n)  # cotovelo esquerdo
    valid = np.zeros_like(values, dtype=bool)
    valid[:, 2] = True
    valid[:5, 0] = True  # joelho com poucos quadros válidos: ignorado
    valid[:, FEATURE_NAMES.index("hip_vertical_velocity_body_per_s")] = True
    arrays = {"frame_features": values, "frame_features_valid": valid}
    measures = llm.summarize_motion(arrays, "bicep_curls")
    assert list(measures) == ["cotovelo esquerdo (graus)"]  # velocidade do quadril fora da rosca
    elbow = measures["cotovelo esquerdo (graus)"]
    assert elbow["p5"] == pytest.approx(37, abs=1) and elbow["p95"] == pytest.approx(163, abs=1)
    assert "velocidade vertical do quadril (troncos/s)" in llm.summarize_motion(arrays, "squats")


def test_trunk_thigh_angle_ignores_camera_shake():
    """Corpo parado e câmera tremendo: tudo se desloca junto e o ângulo tronco × coxa não muda."""
    n = 40
    landmarks = np.zeros((n, 33, 3))
    body = {11: (0.45, 0.30), 12: (0.55, 0.30), 23: (0.46, 0.55), 24: (0.54, 0.55), 25: (0.46, 0.75), 26: (0.54, 0.75)}
    shake = np.stack([0.03 * np.sin(np.arange(n)), 0.05 * np.cos(np.arange(n) / 2)], axis=1)
    for index, xy in body.items():
        landmarks[:, index, :2] = np.asarray(xy) + shake
    arrays = {"frame_features": np.zeros((n, len(FEATURE_NAMES))),
              "frame_features_valid": np.zeros((n, len(FEATURE_NAMES)), dtype=bool),
              "landmarks": landmarks, "mask_valid_landmark": np.ones((n, 33), dtype=bool)}
    measures = llm.summarize_motion(arrays, "bicep_curls", (640, 480))
    left = measures["tronco × coxa esquerdo (graus)"]
    assert left["amplitude"] == pytest.approx(0, abs=0.01) and left["mediana"] > 170
