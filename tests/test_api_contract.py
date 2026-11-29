"""Contratos REST sem servidor ou dependência do motor científico."""

from dataclasses import asdict
import json
from pathlib import Path

import pytest

pytest.importorskip("pydantic", reason="Instale requirements-api.txt no ambiente isolado de contratos REST.")
pytest.importorskip("fastapi", reason="A exportação do OpenAPI usa a aplicação FastAPI.")
from pydantic import ValidationError
from src.api.contracts import AnalysisResponse, HealthResponse
from src.pipeline import analyze_video
from src.pipeline.demo import analyze_video_demo
from scripts.export_openapi import build_openapi

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("scenario", ["success", "error", "low_quality"])
def test_python_demo_json_and_rest_are_equivalent(scenario):
    result = analyze_video_demo("not-read.mp4", scenario=scenario)
    wire = AnalysisResponse.from_result(result).model_dump(mode="json")
    assert wire == asdict(result)
    assert wire == json.loads((ROOT / f"docs/examples/analysis_{scenario}.json").read_text(encoding="utf-8"))


def test_python_invalid_input_remains_an_error_without_fake_metrics(tmp_path):
    wire = AnalysisResponse.from_result(analyze_video(str(tmp_path / "missing.mp4")))
    assert wire.status == "error"
    assert wire.exercise is wire.confidence is wire.repetitions is None
    assert wire.message.startswith("[INVALID_VIDEO]")


@pytest.mark.parametrize("changes", [{"confidence": float("nan")}, {"repetitions": True},
    {"status": "success", "exercise": None}, {"status": "error", "exercise": "squats"},
    {"message": " "}, {"processed_frames": -1}, {"warnings": [""]}, {"unexpected": 1}])
def test_rest_rejects_invalid_payloads(changes):
    values = asdict(analyze_video_demo("x.mp4"))
    with pytest.raises(ValidationError):
        AnalysisResponse.model_validate(values | changes)


def test_all_eight_fields_are_required_and_health_does_not_imply_engine_readiness():
    values = asdict(analyze_video_demo("x.mp4"))
    del values["confidence"]
    with pytest.raises(ValidationError):
        AnalysisResponse.model_validate(values)
    health = HealthResponse(status="ok", api_version="v1", analysis_mode="real", engine_available=False)
    assert health.engine_available is False


def test_openapi_export_has_no_drift_and_explicit_upload_and_errors():
    spec = json.loads((ROOT / "docs/openapi.json").read_text(encoding="utf-8"))
    assert spec == build_openapi()
    post = spec["paths"]["/api/v1/analyze"]["post"]
    multipart = post["requestBody"]["content"]["multipart/form-data"]
    types = multipart["encoding"]["file"]["contentType"]
    assert {mime.strip() for mime in types.split(",")} == {
        "video/mp4", "video/quicktime", "application/octet-stream",
    }
    assert set(post["responses"]) == {"200", "400", "413", "415", "422", "500", "503"}


def test_openapi_is_valid_when_validator_is_installed():
    validator = pytest.importorskip("openapi_spec_validator")
    validator.validate(build_openapi())
