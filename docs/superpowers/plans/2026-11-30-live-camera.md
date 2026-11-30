# Treino ao vivo (beta) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Câmera ao vivo no celular e no notebook mostrando exercício, contagem, repouso e séries enquanto a pessoa treina.

**Architecture:** O navegador envia JPEG (960 px, ~20 FPS) por WebSocket. O servidor roda pose Python por quadro, decide ativo/repouso/fora do quadro com `motion_score`, e a cada 1 s reanalisa a série em andamento com o mesmo pipeline do upload (grade 30 Hz → features → RF congelado → contador v2).

**Tech Stack:** FastAPI WebSocket, MediaPipe 1.2.3 (Python), NumPy/OpenCV; React + TypeScript + Vite + Vitest; Playwright-core para e2e.

**Spec:** `docs/superpowers/specs/2026-11-30-live-camera-design.md`; contrato: `docs/live_contract_v1.md`.

## Global Constraints

- Git sempre `git -c safe.directory=* ...`; nunca alterar config global. **Sem push, sem PR, sem merge na main.** Tudo local.
- Cada task numa worktree própria em `.local/worktrees/<task>` criada a partir da branch local `feat/live-mvp`.
- Nada destrutivo (`reset --hard`, `clean`, `rm` em massa, force). Não apagar dados, relatórios, manifestos.
- RF (`models/stage5_1/rf_v1`), features, máscaras, `temporal_grid.py` e contador v2: **comportamento intocado**. Refatorar só para reutilizar; saídas do upload byte-idênticas.
- Participantes MM-Fit proibidos: **4, 7, 9 = w13, w18, w20**. Nunca abrir esses vídeos.
- Python: `C:\Users\rafae\Documents\AI Fitness Coach\.venv-api\Scripts\python.exe` com `-X utf8`. FFmpeg: `C:\Users\rafae\Documents\AI Fitness Coach\.local\tools\ffmpeg.exe`.
- Textos da interface em pt-BR, amigáveis, sem termos técnicos (FPS, janela, voto, WebSocket). Detalhe técnico vai para log.
- Frontend: chamadas de rede só em `frontend/src/services/`; nada de ciência no frontend; mock só opt-in e rotulado DEMONSTRAÇÃO.
- Processos: portas livres fora de 8000/8010/5173/5193; encerrar o que você iniciou; não tocar processos de terceiros.
- Commits pequenos em português terminando com `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Relatar números reais de comandos executados; nunca inventar.

## Review Focus

1. Celular abrindo por `http://` (sem contexto seguro): mensagem amigável explicando o link https, nunca tela preta. → Task 2.
2. Pessoa sai do quadro no meio da série: estado `no_person`, série fechada com a contagem feita até ali, sem virar "repouso". → Task 1.
3. Entrega irregular de quadros (tremor ±15 ms, 3% de perdas): análise segue produzindo exercício e contagem. → Task 1 (replay com jitter).
4. Segundo aparelho conecta com sessão ativa: `BUSY` com mensagem amigável na tela. → Tasks 1 e 2.
5. Aba em segundo plano / tela do celular apaga: captura para, retoma sem duplicar sessão; wake lock pedido. → Task 2.

---

### Task 1: Motor ao vivo e rota WebSocket (backend)

Branch `feat/live-engine`, worktree `.local/worktrees/live-engine`.

**Files:**
- Modify: `src/models/video_engine.py` (extrair pós-pose de `classify_video`)
- Modify: `src/pipeline/real_analysis.py` (extrair contagem reutilizável)
- Create: `src/live/engine.py`, `src/live/session.py`, `src/api/live.py`
- Modify: `src/api/main.py` (registrar router; nada mais)
- Create: `scripts/live_replay.py`
- Test: `tests/test_live_engine.py`, `tests/test_live_session.py`, `tests/test_live_ws.py`

**Interfaces:**
- Consumes: `src.live.rest_detector.motion_score(landmarks, width, height, config) -> float | None`, `load_config() -> RestConfig` (já na base; Task 3 pode trocar o limiar, não a assinatura). `plan_grid`, `assemble_grid` de `src/models/temporal_grid.py`; `result_arrays` de `src/pose/extraction.py`.
- Produces:
  - `classify_pose_arrays(arrays: dict, width: int, height: int, predictor) -> VideoClassification` em `video_engine.py` (features, janelas, votos, `AnalysisResult` sem contador). `classify_video` passa a chamá-la.
  - `count_classification(analysis: VideoClassification) -> RefinedCountResult` em `real_analysis.py`; `analyze_video_detailed` passa a chamá-la.
  - `analyze_pose_sequence(times_ms: np.ndarray, poses: list[tuple[bool, np.ndarray, np.ndarray]], width: int, height: int, predictor) -> LiveAnalysis` em `src/live/engine.py`, com `LiveAnalysis(exercise: str | None, repetitions: int | None, eligible_windows: int, tip: str | None)`.
  - `LiveSession` em `src/live/session.py`: `LiveSession(detector, predictor, config: RestConfig, clock=time.monotonic)`, `on_frame(t_ms: float, jpeg: bytes) -> list[dict]` (mensagens `pose`/`state` do contrato), `stop() -> dict` (mensagem `closed`).
  - WebSocket `/api/v1/live` exatamente como `docs/live_contract_v1.md`.
  - `scripts/live_replay.py VIDEO [--fps 20] [--jitter-ms 15] [--drop 0.03] [--url ws://...] [--pause-seconds 0]`: lê o vídeo, envia quadros 960 px JPEG q=0.6 com timestamps (opcionalmente insere pausa repetindo o último quadro), imprime os `state` e o `closed` em JSON. Sem `--url`, usa `LiveSession` em processo.

- [ ] **Step 1: Teste de identidade do refactor.** `tests/test_live_engine.py::test_classify_video_unchanged_after_refactor`: para os vídeos sintéticos já usados em `tests/test_video_engine.py` (detector falso), `classify_video` antes/depois produz `result`, `windows`, `votes` e todos os arrays iguais (`np.array_equal`). Rodar `tests/test_video_engine.py tests/test_temporal_grid.py tests/test_api_http.py` antes de mexer e guardar a contagem.
- [ ] **Step 2: Extrair `classify_pose_arrays` e `count_classification`.** Só mover código; metadados/avisos específicos de arquivo ficam em `classify_video`. Suítes do Step 1 passam com a mesma contagem.
- [ ] **Step 3: Controles reais idênticos.** Com o motor real, os 4 controles dão o mesmo `AnalysisResult` de antes (w12 squats 2; Android curl 3; WhatsApp 09.11.01 curl 3; 09.12.43 curl 4). Arquivos: `.local/ra03_functional/v1/w12_reviewed_squat.mp4` e `data/external/phone_smoke/*.mp4`. Commit.
- [ ] **Step 4: `analyze_pose_sequence` com teste.** `test_pose_sequence_matches_upload`: extrair poses do w12 quadro a quadro (detector real, 960 px), chamar `analyze_pose_sequence` com os PTS do vídeo → `exercise == "squats"`, `repetitions == 2`. Pular o teste (skip) se o vídeo não existir.
- [ ] **Step 5: `LiveSession` com testes sintéticos** (detector falso que devolve poses programadas):
  - `test_states_waiting_active_rest`: 3 s de movimento → `active`; depois 3 s parado → `rest` e `sets` com 1 item.
  - `test_no_person_is_not_rest`: poses `None` por 1,2 s → `no_person`, série fechada, `rest_elapsed_s is None`.
  - `test_short_set_discarded`: 1,5 s de movimento entre repousos → `sets` vazio.
  - `test_out_of_order_and_oversize_frames_dropped`: `t` repetido é ignorado; JPEG > 1 MiB → erro `FRAME_TOO_LARGE`.
  - `test_state_throttled_to_1hz`: 40 quadros em 2 s geram no máximo 3 `state` (1/s + mudanças).
  - `test_set_capped_at_120s`.
  Reanálise da série a cada 1,0 s de relógio da sessão. `tip`: `TIP_STEP_BACK` em `no_person`; reaproveitar `TIP_CURL_SIDE_VIEW` quando o pipeline indicar.
- [ ] **Step 6: Rota WebSocket com testes** (`fastapi.testclient` websocket): `test_ws_start_ready_frames_stop_closed`, `test_ws_second_client_busy`, `test_ws_bad_first_message`, `test_ws_engine_unavailable`. O detector MediaPipe é criado por sessão (modo VIDEO, timestamps `int` estritamente crescentes); pose fora do loop de eventos (`run_in_threadpool`/thread dedicada). Mensagens de erro amigáveis em pt-BR. Commit.
- [ ] **Step 7: Replay real e medição.** Subir a API numa porta livre e rodar `scripts/live_replay.py` nos 4 controles com `--fps 20 --jitter-ms 15 --drop 0.03` e também `--fps 15`. Esperado: série final com o mesmo exercício e contagem do upload (registrar onde divergir). Rodar w12 com `--pause-seconds 5` no meio (vídeo, pausa, vídeo) → 2 séries e um `rest`. Registrar latência (quadro → `state`), CPU, FPS medido e oscilações de contagem durante a série.
- [ ] **Step 8: Verificação final.** `python -m pytest tests -q` (suíte inteira; mesma contagem anterior + novos), `pip check`. Relatório em `.local/live/task1_report.md`. Commit.

### Task 2: Página "Ao vivo (beta)" (frontend)

Branch `feat/live-ui`, worktree `.local/worktrees/live-ui`. Ler `frontend/AGENTS.md` e `docs/frontend_guidelines.md`.

**Files:**
- Create: `frontend/src/services/liveClient.ts`, `frontend/src/hooks/useCamera.ts`, `frontend/src/hooks/liveView.ts`, `frontend/src/components/PoseOverlay.tsx`, `frontend/src/pages/LivePage.tsx`
- Modify: `frontend/src/main.tsx` (rota `/ao-vivo`, rótulo "Ao vivo (beta)"), `frontend/vite.config.ts` (proxy `/api/v1/live` com `ws: true`), estilos em `frontend/src/styles/app.css`
- Test: `frontend/tests/liveClient.test.ts`, `frontend/tests/liveView.test.ts`, `frontend/tests/useCamera.test.ts`

**Interfaces:**
- Consumes: contrato `docs/live_contract_v1.md` (mensagens `ready`, `pose`, `state`, `error`, `closed`).
- Produces:
  - `encodeFrame(tMs: number, jpeg: ArrayBuffer): ArrayBuffer` (8 bytes float64 LE + JPEG) e `parseServerMessage(raw: string): LiveMessage | null` em `liveClient.ts`; `connectLive(url, handlers): LiveConnection` com `start(facing)`, `sendFrame(tMs, blob)` (pula o quadro se `bufferedAmount > 2_000_000`), `stop()`.
  - `liveView(state: LiveStateMessage | null, conn: "connecting" | "open" | "closed" | "error"): { headline: string; detail: string; count: number | null; sets: {label: string; reps: string}[] }` em `liveView.ts` (puro).
  - `useCamera(facing)` → `{ stream, error: "insecure" | "denied" | "no_camera" | "unknown" | null, stop() }`.

- [ ] **Step 1: Testes do protocolo.** `encodeFrame(1234.5, jpeg)`: `byteLength == 8 + jpeg.byteLength`, `DataView.getFloat64(0, true) == 1234.5`, bytes seguintes iguais. `parseServerMessage` aceita os 5 tipos e devolve `null` para JSON inválido/tipo desconhecido. Implementar. Commit.
- [ ] **Step 2: Testes do texto (`liveView`).** Casos exatos:
  - `state: "waiting"` → headline "Posicione o aparelho", detail "Fique de corpo inteiro no quadro".
  - `active` + `exercise: null` → "Reconhecendo o exercício…".
  - `active` + `squats` + 7 → headline "Agachamento", `count == 7`.
  - `active` + `repetitions: null` → `count === null` e detail "Contando…" (null não é zero).
  - `rest` + `rest_elapsed_s: 32` → headline "Descansando", detail "0:32".
  - `no_person` → headline "Não estou te vendo", detail "Fique de corpo inteiro na frente da câmera".
  - conexão `error` → "A análise ao vivo está indisponível agora".
  - nomes: squats "Agachamento", bicep_curls "Rosca bíceps", jumping_jacks "Polichinelo".
  Implementar. Commit.
- [ ] **Step 3: `useCamera` com testes** (mock de `navigator.mediaDevices`): `window.isSecureContext === false` → `error: "insecure"` sem chamar `getUserMedia`; `NotAllowedError` → `"denied"`; `NotFoundError` → `"no_camera"`; `stop()` encerra todas as tracks. Texto para `insecure`: "A câmera precisa de conexão segura. Abra pelo link https do modo demonstração." Pedir `navigator.wakeLock.request("screen")` quando disponível e liberar ao parar.
- [ ] **Step 4: `LivePage` + `PoseOverlay`.** Botões "Começar" / "Parar" e troca frontal/traseira. Vídeo com espelhamento só na exibição quando `facing === "user"` (overlay espelhado junto); quadros enviados sem espelhamento. Captura com `requestVideoFrameCallback` (fallback timer) limitada a `target_fps`; canvas com lado maior = `max_side`; `toBlob("image/jpeg", jpeg_quality)`. Pausar envio em `visibilitychange` oculto e retomar ao voltar. Painel: headline grande, contador grande, detalhe, lista de séries. `BUSY` → "Outra pessoa está usando o treino ao vivo agora. Tente em instantes." Faixa discreta "Beta".
- [ ] **Step 5: Verificação.** `npm run typecheck`, `npm test`, `npm run build`. Capturas 390×844 e desktop em `.local/screenshots/live/` com servidor simulado via `page.route`/WebSocket mock (estados waiting, active com contagem, rest, no_person, insecure). Relatório em `.local/live/task2_report.md`. Commit.

### Task 3: Calibração e medição do detector de repouso

Branch `feat/rest-detector`, worktree `.local/worktrees/rest-detector`.

**Files:**
- Create: `scripts/calibrate_rest_detector.py`, `models/rest_detector_v1.json`, `docs/reports/rest_detector_v1.md`
- Modify (só se os dados pedirem): `src/live/rest_detector.py` mantendo as assinaturas; `tests/test_rest_detector.py`
- Saídas intermediárias em `data/processed/rest_detector/` (não versionar)
- Modify: `.gitignore` — acrescentar `!/models/rest_detector_v1.json` logo após `!/models/.gitkeep` (hoje `/models/*` ignora o arquivo)

**Interfaces:**
- Consumes: `motion_score`, `RestConfig`, `load_config` da base; `src/pose/extraction.py` para criar o detector (mesmo modelo, modo VIDEO, CPU); rótulos `data/raw/mm-fit/wXX/wXX_labels.csv` (`start_frame,end_frame,reps,exercise`, 30 FPS).
- Produces: `models/rest_detector_v1.json` com pelo menos `threshold`, `window_seconds`, `enter_rest_seconds`, `exit_rest_seconds`, `min_visibility`, e blocos `calibration` e `measurement` (números). Task 1 lê com `load_config()`.

- [ ] **Step 1: Amostragem.** Calibração: **w05, w11, w14, w16, w19** (participantes 2, 1, 0, 5, 8). Medição: **w17** (participante 6, validação) e **w12**. **Nunca w13, w18, w20.** Segmentos: "ativo" = séries rotuladas (todos os exercícios do CSV, inclusive os 7 fora do produto); "intervalo" = entre séries consecutivas, cortando 2 s de cada borda, só intervalos ≥ 6 s. Até 12 séries e 12 intervalos por treino, até 20 s de cada. Pose a 30 FPS com lado maior 960 px (como o ao vivo). Processos em paralelo (até 3). Testar o script primeiro com 1 segmento.
- [ ] **Step 2: Scores.** Janelas de 1 s, passo 0,5 s → `motion_score`; registrar também fração sem pose. Salvar CSV por janela (treino, segmento, exercício, score).
- [ ] **Step 3: Calibrar só com os treinos de calibração.** Escolher o limiar que maximiza a acurácia balanceada com restrição: ≥ 98% das janelas ativas dos 3 exercícios do produto (squats, bicep_curls, jumping_jacks) acima do limiar. Registrar a curva.
- [ ] **Step 4: Medir com limiar congelado** em w17 e w12: matriz de confusão por janela, recall ativo por exercício (destaque para os 3 do produto), fração de intervalos classificada como repouso. Explicar que intervalos incluem caminhar e pegar peso (não são repouso puro).
- [ ] **Step 5: Máquina de estados.** Num trecho contínuo de ~5 min de w17 (séries + intervalos), simular entrar em repouso após 2,0 s e sair após 0,7 s; comparar séries detectadas vs rotuladas.
- [ ] **Step 6 (opcional, se sobrar tempo):** regressão logística com os 12 desvios por articulação (treino na calibração, medição em w17/w12) vs regra; tabela comparativa.
- [ ] **Step 7:** gravar `models/rest_detector_v1.json` e `docs/reports/rest_detector_v1.md` (método, números, limitações, participantes usados e proibidos). `pytest tests/test_rest_detector.py`. Relatório em `.local/live/task3_report.md`. Commit.

### Task 4: HTTPS para o celular no modo demonstração

Branch `feat/live-https`, worktree `.local/worktrees/live-https`.

**Files:**
- Modify: `scripts/run_demo.py`, `docs/demo.md`; `requirements-api.txt` só se precisar de `cryptography` (fixar versão e registrar no relatório).
- Test: `tests/test_run_demo.py` (criar ou estender)

**Interfaces:**
- Produces: `run_demo.py --https` (certificado autoassinado para IP da rede local + `localhost`, gerado em `.local/certs/`, uvicorn com `ssl_keyfile/ssl_certfile`, QR com `https://IP:PORTA/#/ao-vivo`) e `--tunnel` (se `cloudflared` existir no PATH ou em `.local/tools/`, roda `cloudflared tunnel --url http://127.0.0.1:PORTA`, lê a URL `https://*.trycloudflare.com` e imprime QR; senão imprime `winget install --id Cloudflare.cloudflared` e sai com código ≠ 0). **Não baixar binários.**
- `generate_self_signed(cert_dir: Path, hosts: list[str]) -> tuple[Path, Path]`; `parse_tunnel_url(line: str) -> str | None`.

- [ ] **Step 1: Testes.** `test_generate_self_signed_includes_lan_ip_and_localhost` (SAN contém os dois; reusa o certificado se válido); `test_parse_tunnel_url` com linha real de log do cloudflared → URL; linha sem URL → `None`; `test_tunnel_missing_prints_install_hint`.
- [ ] **Step 2: Implementar e verificar** subindo `--https` numa porta livre: `curl -k https://127.0.0.1:PORTA/api/v1/health` 200 e a página abre. Encerrar o processo.
- [ ] **Step 3: Docs.** `docs/demo.md`: passo a passo no Android e no iPhone (aceitar o aviso do certificado: "Mostrar detalhes" → "visitar este site"), Firewall do Windows, e opção túnel. Relatório `.local/live/task4_report.md`. Commit.

### Task 5: Integração e teste ponta a ponta (depois das Tasks 1–4)

Worktree `.local/worktrees/live-mvp` (branch `feat/live-mvp`).

- [ ] **Step 1:** merge local (sem push) de `feat/live-engine`, `feat/live-ui`, `feat/rest-detector`, `feat/live-https` em `feat/live-mvp`. Em conflito em `src/live/rest_detector.py`/testes, prevalece a Task 3.
- [ ] **Step 2:** suíte Python inteira, `pip check`, frontend `npm ci && npm run typecheck && npm test && npm run build`.
- [ ] **Step 3: E2E com câmera falsa.** Converter w12 e um vídeo de celular para `.y4m` (ffmpeg) e abrir o Chrome via playwright-core com `--use-fake-ui-for-media-stream --use-file-for-fake-video-capture=<arquivo.y4m>` na página `/#/ao-vivo` servida pela API (frontend `dist`). Esperado: estado ativo, exercício correto e contagem igual ao upload no fim. Capturas em `.local/screenshots/live-e2e/`.
- [ ] **Step 4:** `scripts/live_replay.py` nos 4 controles contra o servidor integrado + caso com pausa (2 séries). Tabela final: upload vs ao vivo (exercício, contagem), latência, FPS medido, oscilações.
- [ ] **Step 5:** relatório `.local/live/integration_report.md` com o que funciona, números reais, riscos e o que Rafael precisa testar no celular.
