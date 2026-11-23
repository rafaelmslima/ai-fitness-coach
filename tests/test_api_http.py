"""Testes HTTP com MP4 pequeno e sem carregar modelos científicos."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields
import hashlib
import json
import os
from pathlib import Path
from shutil import which
import subprocess
import tempfile
from threading import Event

import cv2
import numpy as np
import pytest

pytest.importorskip("fastapi", reason="Instale requirements-api-dev.txt.")
pytest.importorskip("httpx2", reason="Instale requirements-api-dev.txt.")
from fastapi.testclient import TestClient

from src.api import main as api_main
from src.api.main import build_api, create_app
from src.api.settings import LOCAL_ORIGINS, Settings
from src.api.uploads import MULTIPART_OVERHEAD_BYTES
from src.pipeline.contract import AnalysisResult

ROUTE = "/api/v1/analyze"
HEADER = "X-Analysis-Mode"
FIELDS = {field.name for field in fields(AnalysisResult)}


def mp4(path: Path, *, frame_count: int = 30, fps: int = 30) -> bytes:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (96, 64))
    try:
        assert writer.isOpened()
        for index in range(frame_count):
            writer.write(np.full((64, 96, 3), index % 256, dtype=np.uint8))
    finally:
        writer.release()
    return path.read_bytes()


@pytest.fixture
def video(tmp_path) -> bytes:
    return mp4(tmp_path / "source.mp4")


@pytest.fixture
def temp_files(tmp_path, monkeypatch):
    folder = tmp_path / "upload-temporaries"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    yield folder
    assert not list(folder.iterdir())


def post(client, data, *, name="treino.MP4", mime="video/mp4", origin=None):
    headers = {"Origin": origin} if origin else {}
    return client.post(ROUTE, files={"file": (name, data, mime)}, headers=headers)


def error(response, status, code, *, mode="real"):
    assert response.status_code == status, response.text
    assert response.headers[HEADER] == mode
    body = response.json()
    assert set(body) == FIELDS and len(body) == 8
    assert body["status"] == "error"
    assert body["exercise"] is body["repetitions"] is body["confidence"] is None
    assert body["message"].startswith(f"[{code}]")
    return body


def test_health_exercises_and_live_openapi():
    client = TestClient(create_app(Settings()))
    response = client.get("/api/v1/health")
    assert response.status_code == 200 and response.headers[HEADER] == "real"
    assert response.json() == {
        "status": "ok", "api_version": "v1", "analysis_mode": "real", "engine_available": False,
    }
    response = client.get("/api/v1/exercises")
    assert response.status_code == 200 and response.headers[HEADER] == "real"
    assert response.json() == {"exercises": [
        {"id": "squats", "name": "Agachamento"},
        {"id": "bicep_curls", "name": "Rosca bíceps"},
        {"id": "jumping_jacks", "name": "Polichinelo"},
    ]}
    spec = client.get("/openapi.json").json()
    expected = Path(__file__).resolve().parents[1] / "docs/openapi.json"
    assert spec == json.loads(expected.read_text(encoding="utf-8"))
    assert client.get("/docs").status_code == 200


def test_unavailable_at_startup_never_uses_scientific_engine_or_demo(video, temp_files, monkeypatch):
    from src.pipeline import demo

    def forbidden(*args, **kwargs):
        pytest.fail("Um motor indisponível não pode produzir resultado real ou demo.")

    monkeypatch.setattr(demo, "analyze_video_demo", forbidden)
    monkeypatch.setattr(api_main, "analyze_video", forbidden)
    monkeypatch.setattr(api_main, "check_real_engine", lambda: False)
    with TestClient(create_app(Settings())) as client:
        assert client.get("/api/v1/health").json()["engine_available"] is False
        error(post(client, video), 503, "MODEL_UNAVAILABLE")


def test_default_real_composition_calls_facade_after_successful_startup(video, temp_files, monkeypatch):
    events = []

    def check():
        events.append("check")
        return True

    def analyze(path):
        events.append(Path(path))
        assert Path(path).read_bytes() == video
        return AnalysisResult(
            status="success", exercise="squats", repetitions=2,
            duration_seconds=1.0, processed_frames=30, message="Resultado da fachada de teste.",
        )

    monkeypatch.setattr(api_main, "check_real_engine", check)
    monkeypatch.setattr(api_main, "analyze_video", analyze)
    with TestClient(create_app(Settings())) as client:
        assert client.get("/api/v1/health").json()["engine_available"] is True
        response = post(client, video)
    assert response.status_code == 200 and response.headers[HEADER] == "real"
    assert set(response.json()) == FIELDS and response.json()["confidence"] is None
    assert events[0] == "check" and len(events) == 2
    assert not events[1].exists()


def test_local_reference_clip_runs_real_pipeline(temp_files):
    clip = os.environ.get("RA08_W12_REFERENCE_CLIP")
    if clip is None:
        pytest.skip("Requer o recorte local autorizado de w12 e o bundle científico.")
    data = Path(clip).read_bytes()
    assert hashlib.sha256(data).hexdigest() == "86774536a06ddd83390a374a0520497f8954b482a1049495dd9e000eac7ce75c"
    with TestClient(create_app(Settings())) as client:
        assert client.get("/api/v1/health").json()["engine_available"] is True
        response = post(client, data)
    assert response.status_code == 200 and response.headers[HEADER] == "real"
    body = response.json()
    assert set(body) == FIELDS
    assert (body["exercise"], body["repetitions"], body["processed_frames"]) == ("squats", 2, 120)
    assert body["confidence"] is None and body["duration_seconds"] == 4
    assert any(w.startswith("[COUNTING_PRELIMINARY]") for w in body["warnings"])


def test_opt_in_demo_is_labelled_and_real_engine_stays_unavailable(video, temp_files):
    client = TestClient(create_app(Settings(mode="demo")))
    health = client.get("/api/v1/health")
    assert health.headers[HEADER] == "demo" and health.json()["engine_available"] is False
    response = post(client, video, mime="application/octet-stream", origin=LOCAL_ORIGINS[0])
    assert response.status_code == 200 and response.headers[HEADER] == "demo"
    body = response.json()
    assert set(body) == FIELDS
    assert body["confidence"] is body["duration_seconds"] is body["processed_frames"] is None
    assert "DEMONSTRAÇÃO" in body["warnings"][0]
    assert response.headers["Access-Control-Allow-Origin"] == LOCAL_ORIGINS[0]
    error(post(client, b""), 400, "EMPTY_UPLOAD", mode="demo")


def test_responses_pass_existing_typescript_validator(video, temp_files):
    node = which("node")
    if node is None:
        pytest.skip("Node 24 é necessário para executar o validador TypeScript.")
    responses = [
        post(TestClient(create_app(Settings(mode=mode))), video).json()
        for mode in ("real", "demo")
    ]
    contract_path = Path(__file__).resolve().parents[1] / "frontend/src/types/api.ts"
    script = """
        import { readFileSync } from "node:fs";
        import assert from "node:assert/strict";
        const { isAnalysisResult } = await import(process.argv[1]);
        const payloads = JSON.parse(readFileSync(0, "utf8"));
        assert.deepEqual(payloads.map(x => x.status), ["error", "success"]);
        assert(payloads.every(isAnalysisResult));
    """
    check = subprocess.run(
        [node, "--input-type=module", "--experimental-strip-types", "-e", script, contract_path.as_uri()],
        input=json.dumps(responses), capture_output=True, text=True, encoding="utf-8", timeout=15,
    )
    assert check.returncode == 0, check.stderr


@pytest.mark.parametrize(("data", "name", "mime", "status", "code"), [
    (b"", "v.mp4", "video/mp4", 400, "EMPTY_UPLOAD"),
    (b"video", "v.avi", "video/mp4", 415, "UNSUPPORTED_FORMAT"),
    (b"video", "../v.mp4", "video/mp4", 415, "UNSUPPORTED_FORMAT"),
    (b"video", "v.mp4", "video/quicktime", 415, "UNSUPPORTED_FORMAT"),
    (b"not mp4", "v.mp4", "video/mp4", 415, "UNSUPPORTED_FORMAT"),
    (b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00isommp42", "v.mp4", "video/mp4", 422, "INVALID_VIDEO"),
])
def test_invalid_uploads_are_classified_before_readiness(data, name, mime, status, code, temp_files):
    error(post(TestClient(create_app(Settings())), data, name=name, mime=mime), status, code)


def test_exact_file_size_and_oversized_file_have_distinct_responses(video, temp_files):
    client = TestClient(create_app(Settings(max_upload_bytes=len(video))))
    error(post(client, video), 503, "MODEL_UNAVAILABLE")
    error(post(client, video + b"x"), 413, "FILE_TOO_LARGE")


def test_length_header_and_stream_each_limit_multipart(video, temp_files, monkeypatch):
    from starlette import formparsers

    opened_files = []
    spool_factory = formparsers.SpooledTemporaryFile

    def tracked_spool(*args, **kwargs):
        spool = spool_factory(*args, **kwargs)
        opened_files.append(spool)
        return spool

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", tracked_spool)
    monkeypatch.setattr(formparsers.MultiPartParser, "spool_max_size", 128)
    client = TestClient(create_app(Settings(max_upload_bytes=len(video))))
    limit = len(video) + MULTIPART_OVERHEAD_BYTES
    content_type = {"Content-Type": "multipart/form-data; boundary=boundary"}
    declared = client.post(ROUTE, content=b"", headers=content_type | {"Content-Length": str(limit + 1)})
    error(declared, 413, "FILE_TOO_LARGE")

    def chunks():
        yield b'--boundary\r\nContent-Disposition: form-data; name="file"; filename="clip.mp4"\r\n\r\n'
        yield video
        yield b"x" * MULTIPART_OVERHEAD_BYTES
        pytest.fail("O corpo deve ser interrompido assim que ultrapassar o teto.")

    # A chamada ASGI envia eventos separados e não usa o buffer do TestClient.
    import httpx2

    async def stream():
        for chunk in chunks():
            yield chunk

    async def send():
        transport = httpx2.ASGITransport(app=create_app(Settings(max_upload_bytes=len(video))))
        async with httpx2.AsyncClient(transport=transport, base_url="http://test") as async_client:
            return await async_client.post(ROUTE, content=stream(), headers=content_type)

    error(asyncio.run(send()), 413, "FILE_TOO_LARGE")
    assert len(opened_files) == 1 and opened_files[0].closed


def test_rejects_path_in_upload_name_even_with_valid_video(video, temp_files):
    client = TestClient(create_app(Settings()))
    error(post(client, video, name="../clip.mp4"), 415, "UNSUPPORTED_FORMAT")


@pytest.mark.parametrize("files", [
    {"video": ("v.mp4", b"wrong field", "video/mp4")},
    [("file", ("a.mp4", b"1", "video/mp4")), ("file", ("b.mp4", b"2", "video/mp4"))],
    [("file", ("a.mp4", b"1", "video/mp4")), ("extra", (None, "data"))],
])
def test_missing_duplicate_or_extra_parts_are_invalid_request(files, temp_files):
    client = TestClient(create_app(Settings()))
    error(client.post(ROUTE, files=files), 422, "INVALID_REQUEST")


def test_rejects_missing_boundary_and_truncated_multipart(temp_files):
    client = TestClient(create_app(Settings()))
    error(client.post(ROUTE, json={"file": "private/value"}), 415, "UNSUPPORTED_FORMAT")
    error(client.post(ROUTE, headers={"Content-Type": "multipart/form-data"}), 422, "INVALID_REQUEST")
    error(client.post(ROUTE, content=b"--x\r\nContent-", headers={
        "Content-Type": "multipart/form-data; boundary=x",
    }), 422, "INVALID_REQUEST")


def test_fastapi_validation_errors_also_use_the_public_shape():
    api = build_api(Settings())

    @api.get("/test-only")
    def validation_probe(count: int):
        return {"count": count}

    response = TestClient(api).get("/test-only?count=private-value")
    assert response.status_code == 422 and set(response.json()) == FIELDS
    assert "private-value" not in response.text
    assert response.json()["message"].startswith("[INVALID_REQUEST]")


def test_excludes_video_above_30_seconds_and_accepts_the_boundary(tmp_path, temp_files):
    client = TestClient(create_app(Settings()))
    short_enough = mp4(tmp_path / "30-seconds.mp4", frame_count=900)
    too_long = mp4(tmp_path / "too-long.mp4", frame_count=901)
    error(post(client, short_enough), 503, "MODEL_UNAVAILABLE")
    error(post(client, too_long), 422, "VIDEO_TOO_LONG")


@pytest.mark.parametrize("repetitions", [None, 0])
def test_injected_engine_receives_unchanged_temp_and_serializes_null_or_zero(video, temp_files, repetitions):
    paths = []

    def engine(video_path):
        path = Path(video_path)
        paths.append(path)
        assert path.parent.parent == temp_files and path.name != "treino.MP4"
        assert path.read_bytes() == video
        return AnalysisResult(status="success", exercise="squats", repetitions=repetitions, message="Teste de composição.")

    client = TestClient(create_app(Settings(), ready_engine=engine))
    assert client.get("/api/v1/health").json()["engine_available"] is True
    response = post(client, video)
    assert response.status_code == 200 and response.headers[HEADER] == "real"
    body = response.json()
    assert set(body) == FIELDS and body["repetitions"] == repetitions and body["confidence"] is None
    assert len(paths) == 1 and not paths[0].exists()


def test_internal_failure_cleans_temp_and_sanitizes_response_with_cors(video, temp_files):
    paths = []

    def fail(video_path):
        paths.append(Path(video_path))
        raise RuntimeError(f"internal, do not expose {video_path}")

    client = TestClient(create_app(Settings(), ready_engine=fail))
    response = post(client, video, origin=LOCAL_ORIGINS[0])
    error(response, 500, "INTERNAL_ERROR")
    assert response.headers["Access-Control-Allow-Origin"] == LOCAL_ORIGINS[0]
    assert str(paths[0]) not in response.text and not paths[0].exists()


def test_engine_failure_status_is_preserved_without_demo(video, temp_files):
    def unavailable(_path):
        return AnalysisResult(status="error", message="[MODEL_UNAVAILABLE] Motor indisponível.")

    client = TestClient(create_app(Settings(), ready_engine=unavailable))
    error(post(client, video), 503, "MODEL_UNAVAILABLE")
    assert client.get("/api/v1/health").json()["engine_available"] is False


@pytest.mark.parametrize(("code", "status"), [
    ("UNSUPPORTED_FPS", 422),
    ("INSUFFICIENT_POSE", 422),
    ("NO_STRICT_MAJORITY", 422),
    ("POSE_FAILURE", 500),
])
def test_scientific_errors_keep_their_meaning(video, temp_files, code, status):
    def engine(_path):
        return AnalysisResult(status="error", message=f"[{code}] Diagnóstico da fachada de teste.")

    client = TestClient(create_app(Settings(), ready_engine=engine))
    error(post(client, video), status, code)
    assert client.get("/api/v1/health").json()["engine_available"] is True


def test_one_process_slot_rejects_second_request_and_health_stays_available(video, temp_files):
    started = Event()
    release = Event()

    def engine(_path):
        started.set()
        assert release.wait(timeout=10)
        return AnalysisResult(status="success", exercise="squats", message="Teste de concorrência.")

    with TestClient(create_app(Settings(), ready_engine=engine)) as client, ThreadPoolExecutor() as pool:
        first = pool.submit(post, client, video)
        try:
            assert started.wait(timeout=10)
            assert client.get("/api/v1/health").status_code == 200
            error(post(client, video), 503, "SERVICE_BUSY")
        finally:
            release.set()
        assert first.result(timeout=10).status_code == 200


def test_cancelled_request_keeps_slot_and_temp_until_worker_finishes(video, temp_files):
    import httpx2

    started = Event()
    release = Event()
    paths = []

    def engine(video_path):
        paths.append(Path(video_path))
        started.set()
        assert release.wait(timeout=10)
        assert paths[-1].read_bytes() == video
        return AnalysisResult(status="success", exercise="squats", message="Teste de cancelamento.")

    async def scenario():
        transport = httpx2.ASGITransport(app=create_app(Settings(), ready_engine=engine))
        async with httpx2.AsyncClient(transport=transport, base_url="http://test") as client:
            files = {"file": ("clip.mp4", video, "video/mp4")}
            first = asyncio.create_task(client.post(ROUTE, files=files))
            try:
                assert await asyncio.to_thread(started.wait, 10)
                first.cancel()
                error(await client.post(ROUTE, files=files), 503, "SERVICE_BUSY")
                assert paths[0].is_file()
            finally:
                release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(first, timeout=10)
            assert not paths[0].exists()
            assert (await client.post(ROUTE, files=files)).status_code == 200

    asyncio.run(scenario())


def test_cors_only_explicit_local_origins_and_exposes_mode():
    client = TestClient(create_app(Settings()))
    for origin in LOCAL_ORIGINS:
        simple = client.get("/api/v1/health", headers={"Origin": origin})
        assert simple.headers["Access-Control-Allow-Origin"] == origin
        assert simple.headers["Access-Control-Expose-Headers"] == HEADER
        assert "Access-Control-Allow-Credentials" not in simple.headers
        options = client.options(ROUTE, headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        })
        assert options.status_code == 200 and options.headers[HEADER] == "real"
    foreign = "https://example.com"
    assert "Access-Control-Allow-Origin" not in client.get("/api/v1/health", headers={"Origin": foreign}).headers
    options = client.options(ROUTE, headers={"Origin": foreign, "Access-Control-Request-Method": "POST"})
    assert options.status_code == 400 and options.headers[HEADER] == "real"
    assert "Access-Control-Allow-Origin" not in options.headers


@pytest.mark.parametrize("settings", [
    {"host": "0.0.0.0"}, {"cors_origins": ("*",)},
    {"cors_origins": ("http://192.168.1.20:5173/path",)},
    {"max_video_seconds": 31}, {"max_upload_bytes": 50 * 1024**2 + 1},
])
def test_refuses_open_binding_wildcards_and_limits_above_contract(settings):
    with pytest.raises(ValueError):
        Settings(**settings)


def test_local_lan_configuration_requires_specific_address_and_origin():
    settings = Settings(host="192.168.1.20", cors_origins=("http://192.168.1.20:5173",))
    assert settings.host == "192.168.1.20"
