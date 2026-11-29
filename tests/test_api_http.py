"""Regressões HTTP com MP4s pequenos e verificações reais opt-in."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields
import hashlib
import json
import os
from pathlib import Path
from shutil import copyfile, which
import subprocess
import tempfile
from threading import Event

import cv2
import numpy as np
import pytest

pytest.importorskip("fastapi", reason="Instale requirements-api-dev.txt.")
pytest.importorskip("httpx2", reason="Instale requirements-api-dev.txt.")
from fastapi.testclient import TestClient

from src.api import analysis_logging, main as api_main
from src.api.main import build_api, create_app
from src.api.settings import LOCAL_ORIGINS, Settings
from src.api.uploads import MULTIPART_OVERHEAD_BYTES
from src.pipeline.contract import AnalysisResult

ROUTE = "/api/v1/analyze"
HEADER = "X-Analysis-Mode"
FIELDS = {field.name for field in fields(AnalysisResult)}


def mp4(path: Path, *, frame_count: int = 30, fps: int = 30, solid_black: bool = False) -> bytes:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (96, 64))
    try:
        assert writer.isOpened()
        for index in range(frame_count):
            writer.write(np.full((64, 96, 3), 0 if solid_black else index % 256, dtype=np.uint8))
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

    def analyze(path, *, temporal_mode, on_diagnostics):
        events.append(Path(path))
        assert temporal_mode == "grid30"
        assert callable(on_diagnostics)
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


@pytest.fixture
def real_reference_clip():
    clip = os.environ.get("RA08_W12_REFERENCE_CLIP")
    if clip is None:
        pytest.skip("Requer o recorte local autorizado de w12 e o bundle científico.")
    data = Path(clip).read_bytes()
    assert hashlib.sha256(data).hexdigest() == "86774536a06ddd83390a374a0520497f8954b482a1049495dd9e000eac7ce75c"
    return data


def test_local_reference_clip_runs_real_pipeline(temp_files, real_reference_clip, tmp_path, monkeypatch, caplog):
    log_path = tmp_path / "log" / "analyses.jsonl"
    monkeypatch.setattr(analysis_logging, "LOG_PATH", log_path)
    caplog.set_level("INFO", logger=api_main.logger.name)
    with TestClient(create_app(Settings())) as client:
        assert client.get("/api/v1/health").json()["engine_available"] is True
        spec = client.get("/openapi.json").json()
        response = post(client, real_reference_clip)
    assert response.status_code == 200 and response.headers[HEADER] == "real"
    body = response.json()
    assert set(body) == FIELDS
    assert (body["exercise"], body["repetitions"], body["processed_frames"]) == ("squats", 2, 120)
    assert body["confidence"] is None and body["duration_seconds"] == 4
    assert len(body["warnings"]) <= 3
    assert all(w.startswith(("[TIP_", "[INFO_")) for w in body["warnings"])
    line, = log_path.read_text(encoding="utf-8").splitlines()
    logged = json.loads(line)
    assert logged["counting"]["repetitions"] == 2
    assert logged["windows"]["votes"]["squats"] > 0 and logged["windows"]["agreement"] > 0
    assert logged["input"]["measured_fps"] == pytest.approx(30)
    assert any(w.startswith("[COUNTING_PRELIMINARY]") for w in logged["technical_warnings"])
    assert "landmarks" not in line and "treino" not in line
    assert any(record.getMessage() == line for record in caplog.records)
    assert_wire_contract(spec, [response])


def test_local_real_pipeline_reports_no_pose(tmp_path, temp_files, real_reference_clip):
    black = mp4(tmp_path / "black.mp4", frame_count=60, solid_black=True)
    with TestClient(create_app(Settings())) as client:
        assert client.get("/api/v1/health").json()["engine_available"] is True
        response = post(client, black)
        spec = client.get("/openapi.json").json()
    body = error(response, 422, "INSUFFICIENT_POSE")
    assert body["processed_frames"] == 60 and body["duration_seconds"] == 2
    assert_wire_contract(spec, [response])


@pytest.mark.parametrize("problem", ["missing_bundle", "schema_hash_mismatch"])
def test_real_startup_rejects_unavailable_assets(video, temp_files, tmp_path, monkeypatch, problem):
    pytest.importorskip("mediapipe", reason="Requer dependências científicas para testar o carregador real.")
    pytest.importorskip("sklearn")
    from src.models import video_engine

    source = video_engine.DEFAULT_MODEL
    broken = tmp_path / "bundle"
    if problem == "schema_hash_mismatch":
        names = ("artifact_receipt.json", "feature_schema.json", "random_forest.joblib")
        if not all((source / name).is_file() for name in names):
            pytest.skip("Requer o bundle local para simular divergência somente em uma cópia.")
        # O controle garante que o erro vem da alteração deliberada na cópia.
        video_engine.load_assets(source)
        broken.mkdir()
        for name in names:
            copyfile(source / name, broken / name)
        with (broken / "feature_schema.json").open("ab") as schema:
            schema.write(b"\n")
        with pytest.raises(ValueError, match="Integridade do bundle divergente"):
            video_engine.load_assets(broken)

    monkeypatch.setattr(video_engine, "DEFAULT_MODEL", broken)
    with TestClient(create_app(Settings())) as client:
        assert client.get("/api/v1/health").json()["engine_available"] is False
        response = post(client, video)
    body = error(response, 503, "MODEL_UNAVAILABLE")
    assert str(broken) not in body["message"]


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


def assert_wire_contract(spec, responses):
    from jsonschema import Draft202012Validator

    post_responses = spec["paths"][ROUTE]["post"]["responses"]
    payloads = []
    for response in responses:
        schema = post_responses[str(response.status_code)]["content"]["application/json"]["schema"]
        payload = response.json()
        Draft202012Validator({**schema, "components": spec["components"]}).validate(payload)
        payloads.append(payload)

    node = which("node")
    assert node is not None, "Use Node 24 para verificar o validador TypeScript."
    contract_path = Path(__file__).resolve().parents[1] / "frontend/src/types/api.ts"
    script = """
        import { readFileSync } from "node:fs";
        import assert from "node:assert/strict";
        const { isAnalysisResult } = await import(process.argv[1]);
        const payloads = JSON.parse(readFileSync(0, "utf8"));
        assert(payloads.every(isAnalysisResult));
    """
    check = subprocess.run(
        [node, "--input-type=module", "--experimental-strip-types", "-e", script, contract_path.as_uri()],
        input=json.dumps(payloads), capture_output=True, text=True, encoding="utf-8", timeout=15,
    )
    assert check.returncode == 0, check.stderr


def test_http_demo_and_unavailable_pass_openapi_and_typescript(video, temp_files):
    pytest.importorskip("jsonschema", reason="Instale requirements-api-dev.txt.")
    if which("node") is None:
        pytest.skip("Node 24 é necessário para executar o validador TypeScript.")
    real = TestClient(create_app(Settings()))
    demo = TestClient(create_app(Settings(mode="demo")))
    spec = real.get("/openapi.json").json()
    unavailable, simulated = post(real, video), post(demo, video)
    error(unavailable, 503, "MODEL_UNAVAILABLE")
    assert simulated.status_code == 200 and simulated.headers[HEADER] == "demo"
    assert_wire_contract(spec, [unavailable, simulated])


@pytest.mark.parametrize(("data", "name", "mime", "status", "code"), [
    (b"", "v.mp4", "video/mp4", 400, "EMPTY_UPLOAD"),
    (b"video", "v.avi", "video/mp4", 415, "UNSUPPORTED_FORMAT"),
    (b"video", "../v.mp4", "video/mp4", 415, "UNSUPPORTED_FORMAT"),
    (b"video", "v.mov", "image/jpeg", 415, "UNSUPPORTED_FORMAT"),
    (b"video", "../v.mov", "video/quicktime", 415, "UNSUPPORTED_FORMAT"),
    (b"not mp4", "v.mp4", "video/mp4", 415, "UNSUPPORTED_FORMAT"),
    (b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00isommp42", "v.mp4", "video/mp4", 422, "INVALID_VIDEO"),
])
def test_invalid_uploads_are_classified_before_readiness(data, name, mime, status, code, temp_files):
    error(post(TestClient(create_app(Settings())), data, name=name, mime=mime), status, code)


@pytest.mark.parametrize("brand", [b"qt  ", b"hvc1", b"hev1"])
def test_recognized_mov_brands_are_sent_to_the_decoder(brand, temp_files):
    header = b"\x00\x00\x00\x14ftyp" + brand + b"\x00\x00\x00\x00" + brand
    client = TestClient(create_app(Settings()))
    error(post(client, header, name="treino.mov", mime="video/quicktime"), 422, "INVALID_VIDEO")


@pytest.mark.parametrize(("fps", "pixels", "rotation"), [
    (30, "yuv420p", False),
    (30, "yuv420p10le", False),
    (30, "yuv420p", True),
    (60, "yuv420p", False),
    (240, "yuv420p", False),
])
def test_hevc_mov_is_decoded_and_reaches_engine_with_mov_suffix(fps, pixels, rotation, tmp_path, temp_files):
    ffmpeg = which("ffmpeg")
    if not ffmpeg:
        pytest.skip("Requer FFmpeg com libx265 para gerar o MOV sintético.")
    original = tmp_path / "original.mov"
    args = [ffmpeg, "-hide_banner", "-loglevel", "error"]
    subprocess.run([
        *args, "-f", "lavfi", "-i", f"testsrc2=s=320x240:r={fps}:d=1",
        "-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", pixels, "-tag:v", "hvc1",
        "-x265-params", "pools=2:frame-threads=1:log-level=error", str(original),
    ], check=True, timeout=60)
    if rotation:
        path = tmp_path / "rotated.mov"
        subprocess.run([*args, "-display_rotation", "90", "-i", str(original), "-c:v", "copy", str(path)],
                       check=True, timeout=30)
    else:
        path = original
    data = path.read_bytes()
    paths = []

    def inspect_engine_input(pathname):
        uploaded = Path(pathname)
        paths.append(uploaded)
        assert uploaded.suffix == ".mov"
        assert uploaded.read_bytes() == data
        capture = cv2.VideoCapture(pathname, cv2.CAP_FFMPEG)
        try:
            decoded, frame = capture.read()
            assert decoded
            assert frame.shape == ((320, 240, 3) if rotation else (240, 320, 3))
            assert capture.get(cv2.CAP_PROP_FPS) == pytest.approx(fps)
        finally:
            capture.release()
        return AnalysisResult(status="success", message="Processado.", exercise="squats")

    client = TestClient(create_app(Settings(), ready_engine=inspect_engine_input))
    response = post(client, data, name="treino.MOV", mime="video/quicktime")
    assert response.status_code == 200 and response.headers[HEADER] == "real", response.text
    assert set(response.json()) == FIELDS
    assert len(paths) == 1 and not paths[0].exists()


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


def test_disconnect_during_multipart_closes_partial_spool_and_releases_slot(video, temp_files, monkeypatch):
    import httpx2
    from starlette import formparsers

    staged = []
    make_spool = formparsers.SpooledTemporaryFile

    def track_spool(*args, **kwargs):
        spool = make_spool(*args, **kwargs)
        staged.append(spool)
        return spool

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", track_spool)
    monkeypatch.setattr(formparsers.MultiPartParser, "spool_max_size", 128)
    app = create_app(Settings(), ready_engine=lambda _path: AnalysisResult(
        status="success", exercise="squats", message="Teste do transporte.",
    ))
    first_chunk = (
        b'--boundary\r\nContent-Disposition: form-data; name="file"; filename="clip.mp4"\r\n'
        b'Content-Type: video/mp4\r\n\r\n' + video
    )

    async def simulate_disconnect(scope, _receive, send):
        messages = iter([
            {"type": "http.request", "body": first_chunk, "more_body": True},
            {"type": "http.disconnect"},
        ])

        async def receive():
            return next(messages)

        await app(scope, receive, send)

    async def scenario():
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=simulate_disconnect), base_url="http://test",
        ) as client:
            failure = await client.post(ROUTE, headers={"Content-Type": "multipart/form-data; boundary=boundary"})
        error(failure, 422, "INVALID_REQUEST")
        assert len(staged) == 1 and staged[0].closed
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url="http://test",
        ) as client:
            recovered = await client.post(ROUTE, files={"file": ("clip.mp4", video, "video/mp4")})
        assert recovered.status_code == 200

    asyncio.run(scenario())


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
    {"max_video_seconds": 31}, {"max_upload_bytes": 104_857_601},
])
def test_refuses_open_binding_wildcards_and_limits_above_contract(settings):
    with pytest.raises(ValueError):
        Settings(**settings)


def test_local_lan_configuration_requires_specific_address_and_origin():
    settings = Settings(host="192.168.1.20", cors_origins=("http://192.168.1.20:5173",))
    assert settings.host == "192.168.1.20"


def test_upload_limit_defaults_to_100_mib(monkeypatch):
    monkeypatch.delenv("MAX_UPLOAD_BYTES", raising=False)
    assert Settings.from_env().max_upload_bytes == 104_857_600
