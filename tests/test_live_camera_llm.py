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
    assert client.model == "gpt-4o-mini"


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
