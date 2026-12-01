# Contrato do Treino ao vivo (beta), `live/1`

Rota **experimental e aditiva**. O contrato REST v1 (`/api/v1/analyze`, oito campos)
não muda. O navegador envia quadros JPEG; o servidor roda o mesmo pipeline do upload
(MediaPipe Python, grade de 30 Hz, 36 features, Random Forest congelado, contador v2)
e o detector de repouso (`src/live/rest_detector.py`), que não é classe do RF.

## Conexão

`GET /api/v1/live`, upgrade para WebSocket, na mesma origem da interface.
No celular a página precisa de contexto seguro (HTTPS); veja `docs/demo.md`.

## Cliente → servidor

1. Texto, primeira mensagem: `{"type": "start", "protocol": "live/1", "facing": "user" | "environment"}`.
2. Binário, um por quadro:
   - bytes 0–7: `float64` little-endian, instante de captura em ms, monotônico
     (`requestVideoFrameCallback` → `metadata.mediaTime*1000`, ou `performance.now()`);
   - bytes 8 em diante: imagem JPEG **sem espelhamento**, lado maior ≤ `max_side`.
3. Texto: `{"type": "stop"}`. O servidor fecha a série atual, envia `closed` e encerra.

## Servidor → cliente

- `{"type": "ready", "protocol": "live/1", "max_side": 960, "target_fps": 30, "jpeg_quality": 0.6}`
- `{"type": "pose", "t": <ms>, "landmarks": [[x, y, visibility], ... 33] | null}`, após cada
  quadro processado. Coordenadas normalizadas (0–1) no quadro enviado, sem espelhamento.
- `state`, no máximo uma vez por segundo e a cada mudança de estado:

```json
{"type": "state", "t": 12345.6,
 "state": "waiting" | "active" | "rest" | "no_person",
 "exercise": "squats" | "bicep_curls" | "jumping_jacks" | null,
 "repetitions": 7 | null,
 "current_set": {"index": 2, "elapsed_s": 14.2} | null,
 "rest_elapsed_s": 31.0 | null,
 "sets": [{"index": 1, "exercise": "squats", "repetitions": 10, "duration_s": 28.4}],
 "tip": "TIP_STEP_BACK" | "TIP_CURL_SIDE_VIEW" | null,
 "measured_fps": 19.6 | null}
```

- `{"type": "error", "code": "...", "message": "<texto amigável em pt-BR>"}`, seguido do
  fechamento. Códigos: `BUSY`, `BAD_MESSAGE`, `FRAME_TOO_LARGE`, `SESSION_TOO_LONG`,
  `ENGINE_UNAVAILABLE`, `INTERNAL`.
- `{"type": "closed", "sets": [...]}`, resposta a `stop`. A página espera o `closed` por até ~3 s para
  mostrar as séries finais; se não vier, mostra as últimas séries conhecidas e encerra.

- `feedback` (experimental, aditivo): avaliação de execução de uma série **mantida** (a que aparece em
  `sets`), feita por um LLM a partir de estatísticas dos ângulos da série (exercício e repetições vêm do
  motor local; o LLM nunca recebe quadros). Só é enviado com o LLM configurado no servidor (as mesmas
  variáveis de `/api/v1/llm/status`) e `LIVE_LLM_FEEDBACK` diferente de `0`; caso contrário nunca aparece.

```json
{"type": "feedback", "set": 1, "status": "pending" | "success" | "error",
 "summary": "texto curto" | null,
 "points": [{"level": "ok" | "attention" | "risk", "title": "...", "detail": "..."}],
 "model": "gpt-4.1-mini" | null,
 "message": "<texto amigável em pt-BR>"}
```

  - `set` é o `index` da série em `sets`. Uma série recebe `pending` (imediatamente após entrar em `sets`;
    só `type`, `set` e `status`) e depois exatamente um `success` ou `error`, em geral 5–10 s depois. O
    `success` traz `summary`, 1–5 `points` e `model`; o `error` traz `summary: null`, `points: []` e uma
    `message` curta (sem detalhes técnicos). Falha do LLM nunca encerra a sessão nem inventa texto.
  - Séries descartadas nunca geram `feedback`. A série fechada pelo `stop` também não gera. Feedback ainda
    pendente quando a sessão termina é descartado em silêncio (nada é enviado depois de `closed`).
  - A chamada ao LLM roda fora da análise: contagem e séries seguintes não esperam por ela, e as mensagens
    `feedback` podem chegar intercaladas com `pose`/`state`. Clientes antigos podem ignorar o tipo.

`target_fps: 30`: o cliente envia todo quadro da câmera até esse ritmo (câmeras entregam ~30 FPS;
mandar 20 FPS gerava intervalos irregulares de 33/67 ms na borda do mínimo da grade). Se o
`bufferedAmount` do socket estiver alto, o quadro é descartado; só um quadro fica em andamento.

`null` significa indisponível, nunca zero. `exercise: null` com `state: "active"` quer dizer
"reconhecendo o exercício": ainda sem janela elegível ou sem maioria clara (menos de 2 janelas
elegíveis, ou o líder com menos de 2/3 dos votos). Isso vale só para a tela; as séries em
`sets`/`closed` continuam usando a maioria estrita do upload.

## Semântica

- **waiting:** início da sessão, antes da primeira decisão.
- **no_person:** nenhuma pose detectada no último 1,0 s. Não é repouso.
- **Padrão: regra de movimento** (abaixo). O segmentador e o filtro de exercício são opcionais
  (`LIVE_SEGMENTER=1` e `LIVE_GATE=1`): medidos no MM-Fit, mas no teste com a câmera do celular
  (30/11) a probabilidade oscilou no agachamento e séries reais seriam apagadas.
- **Segmentador exercício × repouso (opcional; `models/exercise_gate_v1/segmenter_v1.json`):** a cada
  0,5 s, o filtro de exercício dá a probabilidade de a última janela de 1 s ser um dos 3 exercícios.
  Ela é suavizada por média exponencial de 3 passos.
  - **active:** a probabilidade suavizada fica ≥ 0,80.
  - **rest:** fica < 0,30 por 2 passos, ou a janela está parada (`motion_score` abaixo do limiar).
    Andar e pegar peso viram repouso "em movimento".
  - Antes da primeira série, o estado é `waiting`.
  - Medição offline em w17 + w12: 12 de 15 séries corretas, contra 10 sem filtro; 5 falsas, contra 162; nenhuma série juntada.
- **Regra de movimento (padrão):** a série começa ~0,7 s depois do início do movimento e é analisada desde
  esse início, então as repetições feitas antes do nome aparecer entram na contagem.
  - **rest:** `motion_score` abaixo do limiar por `enter_rest_seconds` seguidos (2,0 s calibrado;
    o servidor ao vivo usa 3,0 s, `LIVE_ENTER_REST_SECONDS`, para a pausa de pé entre agachamentos não fechar a série).
  - **active:** `motion_score` acima do limiar por `exit_rest_seconds` (0,7 s) seguidos.
- **Série:** trecho ativo contínuo. Enquanto dura, o servidor reanalisa a série inteira com o
  pipeline do upload a cada 1,0 s. Ao entrar em `rest`/`no_person` faz a análise final.
  Séries com menos de 2,0 s ou sem exercício reconhecido são descartadas, não contadas.
- **Filtro de exercício (opcional, `LIVE_GATE=1`)** (`src/live/exercise_gate.py`, modelo `models/exercise_gate_v1/`): na análise
  final, cada janela elegível é marcada como "exercício do produto" ou "outra coisa" (andar, pegar
  peso, outros exercícios). A série é descartada quando a fração de janelas "exercício" fica abaixo
  de `tau` (0,513). Não muda as mensagens nem a tela durante a série; só tira da lista `sets` os
  trechos que não foram um dos 3 exercícios. Medição offline em w17 + w12: séries falsas 166 → 9.
- O resultado final de uma série é o que o upload daria para aquele trecho de poses.

## Limites

Uma sessão por vez (a segunda recebe `BUSY`). Sessão de até 15 min; série de até 120 s
(depois disso a série é fechada e outra começa). Mensagem binária de até 1 MiB.
Quadro com `t` menor ou igual ao anterior é descartado. Com mais de 3 quadros na fila,
o servidor descarta os mais antigos e conta as perdas. Nada é gravado em disco.
