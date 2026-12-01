import json

from pathlib import Path

import numpy as np

from src.live_camera_llm.llm import OpenAIClient, OpenAICompatibleClient, parse_classification
from src.live_camera_llm.live import LiveFeatureBuffer


def test_parse_valid_live_classification():
    result = parse_classification(json.dumps({"exercise": "squats", "reasoning": "ângulos compatíveis"}))
    assert result.exercise == "squats"
    assert result.reasoning == "ângulos compatíveis"


def test_reject_unknown_live_classification():
    try:
        parse_classification('{"exercise":"unknown","reasoning":"teste"}')
    except ValueError:
        return
    raise AssertionError("Classe desconhecida deveria ser rejeitada")


def test_reject_malformed_live_classification():
    try:
        parse_classification('{not json}')
    except ValueError:
        return
    raise AssertionError("JSON malformado deveria ser rejeitado")


def test_openai_compatible_client_defaults_to_local_v1():
    client = OpenAICompatibleClient()
    assert client.base_url == "http://127.0.0.1:11434/v1"
    assert client.api_key == ""


def test_openai_client_has_cloud_defaults():
    client = OpenAIClient(api_key="YOUR_OPENAI_API_KEY")
    assert client.base_url == "https://api.openai.com/v1"
    assert client.model == "gpt-4.1-mini"


def test_env_example_uses_placeholder_not_secret():
    example = Path("src/live_camera_llm/.env.example").read_text(encoding="utf-8")
    assert "OPENAI_API_KEY=YOUR_OPENAI_API_KEY" in example
    assert "sk-proj-" not in example


def test_live_feature_buffer_requires_one_complete_window():
    buffer = LiveFeatureBuffer()
    assert not buffer.is_ready()
    for _ in range(29):
        buffer.add(np.zeros((16, 16, 3), dtype=np.uint8))
    assert not buffer.is_ready()
    buffer.add(np.zeros((16, 16, 3), dtype=np.uint8))
    assert buffer.is_ready()


def test_prompt_groups_features_with_amplitude_and_reference_profiles():
    from src.features.extraction import AGGREGATIONS, FEATURE_NAMES
    from src.live_camera_llm.llm import SYSTEM_PROMPT, build_prompt

    names = [f"{name}__{stat}" for name in FEATURE_NAMES for stat in AGGREGATIONS]
    values = [{"mean": 120.0, "std": 40.0, "min": 30.0, "max": 175.0}[n.split("__")[1]] for n in names]
    prompt = build_prompt(names, values)
    assert prompt.count("\n- ") == 9 and "amplitude 145.00" in prompt and "joelho esquerdo" in prompt
    assert all(name in SYSTEM_PROMPT for name in ("squats", "bicep_curls", "jumping_jacks"))
    try:
        build_prompt(["x"], [1.0])
    except ValueError:
        return
    raise AssertionError("Features desconhecidas deveriam ser rejeitadas")


def test_coach_prompt_and_feedback_parsing():
    from src.live_camera_llm.coach import COACH_PROMPT, build_coach_prompt, parse_feedback

    prompt = build_coach_prompt("squats", None, {"joelho esquerdo (graus)": {"p5": 95.0, "p95": 175.0}})
    assert "squats" in prompt and "não contadas" in prompt and "p5 95.00" in prompt
    assert "NÃO" in COACH_PROMPT and "risk" in COACH_PROMPT
    ok = parse_feedback(json.dumps({"summary": "Bom.", "points": [{"level": "ok", "title": "Fundo", "detail": "Desceu bem."}]}))
    assert ok.points[0].level == "ok"
    for bad in ('{"summary":"x","points":[]}', '{"summary":"x","points":[{"level":"perigo","title":"a","detail":"b"}]}', "{}"):
        try:
            parse_feedback(bad)
        except ValueError:
            continue
        raise AssertionError(f"Feedback inválido aceito: {bad}")


def test_reasoning_models_are_called_without_temperature():
    from src.live_camera_llm.llm import accepts_temperature

    assert accepts_temperature("gpt-4.1-mini") and accepts_temperature("llama3.2:3b")
    for model in ("gpt-5", "gpt-5.4-mini", "gpt-6.2-sol", "o3"):
        assert not accepts_temperature(model)
