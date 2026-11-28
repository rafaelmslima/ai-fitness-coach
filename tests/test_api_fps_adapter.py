"""EM-14: integração do adaptador de FPS na API, atrás de FPS_ADAPTER (padrão off).

Usa um motor injetado que só registra o arquivo recebido; não carrega modelo.
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("fastapi", reason="Instale requirements-api-dev.txt.")
pytest.importorskip("httpx2", reason="Instale requirements-api-dev.txt.")
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.api.settings import Settings
from src.fps_adapter import adapter as adapter_module
from src.fps_adapter.plan import passes_engine_rule
from src.pipeline.contract import AnalysisResult

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                reason="FFmpeg/ffprobe não instalados")
ROUTE = "/api/v1/analyze"


def make_video(path: Path, rate: int, *, jitter_ms: float = 0.0) -> bytes:
    vf = ["-vf", f"settb=1/90000,setpts='(N/{rate}+if(eq(mod(N,3),1),{jitter_ms / 1000},0))/TB'",
          "-fps_mode", "passthrough", "-enc_time_base:v", "1/90000"] if jitter_ms else []
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=96x64:r={rate}:d=2",
                    *vf, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-video_track_timescale", "90000", str(path)], check=True)
    return path.read_bytes()


class RecordingEngine:
    """Motor falso: guarda o caminho e os tempos do vídeo que de fato chegou a ele."""

    def __init__(self):
        self.paths: list[str] = []
        self.engine_ready: list[bool] = []

    def __call__(self, video_path: str) -> AnalysisResult:
        info = adapter_module.probe(Path(video_path))
        self.paths.append(Path(video_path).name)
        self.engine_ready.append(passes_engine_rule(info["pts"], info["avg_frame_rate"]))
        return AnalysisResult(status="success", exercise="squats", repetitions=3, warnings=["Aviso do motor."],
                              message="ok")


@pytest.fixture
def temp_files(tmp_path, monkeypatch):
    folder = tmp_path / "upload-temporaries"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    yield folder
    assert not list(folder.iterdir()), "o arquivo adaptado deve sair junto com o temporário"


def client(engine, *, fps_adapter: bool):
    return TestClient(create_app(Settings(fps_adapter=fps_adapter), ready_engine=engine))


def post(c, data):
    return c.post(ROUTE, files={"file": ("treino.mp4", data, "video/mp4")})


def test_flag_is_off_by_default_and_from_env(monkeypatch):
    assert Settings().fps_adapter is False
    monkeypatch.setenv("FPS_ADAPTER", "on")
    assert Settings.from_env().fps_adapter is True
    monkeypatch.setenv("FPS_ADAPTER", "off")
    assert Settings.from_env().fps_adapter is False


def test_off_keeps_todays_behaviour(tmp_path, temp_files):
    engine = RecordingEngine()
    response = post(client(engine, fps_adapter=False), make_video(tmp_path / "j.mp4", 30, jitter_ms=1.2))
    assert response.status_code == 200
    assert engine.paths == ["video.mp4"] and engine.engine_ready == [False]
    assert not any("[FPS_ADAPTED]" in w for w in response.json()["warnings"])


def test_on_sends_adapted_video_and_appends_warning(tmp_path, temp_files):
    engine = RecordingEngine()
    response = post(client(engine, fps_adapter=True), make_video(tmp_path / "j.mp4", 30, jitter_ms=1.2))
    assert response.status_code == 200, response.text
    assert engine.paths == ["adapted_30fps.mp4"] and engine.engine_ready == [True]
    warnings = response.json()["warnings"]
    assert warnings[0] == "Aviso do motor."
    assert warnings[-1].startswith("[FPS_ADAPTED]")


def test_on_passes_exact_30_through(tmp_path, temp_files):
    engine = RecordingEngine()
    response = post(client(engine, fps_adapter=True), make_video(tmp_path / "v30.mp4", 30))
    assert response.status_code == 200
    assert engine.paths == ["video.mp4"]
    assert not any("[FPS_ADAPTED]" in w for w in response.json()["warnings"])


def test_on_rejects_25_fps_with_contract_code_without_calling_engine(tmp_path, temp_files):
    engine = RecordingEngine()
    response = post(client(engine, fps_adapter=True), make_video(tmp_path / "v25.mp4", 25))
    assert response.status_code == 422
    assert response.json()["message"].startswith("[UNSUPPORTED_FPS]")
    assert engine.paths == []


def test_missing_ffmpeg_falls_back_to_original(tmp_path, temp_files, monkeypatch):
    data = make_video(tmp_path / "j.mp4", 30, jitter_ms=1.2)
    monkeypatch.setattr(adapter_module.shutil, "which", lambda _tool: None)
    engine = RecordingEngine()
    monkeypatch.setattr(RecordingEngine, "__call__", lambda self, p: (
        self.paths.append(Path(p).name)
        or AnalysisResult(status="error", message="[UNSUPPORTED_TIMING] motor recusou")))
    response = post(client(engine, fps_adapter=True), data)
    assert engine.paths == ["video.mp4"]
    assert response.status_code == 422
