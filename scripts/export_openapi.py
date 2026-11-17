"""Exporta o contrato planejado; não cria servidor nem executa análise de vídeo."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pydantic.json_schema import models_json_schema
from src.api.contracts import AnalysisResponse, ExercisesResponse, HealthResponse


def build_openapi() -> dict:
    _, definitions = models_json_schema(
        [(model, "validation") for model in (AnalysisResponse, HealthResponse, ExercisesResponse)],
        ref_template="#/components/schemas/{model}",
    )
    schemas = definitions["$defs"]
    schemas["AnalysisResponse"]["allOf"] = [
        {"if": {"properties": {"status": {"const": "success"}}},
         "then": {"properties": {"exercise": {"enum": ["squats", "bicep_curls", "jumping_jacks"]}}}},
        {"if": {"properties": {"status": {"const": "error"}}},
         "then": {"properties": {key: {"type": "null"} for key in ("exercise", "repetitions", "confidence")}}},
    ]
    mode_header = {"description": "Obrigatório em toda resposta; demo exige banner DEMONSTRAÇÃO.",
                   "schema": {"type": "string", "enum": ["real", "demo"]}}
    def response(description, model):
        return {"description": description, "headers": {"X-Analysis-Mode": mode_header},
                "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{model}"}}}}
    analyze_responses = {"200": response("Classe disponível; contagem pode ser null com aviso.", "AnalysisResponse")}
    for code, text in {400: "EMPTY_UPLOAD", 413: "FILE_TOO_LARGE", 415: "UNSUPPORTED_FORMAT",
                       422: "INVALID_REQUEST / INVALID_VIDEO / VIDEO_TOO_LONG / INSUFFICIENT_POSE",
                       500: "INTERNAL_ERROR", 503: "BACKEND_NOT_READY / MODEL_UNAVAILABLE"}.items():
        analyze_responses[str(code)] = response(text, "AnalysisResponse")
    examples = {}
    for scenario in ("success", "error", "low_quality"):
        examples[scenario] = {"summary": f"DEMONSTRAÇÃO: {scenario}",
                              "value": json.loads((ROOT / f"docs/examples/analysis_{scenario}.json").read_text(encoding="utf-8"))}
    analyze_responses["200"]["content"]["application/json"]["examples"] = {
        name: value for name, value in examples.items() if name != "error"}
    analyze_responses["422"]["content"]["application/json"]["examples"] = {"error": examples["error"]}
    return {
        "openapi": "3.1.0",
        "info": {"title": "AI Fitness Coach — contrato planejado", "version": "2.0.0",
                 "description": "Especificação v1 da futura API. Rotas não implementadas nesta preparação (RA-07/RA-08)."},
        "servers": [{"url": "http://127.0.0.1:8000"}],
        "paths": {
            "/api/v1/health": {"get": {"operationId": "getHealth", "tags": ["system"],
                "responses": {"200": response("API viva; engine_available distingue o motor.", "HealthResponse")}}},
            "/api/v1/exercises": {"get": {"operationId": "listExercises", "tags": ["analysis"],
                "responses": {"200": response("Exercícios suportados pelo contrato.", "ExercisesResponse")}}},
            "/api/v1/analyze": {"post": {"operationId": "analyzeVideo", "tags": ["analysis"],
                "description": "Upload síncrono: um MP4, até 50 MiB e 30 s. Validação/cleanup serão implementados em RA-07/08.",
                "requestBody": {"required": True, "content": {"multipart/form-data": {
                    "schema": {"type": "object", "required": ["file"], "additionalProperties": False,
                               "properties": {"file": {"type": "string", "format": "binary"}}},
                    "encoding": {"file": {"contentType": "video/mp4"}}}}},
                "responses": analyze_responses}},
        },
        "components": {"schemas": schemas},
    }


if __name__ == "__main__":
    destination = ROOT / "docs/openapi.json"
    destination.write_text(json.dumps(build_openapi(), ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("docs/openapi.json atualizado; nenhum endpoint foi implementado.")
