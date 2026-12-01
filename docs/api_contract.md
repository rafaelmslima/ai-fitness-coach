# Contrato REST v1 — MVP do produto 1.0

RA-07 implementa a fronteira HTTP em `src/api/main.py`. Os modelos Pydantic
estão em `src/api/contracts.py`. O [OpenAPI 3.1](openapi.json) é exportado
diretamente das rotas e servido em `/openapi.json`. A RA-08 liga o motor
real pela fachada `src.pipeline.analyze_video(video_path: str) -> AnalysisResult`.


## Limite entre as entregas do produto

Este contrato atende o MVP **1.0**, com um classificador de três exercícios e sem
classe de repouso. A antiga “arquitetura v2.0” era a revisão da stack web; não exige
o segundo modelo. Ausência de pose/qualidade não significa repouso. Não retornar
rest em exercise nem inventar tempo em atividade/repouso ou uma confiança de atividade.

Os oito campos são os mesmos no OpenAPI, Pydantic e TypeScript. A revisão do
documento OpenAPI não cria uma nova versão do produto. A rota `/api/v1`
continua sendo a fronteira do MVP.

## Rotas

| Método e rota | Resposta | Significado |
| --- | --- | --- |
| GET `/api/v1/health` | 200 HealthResponse | API viva; motor pode estar indisponível. |
| GET `/api/v1/exercises` | 200 ExercisesResponse | IDs/nome das três classes do contrato. |
| POST `/api/v1/analyze` | 200 AnalysisResponse ou erro abaixo | Um arquivo MP4 em multipart/form-data, campo `file`. |

Health: `{"status":"ok","api_version":"v1","analysis_mode":"real","engine_available":true}`.
`engine_available` indica a checagem do motor realizada na inicialização.
Uma falha posterior de disponibilidade volta a marcar o motor indisponível
até que o provisionamento seja corrigido e a API reiniciada. Em demo, o campo é
`false`. Exercícios: squats → Agachamento, bicep_curls → Rosca bíceps,
jumping_jacks → Polichinelo, em `{"exercises":[{"id":"squats","name":"Agachamento"}, ...]}`.

Todos os retornos de análise têm **os mesmos oito campos**, inclusive quando nulos:

| Campo | JSON / TypeScript | Regra |
| --- | --- | --- |
| status | success ou error | Estado da análise. |
| exercise | uma das três classes ou null | Sucesso exige classe; erro exige null. |
| repetitions | integer / number ou null | Não negativo; null é indisponível, zero é zero observado. |
| confidence | number ou null | Finito entre 0 e 1; manter null até existir medida definida/validada. |
| duration_seconds | number ou null | Duração do vídeo, não tempo de processamento. |
| processed_frames | integer / number ou null | Frames realmente processados, não total presumido. |
| warnings | string[] | No modo real, até três dicas em português, com prefixo `[TIP_...]` ou `[INFO_...]`. Lista vazia é válida. |
| message | string | Mensagem em português. Erros preservam o prefixo `[CODE]`. |

Não enviar NaN/infinito ou omitir campos. Erro não traz classe, contagem ou confiança.
Sucesso com contagem indisponível tem `repetitions=null` e aviso. Confiança não é nota
biomecânica nem probabilidade calibrada sem evidência. Nenhum gráfico temporal integra
este contrato; uma extensão futura precisa de acordo/versionamento, sem inventar séries.

As dicas descrevem apenas o que o pipeline observou no vídeo. A aplicação
usa os códigos para escolher como exibi-las. Os votos, a concordância, os
avisos técnicos e os tempos de processamento ficam no diagnóstico local.
A API registra uma linha JSON por execução do motor no logger e em
`.local/logs/analyses.jsonl`. Ao atingir 5 MiB, o arquivo gira para
`analyses.jsonl.1`. O log registra duração, resoluções, reamostragem, janelas
e diagnósticos da contagem, sem vídeo, nome do arquivo ou landmarks.

## Upload, validação e temporários — decisão para RA-07/08

Vídeo MP4 ou MOV de **até 100 MiB de arquivo (104.857.600 bytes) e 30 segundos**,
com uma pessoa e um exercício. O limite do multipart inclui uma margem para
o envelope, além do tamanho do arquivo.
O corpo recebido em blocos tem teto de 100 MiB + 64 KiB para o envelope multipart.
O campo `file` tem teto próprio de 100 MiB, verificado também durante a cópia em
blocos. O parser aceita um arquivo com extensão `.mp4` ou `.mov`. Os tipos
de arquivo aceitos são `video/mp4`, `video/quicktime`, `application/octet-stream`
ou sem tipo declarado. A API valida o cabeçalho ISO-BMFF ou QuickTime e a
decodificação da trilha de vídeo em OpenCV. O MOV pode conter HEVC de
8 ou 10 bits.
Em `grid30`, a contagem decodificada e os PTS verificáveis determinam a
duração da trilha de vídeo. A API aceita cadência constante ou variável
a partir de 15 FPS medidos. Se a contagem declarada for diferente, o
diagnóstico fica no log do motor. O modo `strict` exige 30 FPS constantes,
PTS regulares e concordância com a contagem declarada. A resposta informa
incompatibilidade de FPS ou tempo como erro 422.

A API cria `video.mp4` ou `video.mov` em um diretório temporário aleatório,
conforme a extensão enviada, fecha a escrita
antes de abrir o decodificador e libera o VideoCapture antes da limpeza.
O nome enviado só é usado para validar formato. O multipart e a cópia
temporária são fechados após sucesso ou falha. Se a espera do worker for
cancelada, o arquivo e a vaga ficam com o worker até terminar. A entrada é somente upload de
vídeo. A API não serve `data/` ou `models/`.

| HTTP | Prefixo de mensagem | Situação |
| --- | --- | --- |
| 200 | Mensagem de sucesso | Classe disponível; contagem pode ser null. |
| 400 | EMPTY_UPLOAD | Arquivo vazio. |
| 413 | FILE_TOO_LARGE | Limite de bytes excedido. |
| 415 | UNSUPPORTED_FORMAT | Formato de upload não suportado. |
| 422 | INVALID_REQUEST / INVALID_VIDEO / VIDEO_TOO_LONG / UNSUPPORTED_FPS / UNSUPPORTED_TIMING / UNRELIABLE_TIMESTAMPS / INSUFFICIENT_POSE / outros casos inconclusivos | Entrada incompatível ou evidência insuficiente para classificar. |
| 503 | MODEL_UNAVAILABLE / SERVICE_BUSY | Motor ausente ou incompatível, ou vaga ocupada. |
| 500 | INTERNAL_ERROR / POSE_FAILURE | Falha de processamento. |

A API normaliza erros de upload e `RequestValidationError` do FastAPI para
`AnalysisResponse`. Falhas de rede,
HTML de proxy ou JSON incompatível são erros de transporte no frontend, sem fallback
para demo. Não retornar 200 para erro ou 202 como promessa de job inexistente.

## Modo real e demonstração

`ANALYSIS_MODE=real` é o padrão. Com o motor disponível, o upload válido é
analisado pelo pipeline científico. `ANALYSIS_MODE=demo` é uma escolha explícita para
desenvolvimento. Após validar o upload, devolve dados fixos com aviso DEMONSTRAÇÃO.
As respostas da aplicação informam `X-Analysis-Mode: real|demo`.
A rota `/health` também informa o modo. Em modo demo, a UI mantém banner visível.
Não ativar demo após exceção real. Nunca preencher confiança fictícia.

O frontend já tem mock local explícito: `frontend/src/mocks/analysis.ts`, sem enviar
vídeo à rede. `VITE_ANALYSIS_MODE=demo` opta por ele; ausência da variável significa
real. O cliente retorna `{result, mode, httpStatus}`, obrigando a camada de tela a
tratar a procedência. Os [exemplos JSON](examples/) são sintéticos e rotulados, não
resultados do classificador. No cenário de baixa qualidade, classe existe e contagem
é null; nos três cenários a confiança/duração/frames são null.

## HTTP centralizado, ambiente e CORS

- Frontend: `http://127.0.0.1:5173`, alternativo `http://localhost:5173`.
- API: `http://127.0.0.1:8000`, base cliente `/api/v1`.
- Streamlit permanece separado na porta 8501; não precisa de CORS para chamada Python.
- Cópias de referência: `frontend/.env.example`, `src/api/.env.example`.
- Variáveis VITE são públicas; não colocar credenciais nelas.
- Por padrão, CORS permite as duas origens locais listadas. A API permite métodos
  GET/POST/OPTIONS e cabeçalho Content-Type, expõe X-Analysis-Mode e desabilita
  credenciais. Configuração de rede local exige endereço e origem específicos.
- CORS é política do navegador, não autenticação. Escutar loopback no desenvolvimento;
  não publicar esta API sem avaliar acesso. Autenticação não faz parte desta entrega.
- `frontend/src/services/api.ts` centraliza multipart, timeout de 120 s e validação da
  resposta. O navegador define Content-Type/boundary; não definir JSON para upload.

## Síncrono no MVP

```mermaid
sequenceDiagram
    participant U as Usuário
    participant F as React
    participant A as FastAPI
    participant P as Pipeline Python
    U->>F: Seleciona MP4 ou MOV
    opt Checagem de prontidão
        F->>A: GET /api/v1/health
        A-->>F: mode e engine_available
    end
    F->>A: POST /api/v1/analyze multipart
    A->>A: Validar e salvar temporário seguro
    opt Modo real com o motor disponível
        A->>P: analyze_video(caminho)
        P-->>A: AnalysisResult
    end
    A->>A: Liberar recursos e remover temporário
    A-->>F: HTTP + JSON + X-Analysis-Mode
    F-->>U: Resultado ou erro; banner se demo
```

A resposta chega ao fim da mesma requisição. O upload usa um slot por processo
desde o início da leitura até a limpeza. Se ocupado, uma nova análise retorna
`503 SERVICE_BUSY`. Decodificação, cópia de arquivo e o ponto de chamada do
motor rodam em threadpool. Saúde e exercícios continuam atendidos.

O React usa 120 s como prazo do cliente. O prazo não interrompe por si só a
decodificação ou inferência em execução. O decoder da validação roda antes do
pipeline, que executa uma única passagem do MediaPipe.
Veja as [medições da RA-08](ra08_integration.md). A contagem v2 continua preliminar.

## Exemplos e execução

Com o ambiente da [API](../src/api/README.md) instalado:

```powershell
.\.venv-api\Scripts\python.exe -m src.api.main
```

Em outro terminal:

```powershell
curl.exe -i http://127.0.0.1:8000/api/v1/health
curl.exe -i http://127.0.0.1:8000/api/v1/exercises
curl.exe -i -F "file=@exercicio.mp4;type=video/mp4" http://127.0.0.1:8000/api/v1/analyze
curl.exe -i -F "file=@exercicio.mov;type=video/quicktime" http://127.0.0.1:8000/api/v1/analyze
```

Exemplo para um MP4 válido com o motor indisponível, HTTP 503 e
`X-Analysis-Mode: real`:

```json
{
  "status": "error",
  "exercise": null,
  "repetitions": null,
  "confidence": null,
  "duration_seconds": null,
  "processed_frames": null,
  "warnings": [],
  "message": "[MODEL_UNAVAILABLE] O motor científico local está indisponível."
}
```

O servidor real usa as dependências científicas e HTTP no mesmo ambiente.
Compatibilidade da preparação e fontes: [compatibility.md](compatibility.md).


## Rotas experimentais `/api/v1/llm` — feedback de execução por LLM

Aditivas: `/analyze` e o restante do contrato não mudam. Implementação em `src/api/llm.py`;
prompt e validação em `src/live_camera_llm/coach.py`.

- `GET /api/v1/llm/status` → `{available, provider, model, message}`. Não chama o LLM e
  nunca devolve a chave. `available=false` sem configuração ou no modo demonstração.
- `POST /api/v1/llm/feedback` (mesmo multipart e limites de `/analyze`, mesmo slot de
  processamento) → `{experimental: true, status, exercise, repetitions, summary,
  points[{level: ok|attention|risk, title, detail}], provider, model, message}`.
  O motor local identifica exercício e repetições (Random Forest e contador, como em
  `/analyze`). O LLM recebe só percentis dos ângulos do vídeo inteiro (p5, mediana, p95,
  amplitude) e critérios por exercício, e devolve 2-4 pontos sobre a execução. O vídeo e os
  quadros não saem do servidor. Erros: `LLM_FAILED` (502), `NOT_ENOUGH_MOTION` (422), erros
  do motor repassados, `LLM_UNAVAILABLE` (503) sem configuração ou no modo demo.
- Configuração no `.env` do servidor (ignorado pelo Git): `LLM_PROVIDER=openai|compatible`,
  `OPENAI_API_KEY`, `LLM_MODEL` (padrão `gpt-4.1-mini`), `LLM_BASE_URL`, `LLM_API_KEY`.

- No treino ao vivo (WebSocket `/api/v1/live`) a mesma avaliação é pedida por série mantida e chega como
  mensagem `feedback`, definida em `docs/live_contract_v1.md` (`LIVE_LLM_FEEDBACK=0` desliga).

Os critérios são heurísticas biomecânicas para ângulos 2D, não métricas validadas nem
orientação médica. Não há feedback inventado nem mock. O frontend mostra o resultado em
"Como foi sua execução — experimental", separado do resultado oficial.

## Proposta futura 2.0 — não implementada

Somente após o gate de entrega 1.0, RA-11 definirá com o frontend um recurso versionado
(proposta /api/v2) para períodos de atividade, repouso e inconclusivo. /api/v1 e seus
consumidores permanecem estáveis. Esta documentação não cria endpoint, campo, enum,
schema, timeline ou segunda implementação de inferência.

O contrato futuro deverá definir tempo total/atividade/repouso/inconclusivo, intervalos,
unidades, fronteiras temporais, tolerância de soma, motivos de inconclusão, transições,
contagem segmentada e warnings. Não preencher lacunas com repouso. Confiança de
atividade e de exercício só aparecem se definidas e validadas separadamente; ausência
usa null. Não reaproveitar accuracy/macro-F1 do RF como métrica do detector.

EM-12 depende do contrato RA-11 e só mostra valores reais fornecidos pelo backend
em produção, mantendo o Design System 1.0. O dashboard temporal não bloqueia EM-04/05.
Detalhes: [release 2.0](releases/2.0.md) e [RA-11](tasks/RA-11.md).
