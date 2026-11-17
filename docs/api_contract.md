# Contrato REST v1 — MVP do produto 1.0

Esta é uma especificação versionada, não um serviço já implementado. Os modelos
Pydantic estão em `src/api/contracts.py`; o OpenAPI 3.1 está em [openapi.json](openapi.json).
RA-07 entregará as rotas e RA-08 a integração real. A fachada Python permanece
`src.pipeline.analyze_video(video_path: str) -> AnalysisResult`, sem alteração.


## Limite entre as entregas do produto

Este contrato atende o MVP **1.0**, com um classificador de três exercícios e sem
classe de repouso. A antiga “arquitetura v2.0” era a revisão da stack web; não exige
o segundo modelo. Ausência de pose/qualidade não significa repouso. Não retornar
rest em exercise nem inventar tempo em atividade/repouso ou uma confiança de atividade.

Os nove campos e os schemas OpenAPI/Pydantic/TypeScript existentes permanecem
inalterados nesta tarefa. A numeração histórica de revisão do documento OpenAPI não
ativa uma nova versão do produto. A rota /api/v1 continua sendo a fronteira do MVP.

## Rotas

| Método e rota | Resposta | Significado |
| --- | --- | --- |
| GET `/api/v1/health` | 200 HealthResponse | API viva; motor pode estar indisponível. |
| GET `/api/v1/exercises` | 200 ExercisesResponse | IDs/nome das três classes do contrato. |
| POST `/api/v1/analyze` | 200 AnalysisResponse ou erro abaixo | Um arquivo MP4 em multipart/form-data, campo `file`. |

Health: `{"status":"ok","api_version":"v1","analysis_mode":"real","engine_available":false}`.
`engine_available` só será verdadeiro após validar modelo, esquema e pipeline; importar
FastAPI ou obter health 200 não comprova prontidão. Em demo, o motor real continua
indisponível. Exercícios: squats → Agachamento, bicep_curls → Rosca bíceps,
jumping_jacks → Polichinelo, em `{"exercises":[{"id":"squats","name":"Agachamento"}, ...]}`.

Todos os retornos de análise têm **os mesmos nove campos**, inclusive quando null:

| Campo | JSON / TypeScript | Regra |
| --- | --- | --- |
| status | success ou error | Estado da análise. |
| exercise | uma das três classes ou null | Sucesso exige classe; erro exige null. |
| repetitions | integer / number ou null | Não negativo; null é indisponível, zero é zero observado. |
| confidence | number ou null | Finito entre 0 e 1; manter null até existir medida definida/validada. |
| duration_seconds | number ou null | Duração do vídeo, não tempo de processamento. |
| processed_frames | integer / number ou null | Frames realmente processados, não total presumido. |
| warnings | string[] | Avisos legíveis; lista vazia é válida. |
| message | string | Mensagem não vazia; erro com prefixo `[CODE]`. |

Não enviar NaN/infinito ou omitir campos. Erro não traz classe, contagem ou confiança.
Sucesso com contagem indisponível tem `repetitions=null` e aviso. Confiança não é nota
biomecânica nem probabilidade calibrada sem evidência. Nenhum gráfico temporal integra
este contrato; uma extensão futura precisa de acordo/versionamento, sem inventar séries.

## Upload, validação e temporários — decisão para RA-07/08

MP4 curto: **até 50 MiB de arquivo (52.428.800 bytes) e 30 segundos**, uma pessoa e
um exercício. O limite de bytes coincide com o protótipo de Emersom. Overhead multipart
não conta como tamanho do arquivo; deve existir também teto de requisição que o comporte.
Ler em chunks com teto, sem confiar somente em Content-Length/MIME/extensão. Recusar
arquivo vazio e tipo não suportado, decodificar com OpenCV, conferir duração finita,
frames e integridade. Se metadados forem insuficientes, validar por leitura limitada
ou recusar claramente; não aceitar duração desconhecida para contornar o limite.

A API cria seu próprio nome aleatório `.mp4`; não usa caminho/nome do cliente para
abrir arquivo interno. Fechar o handle antes do pipeline no Windows. A API é dona
do temporário e limpa em `finally`, inclusive na exceção; o pipeline não apaga a
entrada. Liberar VideoCapture antes da limpeza. Não aceitar URL, caminho de servidor,
arquivo de treino ou artefato de modelo do cliente. Não persistir vídeo nem fornecer
acesso HTTP a `data/` ou `models/`.

| HTTP | Prefixo de mensagem | Situação |
| --- | --- | --- |
| 200 | Mensagem de sucesso | Classe disponível; contagem pode ser null. |
| 400 | EMPTY_UPLOAD | Arquivo vazio. |
| 413 | FILE_TOO_LARGE | Limite de bytes excedido. |
| 415 | UNSUPPORTED_FORMAT | Formato de upload não suportado. |
| 422 | INVALID_REQUEST / INVALID_VIDEO / VIDEO_TOO_LONG / INSUFFICIENT_POSE | Campo ausente, arquivo indecodificável, duração excedida ou pose insuficiente. |
| 503 | BACKEND_NOT_READY / MODEL_UNAVAILABLE / SERVICE_BUSY | Motor ausente/incompatível ou capacidade temporária indisponível. |
| 500 | INTERNAL_ERROR | Falha inesperada; mensagem genérica ao cliente e diagnóstico local. |

RA-07 deve normalizar RequestValidationError do FastAPI e exceções conhecidas para
AnalysisResponse, sem devolver somente o formato padrão `detail`. Falhas de rede,
HTML de proxy ou JSON incompatível são erros de transporte no frontend, sem fallback
para demo. Não retornar 200 para erro ou 202 como promessa de job inexistente.

## Modo real e demonstração

`ANALYSIS_MODE=real` é o padrão do futuro servidor. Sem pipeline válido, análise retorna
503. `ANALYSIS_MODE=demo` será opt-in em processo de desenvolvimento, com dados fixos
e avisos DEMONSTRAÇÃO. **Todas as respostas** informam `X-Analysis-Mode: real|demo`;
health também informa o modo. Em qualquer resposta demo, a UI mantém banner visível.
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
- RA-07 permite somente as duas origens locais configuradas, métodos GET/POST/OPTIONS,
  header Content-Type, expõe X-Analysis-Mode, `allow_credentials=False`.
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
    U->>F: Seleciona MP4
    F->>A: GET /api/v1/health
    A-->>F: mode e engine_available
    F->>A: POST /api/v1/analyze multipart
    A->>A: Validar e salvar temporário seguro
    A->>P: analyze_video(caminho)
    P-->>A: AnalysisResult
    A->>A: Liberar recursos e remover temporário
    A-->>F: HTTP + JSON + X-Analysis-Mode
    F-->>U: Resultado ou erro; banner se demo
```

Uma solicitação síncrona é a opção inicial para MP4 de até 30 s. Não há evidência de
necessidade de fila/jobs/polling nesta preparação. Os tempos científicos históricos
não equivalem a benchmark da requisição completa. RA-08 deve medir latência/memória
e concorrência em hardware real; 120 s é orçamento inicial do cliente, não SLA.
Execução CPU deve ficar fora do event loop (rota síncrona ou threadpool controlado),
com capacidade limitada; busy retorna 503. Se medições excederem o orçamento ou houver
necessidade de concorrência prolongada, registrar nova ADR antes de introduzir jobs.

## Exemplos e execução

Após RA-07 existir (o comando ainda não é executável nesta preparação):

```powershell
# Futuro módulo de RA-07; não existe src/api/main.py nesta entrega.
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
curl.exe http://127.0.0.1:8000/api/v1/health
curl.exe http://127.0.0.1:8000/api/v1/exercises
curl.exe -F "file=@exercicio.mp4;type=video/mp4" http://127.0.0.1:8000/api/v1/analyze
```

Hoje é possível instalar/validar o contrato, sem servidor:

```powershell
py -3.14 -m venv .venv-api
.\.venv-api\Scripts\python.exe -m pip install -r requirements-api.txt pytest openapi-spec-validator
.\.venv-api\Scripts\python.exe scripts/export_openapi.py
.\.venv-api\Scripts\python.exe -m pytest tests/test_api_contract.py tests/test_integration_contract.py -q -p no:cacheprovider
```

Instalação científica original fica separada. Não criar de novo um ambiente existente.
Compatibilidade observada e fontes: [compatibility.md](compatibility.md).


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
