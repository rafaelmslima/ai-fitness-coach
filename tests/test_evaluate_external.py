from io import BytesIO
from itertools import product
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from scripts import evaluate_external
from src.pipeline.contract import AnalysisResult


@pytest.fixture
def manifest(tmp_path):
    data = {"manifest_version": 1, "videos": []}
    for participant, exercise, take in product((1, 2), evaluate_external.EXERCISES, (1, 2)):
        name = f"ext{participant}-{exercise}-{take}.mp4"
        (tmp_path / name).write_bytes(b"fake mp4")
        row = {
            "file": name, "participant_id": f"ext-{participant}", "consent": True,
            "outside_mmfit": True, "single_person_full_body": True, "exercise": exercise,
            "human_repetitions": 2, "phone_model": f"Celular {participant}", "capture_fps": 30,
            "orientation": "portrait", "duration_seconds": 9.0,
        }
        if exercise == "bicep_curls":
            row["curl"] = {"mode": "bilateral", "left": 2, "right": 2} if take == 1 else {
                "mode": "alternating", "left": 1, "right": 1,
            }
        data["videos"].append(row)
    return data


def test_local_cli_writes_both_reports_and_keeps_all_videos_in_denominators(tmp_path, monkeypatch, manifest, capsys):
    def fake_engine(video_path: str):
        name = Path(video_path).name
        exercise = next(exercise for exercise in evaluate_external.EXERCISES if exercise in name)
        if name == "ext1-squats-1.mp4":
            result = AnalysisResult(status="success", exercise="squats", repetitions=0, message="Fake")
        elif name == "ext1-squats-2.mp4":
            result = AnalysisResult(status="success", exercise="bicep_curls", repetitions=2, message="Fake")
        elif name == "ext2-squats-1.mp4":
            result = AnalysisResult(status="success", exercise="squats", message="Fake",
                                    warnings=["[COUNTING_INCONCLUSIVE] Sem contagem"])
        elif name == "ext2-squats-2.mp4":
            result = AnalysisResult(status="error", message="[INSUFFICIENT_POSE] Fake")
        else:
            result = AnalysisResult(status="success", exercise=exercise, repetitions=2, message="Fake")
        return SimpleNamespace(result=result)

    from src.pipeline import real_analysis

    monkeypatch.setattr(real_analysis, "analyze_video_detailed", fake_engine)
    monkeypatch.setattr(evaluate_external, "ROOT", tmp_path)
    monkeypatch.setattr(evaluate_external, "measure_fps", lambda _: 29.97)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert evaluate_external.main(["--manifest", str(manifest_path), "--videos", str(tmp_path)]) == 0
    output = next((tmp_path / ".local/external_eval").iterdir())
    assert str(output) in capsys.readouterr().out
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    total = report["aggregates"]["total"]
    assert total == {
        "videos": 12, "classification_correct": 10, "classification_accuracy": 10 / 12,
        "classification_inconclusive": 1, "count_numeric": 10, "count_coverage": 10 / 12,
        "count_inconclusive_after_classification": 1, "count_comparable": 9, "count_exact": 8,
        "count_exact_rate": 8 / 9, "count_mae": 2 / 9,
    }
    assert report["aggregates"]["squats"]["count_mae"] == 2
    assert report["videos"][0]["measured_fps"] == 29.97
    assert report["videos"][0]["predicted_repetitions"] == 0
    assert all(row["processing_seconds"] >= 0 for row in report["videos"])
    rendered = (output / "report.md").read_text(encoding="utf-8")
    assert "10/12 (83.3%)" in rendered
    assert "[INSUFFICIENT_POSE]" in rendered
    assert "[COUNTING_INCONCLUSIVE]" in rendered


@pytest.mark.parametrize("count", [None, False, -1, "2"])
def test_refuses_incomplete_or_invalid_human_count(tmp_path, manifest, count):
    manifest["videos"][-1]["human_repetitions"] = count
    with pytest.raises(ValueError, match="human_repetitions"):
        evaluate_external.read_manifest(manifest, tmp_path)


def test_refuses_before_any_inference_if_reference_is_missing(tmp_path, monkeypatch, manifest, capsys):
    del manifest["videos"][-1]["human_repetitions"]
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")

    def unexpected(_):
        pytest.fail("O motor só pode rodar após validar todas as referências.")

    monkeypatch.setattr(evaluate_external, "api_analyzer", unexpected)
    with pytest.raises(SystemExit, match="2"):
        evaluate_external.main(["--manifest", str(path), "--videos", str(tmp_path), "--api", "http://localhost"])
    assert "human_repetitions" in capsys.readouterr().err


def test_refuses_missing_curl_reference_or_inconsistent_total(tmp_path, manifest):
    curl = next(row for row in manifest["videos"] if row["exercise"] == "bicep_curls")
    del curl["curl"]["left"]
    with pytest.raises(ValueError, match="contagens humanas dos dois braços"):
        evaluate_external.read_manifest(manifest, tmp_path)
    curl["curl"]["left"] = 1
    with pytest.raises(ValueError, match="total humano incompatível"):
        evaluate_external.read_manifest(manifest, tmp_path)


def test_refuses_collection_with_missing_pair(tmp_path, manifest):
    manifest["videos"].pop()
    with pytest.raises(ValueError, match="dois vídeos por pessoa e exercício"):
        evaluate_external.read_manifest(manifest, tmp_path)


@pytest.mark.parametrize(("field", "value", "message"), [
    ("outside_mmfit", False, "fora do MM-Fit"),
    ("consent", False, "consentimento"),
    ("participant_id", "EXEMPLO", "pseudônimo"),
    ("file", "../fora.mp4", "dentro da pasta"),
])
def test_refuses_unapproved_video(tmp_path, manifest, field, value, message):
    manifest["videos"][0][field] = value
    with pytest.raises(ValueError, match=message):
        evaluate_external.read_manifest(manifest, tmp_path)


@pytest.mark.parametrize("status", [200, 422])
def test_api_sends_mp4_and_handles_result_and_inconclusive(tmp_path, monkeypatch, status):
    path = tmp_path / "nome-local.mp4"
    path.write_bytes(b"fake mp4")
    payload = {
        "status": "success" if status == 200 else "error", "exercise": "squats" if status == 200 else None,
        "repetitions": 2 if status == 200 else None, "confidence": None,
        "duration_seconds": 9, "processed_frames": None, "warnings": [],
        "message": "Fake" if status == 200 else "[INSUFFICIENT_POSE] Fake",
    }

    def open_request(request, *, timeout):
        if isinstance(request, str):
            assert request == "http://api.local/api/v1/health" and timeout == 15
            return BytesIO(b'{"analysis_mode":"real","engine_available":true}')
        assert request.full_url == "http://api.local/api/v1/analyze" and timeout == 120
        assert request.get_method() == "POST"
        assert request.get_header("Content-type").startswith("multipart/form-data; boundary=")
        assert b'name="file"; filename="video.mp4"' in request.data
        assert path.read_bytes() in request.data
        headers = {"X-Analysis-Mode": "real"}
        response = BytesIO(json.dumps(payload).encode())
        if status == 422:
            raise HTTPError(request.full_url, 422, "Inconclusivo", headers, response)
        response.headers = headers
        response.status = 200
        return response

    monkeypatch.setattr(evaluate_external, "build_opener", lambda _: SimpleNamespace(open=open_request))
    result, http_status = evaluate_external.api_analyzer("http://api.local/")(path)
    assert http_status == status
    assert result.status == payload["status"]
    assert result.duration_seconds == 9.0


def test_api_refuses_demo_before_upload(monkeypatch):
    def open_request(request, *, timeout):
        assert isinstance(request, str) and request.endswith("/health")
        return BytesIO(b'{"analysis_mode":"demo","engine_available":false}')

    monkeypatch.setattr(evaluate_external, "build_opener", lambda _: SimpleNamespace(open=open_request))
    with pytest.raises(ValueError, match="modo real"):
        evaluate_external.api_analyzer("http://api.local/api/v1")


def test_measures_fps_from_video_pts(tmp_path):
    import cv2
    import numpy as np

    path = tmp_path / "sintetico.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 24.0, (64, 64))
    assert writer.isOpened()
    try:
        for _ in range(24):
            writer.write(np.zeros((64, 64, 3), dtype=np.uint8))
    finally:
        writer.release()
    assert evaluate_external.measure_fps(path) == pytest.approx(24.0)
