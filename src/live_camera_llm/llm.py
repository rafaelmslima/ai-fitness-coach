"""Cliente HTTP provider-neutral para uma API local compatível com OpenAI."""

import json
from dataclasses import dataclass
from urllib import request


CLASSES = ("squats", "bicep_curls", "jumping_jacks")


@dataclass(frozen=True)
class LLMClassification:
    exercise: str
    reasoning: str


def parse_classification(payload: str) -> LLMClassification:
    try:
        value = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ValueError("LLM não retornou JSON válido.") from exc
    if not isinstance(value, dict):
        raise ValueError("Resposta do LLM deve ser um objeto JSON.")
    exercise = value.get("exercise")
    reasoning = value.get("reasoning")
    if exercise not in CLASSES:
        raise ValueError("O LLM retornou uma classe desconhecida.")
    if not isinstance(reasoning, str) or not reasoning.strip():
        raise ValueError("O LLM não explicou a classificação.")
    return LLMClassification(exercise=exercise, reasoning=reasoning.strip())


class OpenAICompatibleClient:
    def __init__(self, base_url="http://127.0.0.1:11434/v1", model="llama3.2:3b", api_key="", timeout=30):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def classify(self, feature_names, features):
        if len(feature_names) != len(features):
            raise ValueError("Nomes e valores das features têm tamanhos diferentes.")
        compact = {name: float(value) for name, value in zip(feature_names, features)}
        prompt = (
            "Analise estas features biomecânicas de uma janela de 30 frames. "
            "Responda somente JSON no formato {\"exercise\":\"squats|bicep_curls|jumping_jacks\","
            "\"reasoning\":\"explicação curta\"}. "
            "Não invente atividade, repouso ou uma classe desconhecida. "
            "Escolha uma das três classes somente a partir dos dados fornecidos: "
            f"{json.dumps(compact, ensure_ascii=False)}"
        )
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers['Authorization'] = 'Bearer ' + self.api_key
        req = request.Request(
            f"{self.base_url}/chat/completions",
            data=body,
            headers=headers,
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                envelope = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise RuntimeError("LLM local inacessível ou não configurado.") from exc
        choices = envelope.get("choices")
        message = choices[0].get("message") if isinstance(choices, list) and choices else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise RuntimeError("Resposta do LLM local sem conteúdo.")
        return parse_classification(content)


class OpenAIClient(OpenAICompatibleClient):
    def __init__(self, api_key="", model="gpt-4o-mini", timeout=30):
        super().__init__(
            base_url="https://api.openai.com/v1",
            model=model,
            api_key=api_key,
            timeout=timeout,
        )
