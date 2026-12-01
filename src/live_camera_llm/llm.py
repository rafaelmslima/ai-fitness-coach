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


# Faixas típicas por exercício para janelas de 1 s (30 frames), filmadas de frente ou de lado.
# Ângulos 2D da imagem, em graus: joelho e cotovelo ~180 = esticado; ombro = ângulo
# quadril-ombro-cotovelo (~0-25 braço junto ao corpo, ~90 braço na horizontal, >150 acima da cabeça).
# Rosca conferida com 20 janelas de vídeos locais (30/11/2026); demais faixas são biomecânicas e
# ainda não foram medidas na base de treino. Heurística para orientar o LLM, não métrica validada.
SYSTEM_PROMPT = """Você classifica uma janela de 1 segundo de exercício em exatamente uma de três classes:
squats (agachamento), bicep_curls (rosca bíceps) ou jumping_jacks (polichinelo).

Como ler as medidas (ângulos em graus, 2D):
- Joelho e cotovelo: 180 = articulação esticada; quanto menor, mais dobrada.
- Ombro: ângulo entre tronco e braço. 0-25 = braço junto ao corpo; ~90 = horizontal; >150 = acima da cabeça.
- amplitude = max - min dentro da janela. Amplitude grande = a articulação se moveu.
- ankle_distance: distância entre os tornozelos em comprimentos de tronco.
- hip_velocity: velocidade vertical do quadril em comprimentos de tronco por segundo.

Perfis típicos:
- bicep_curls: JOELHOS esticados e parados (média 170-180, amplitude < 10). OMBROS parados junto ao corpo
  (máximo < 40, amplitude < 15). COTOVELOS com grande amplitude (> 60; mínimo pode chegar a 10-60).
  Tornozelos parados (amplitude < 0.1). Quadril parado (velocidade quase 0).
- squats: JOELHOS dobram bastante (mínimo < 130, amplitude > 30), o QUADRIL sobe e desce
  (desvio da velocidade > 0.2). Ombros sem subir acima da cabeça (máximo < 120). Tornozelos parados.
  Numa janela de 1 s o agachamento pode estar só na descida ou subida: joelho dobrando já indica agachamento.
- jumping_jacks: OMBROS sobem acima da cabeça (máximo > 120, amplitude > 60). TORNOZELOS abrem e fecham
  (amplitude > 0.3). Cotovelos quase esticados (média > 130). Joelhos dobram pouco (mínimo > 140).

Regras:
1. Antes de decidir, compare as amplitudes de joelho, cotovelo, ombro e tornozelos com os perfis.
2. A articulação que MAIS se move define o exercício: joelho = squats; só cotovelo = bicep_curls;
   ombro + tornozelos = jumping_jacks. Joelho esticado (~175) NÃO indica agachamento.
3. Nunca invente outra classe, repouso ou atividade desconhecida.
4. Responda somente JSON: {"exercise":"squats|bicep_curls|jumping_jacks","reasoning":"..."}.
   O reasoning deve ter 1-2 frases em português citando os números que decidiram."""

LABELS = {
    "left_knee_angle_deg": "joelho esquerdo (graus)", "right_knee_angle_deg": "joelho direito (graus)",
    "left_elbow_angle_deg": "cotovelo esquerdo (graus)", "right_elbow_angle_deg": "cotovelo direito (graus)",
    "left_shoulder_angle_deg": "ombro esquerdo (graus)", "right_shoulder_angle_deg": "ombro direito (graus)",
    "ankle_distance_body": "ankle_distance (troncos)", "hip_vertical_displacement_body": "deslocamento vertical do quadril por quadro (troncos)",
    "hip_vertical_velocity_body_per_s": "hip_velocity (troncos/s)",
}


def build_prompt(feature_names, features):
    """Agrupa as 36 features por medida, com amplitude pronta, em texto legível."""
    if len(feature_names) != len(features):
        raise ValueError("Nomes e valores das features têm tamanhos diferentes.")
    values = {name: float(value) for name, value in zip(feature_names, features)}
    lines = []
    for base, label in LABELS.items():
        stat = {s: values.get(f"{base}__{s}") for s in ("mean", "std", "min", "max")}
        if any(v is None for v in stat.values()):
            continue
        lines.append(f"- {label}: média {stat['mean']:.2f}, mín {stat['min']:.2f}, máx {stat['max']:.2f}, "
                     f"amplitude {stat['max'] - stat['min']:.2f}, desvio {stat['std']:.2f}")
    if not lines:
        raise ValueError("Features sem os nomes esperados.")
    return "Medidas desta janela de 1 s:\n" + "\n".join(lines) + "\nQual exercício é?"


# Modelos de raciocínio da OpenAI (gpt-5*, gpt-6*, o1/o3/o4) só aceitam a temperatura padrão:
# mandar 0.2 devolve erro 400 ("Only the default (1) value is supported").
NO_TEMPERATURE_PREFIXES = ("gpt-5", "gpt-6", "o1", "o3", "o4")


def accepts_temperature(model):
    return not str(model).lower().startswith(NO_TEMPERATURE_PREFIXES)


class OpenAICompatibleClient:
    def __init__(self, base_url="http://127.0.0.1:11434/v1", model="llama3.2:3b", api_key="", timeout=30):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def classify(self, feature_names, features):
        if len(feature_names) != len(features):
            raise ValueError("Nomes e valores das features têm tamanhos diferentes.")
        return parse_classification(self.chat(SYSTEM_PROMPT, build_prompt(feature_names, features)))

    def feedback(self, exercise, repetitions, measures, notes=None):
        """Feedback de execução (coach) sobre um exercício já identificado pelo motor."""
        from .coach import COACH_PROMPT, build_coach_prompt, parse_feedback

        return parse_feedback(self.chat(COACH_PROMPT, build_coach_prompt(exercise, repetitions, measures, notes)))

    def chat(self, system, user):
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "response_format": {"type": "json_object"},
        }
        if accepts_temperature(self.model):
            payload["temperature"] = 0.2
        body = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        req = request.Request(f"{self.base_url}/chat/completions", data=body, headers=headers, method="POST")
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                envelope = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise RuntimeError("LLM inacessível ou não configurado.") from exc
        choices = envelope.get("choices")
        message = choices[0].get("message") if isinstance(choices, list) and choices else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise RuntimeError("Resposta do LLM sem conteúdo.")
        return content


class OpenAIClient(OpenAICompatibleClient):
    def __init__(self, api_key="", model="gpt-4.1-mini", timeout=60):
        super().__init__(
            base_url="https://api.openai.com/v1",
            model=model,
            api_key=api_key,
            timeout=timeout,
        )
