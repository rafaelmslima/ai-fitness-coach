"""Prompt e validação do feedback de execução ("coach") feito pelo LLM.

O exercício e as repetições vêm do motor (Random Forest + contador). O LLM só recebe um resumo
numérico dos ângulos do vídeo inteiro e devolve pontos de atenção. Critérios abaixo são
heurísticas biomecânicas para ângulos 2D da imagem, não métricas validadas nem orientação médica.
"""

from dataclasses import dataclass
import json

LEVELS = ("ok", "attention", "risk")
EXERCISE_NAMES = {"squats": "agachamento", "bicep_curls": "rosca bíceps", "jumping_jacks": "polichinelo"}

COACH_PROMPT = """Você é um treinador que dá feedback curto sobre a EXECUÇÃO de um exercício, a partir de
ângulos medidos no vídeo. O exercício e as repetições já foram identificados por outro sistema: NÃO
repita a classificação nem explique por que é aquele exercício. Avalie se o movimento foi bem feito.

Como ler as medidas (ângulos 2D da imagem, em graus; p5/p95 = extremos típicos do vídeo):
- Joelho e cotovelo: 180 = esticado; quanto menor, mais dobrado.
- Ombro: ângulo tronco-braço. 0-25 = braço junto ao corpo; ~90 = horizontal; >150 = acima da cabeça.
- Tronco × coxa: ângulo ombro-quadril-joelho. ~175 = em pé e reto; diminui quando o tronco inclina
  para frente; a amplitude mostra quanto o tronco balançou em relação às pernas.
- Velocidade do quadril em comprimentos de tronco por segundo (negativo = descendo). Só no agachamento.

Critérios por exercício. Comente SÓ as articulações listadas para o exercício informado:
bicep_curls (rosca):
- Extensão no fim da descida: cotovelo p95 >= 150 ok; 130-150 amplitude parcial; < 130 não estica o braço.
- Contração no topo: cotovelo p5 <= 60 ok; 60-90 parcial; > 90 sobe pouco.
- Cotovelo parado junto ao corpo: ombro p95 <= 30 ok; 30-45 o cotovelo vai para frente (ombro ajudando);
  > 45 balanço do braço, pode sobrecarregar o ombro.
- Tronco parado: amplitude de tronco × coxa <= 8 ok; 8-15 leve balanço; > 15 balanço do tronco para
  "roubar" o movimento, o que pode sobrecarregar a lombar.
- Lados: diferença de amplitude entre cotovelos > 30 indica um braço trabalhando menos.
squats (agachamento):
- Profundidade: joelho p5 <= 100 boa; 100-130 parcial; > 130 raso. < 60 é muito profundo: só ok com controle.
- Simetria: diferença entre joelho esquerdo e direito no p5 > 15 indica peso mais em um lado.
- Controle: velocidade do quadril p5 < -1.5 indica descida rápida demais, com mais impacto nos joelhos.
- Quadril que quase não varia com joelho dobrando pouco = agachamento curto.
jumping_jacks (polichinelo):
- Braços: ombro p95 >= 150 sobe os braços por completo; 120-150 parcial; < 120 curto.
- Aterrissagem: joelho p5 entre 150 e 172 = joelhos levemente flexionados, amortecendo (bom);
  joelho p5 > 172 = aterrissando de joelho travado, mais impacto nas articulações.
- Pernas: amplitude da distância entre tornozelos < 0.3 indica que as pernas abrem pouco.

Regras:
1. Use 2 a 4 pontos. Comece pelo mais importante. Inclua ao menos um ponto positivo se houver.
2. level: "ok" (bom), "attention" (dá para melhorar) ou "risk" (pode sobrecarregar articulação/ligamento).
   O level segue a faixa do critério: valor na faixa boa = "ok" (mesmo que dê para elogiar ou não);
   "attention" só se o valor estiver fora da faixa boa; "risk" só quando o critério indicar sobrecarga.
   O texto do detail deve concordar com o level.
3. Fale com a pessoa ("você"), em português simples. Cite no máximo um número por ponto, arredondado.
4. Dê uma dica prática em cada ponto que não for "ok".
5. Se uma medida estiver ausente ou incoerente (câmera de lado escondendo um braço, por exemplo),
   não invente: ignore ou diga que não deu para avaliar.
6. Não faça diagnóstico médico.
Responda somente JSON:
{"summary":"1 frase geral","points":[{"level":"ok|attention|risk","title":"até 6 palavras","detail":"1-2 frases"}]}"""


@dataclass(frozen=True)
class FeedbackPoint:
    level: str
    title: str
    detail: str


@dataclass(frozen=True)
class Feedback:
    summary: str
    points: tuple[FeedbackPoint, ...]


def build_coach_prompt(exercise: str, repetitions: int | None, measures: dict[str, dict[str, float]],
                       notes: list[str] | None = None) -> str:
    if exercise not in EXERCISE_NAMES:
        raise ValueError("Exercício desconhecido para o feedback.")
    if not measures:
        raise ValueError("Sem medidas para o feedback.")
    reps = "não contadas" if repetitions is None else str(repetitions)
    lines = [f"Exercício: {exercise} ({EXERCISE_NAMES[exercise]}). Repetições: {reps}.", "Medidas do vídeo:"]
    for label, stats in measures.items():
        lines.append(f"- {label}: " + ", ".join(f"{key} {value:.2f}" for key, value in stats.items()))
    if notes:
        lines.append("Observações do contador: " + " ".join(notes))
    return "\n".join(lines)


def parse_feedback(payload: str) -> Feedback:
    try:
        value = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ValueError("LLM não retornou JSON válido.") from exc
    if not isinstance(value, dict) or not isinstance(value.get("summary"), str) or not value["summary"].strip():
        raise ValueError("Feedback do LLM sem resumo.")
    raw = value.get("points")
    if not isinstance(raw, list) or not 1 <= len(raw) <= 5:
        raise ValueError("Feedback do LLM sem pontos válidos.")
    points = []
    for item in raw:
        if (not isinstance(item, dict) or item.get("level") not in LEVELS
                or not all(isinstance(item.get(k), str) and item[k].strip() for k in ("title", "detail"))):
            raise ValueError("Ponto de feedback inválido.")
        points.append(FeedbackPoint(item["level"], item["title"].strip(), item["detail"].strip()))
    return Feedback(value["summary"].strip(), tuple(points))
