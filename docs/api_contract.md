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

Health: `{"status":"ok","api_version":"v1","analysis_mode":"real","engine_available":false}`.
`engine_available` só será verdadeiro após validar modelo, esquema e pipeline; importar
FastAPI ou obter health 200 não comprova prontidão. Em demo, o motor real continua
indisponível. Exercícios: squats → Agachamento, bicep_curls → Rosca bíceps,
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
O corpo recebido em blocos tem teto de 50 MiB + 64 KiB para o envelope multipart.
O campo `file` tem teto próprio de 50 MiB, verificado também durante a cópia em
blocos. O parser aceita um arquivo. Nome e MIME são verificações iniciais.
A API verifica o cabeçalho MP4 e a decodificação da trilha de vídeo em OpenCV/FFmpeg.
Confere os frames reportados e os tempos observados, além da duração nominal
frames/FPS. Arquivos com metadados ou timestamps insuficientes são recusados.
Os 30 s se referem à trilha de vídeo. A cadência de 30 FPS CFR é uma condição
do modelo que será aplicada pelo pipeline real na RA-08.

A API cria `video.mp4` em um diretório temporário aleatório, fecha a escrita
antes de abrir o decodificador e libera o VideoCapture antes da limpeza.
O nome enviado só é usado para validar formato. O multipart e a cópia
temporária são fechados após sucesso ou falha. A entrada é somente upload de
vídeo. A API não serve `data/` ou `models/`.

| HTTP | Prefixo de mensagem | Situação |
| --- | --- | --- |
| 200 | Mensagem de sucesso | Classe disponível; contagem pode ser null. |
| 400 | EMPTY_UPLOAD | Arquivo vazio. |
| 413 | FILE_TOO_LARGE | Limite de bytes excedido. |
| 415 | UNSUPPORTED_FORMAT | Formato de upload não suportado. |
| 422 | INVALID_REQUEST / INVALID_VIDEO / VIDEO_TOO_LONG / INSUFFICIENT_POSE | Campo ausente, arquivo indecodificável, duração excedida ou pose insuficiente. |
| 503 | BACKEND_NOT_READY / MODEL_UNAVAILABLE / SERVICE_BUSY | Motor ausente/incompatível ou capacidade temporária indisponível. |
| 500 | INTERNAL_ERROR | Falha inesperada; mensagem genérica ao cliente e diagnóstico local. |

A API normaliza erros de upload e `RequestValidationError` do FastAPI para
`AnalysisResponse`. Falhas de rede,
HTML de proxy ou JSON incompatível são erros de transporte no frontend, sem fallback
para demo. Não retornar 200 para erro ou 202 como promessa de job inexistente.

## Modo real e demonstração

`ANALYSIS_MODE=real` é o padrão. Um upload válido retorna `503 BACKEND_NOT_READY`
até a integração RA-08. `ANALYSIS_MODE=demo` é uma escolha explícita para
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
    U->>F: Seleciona MP4
    F->>A: GET /api/v1/health
    A-->>F: mode e engine_available
    F->>A: POST /api/v1/analyze multipart
    A->>A: Validar e salvar temporário seguro
    opt Conexão do motor real na RA-08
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

O React usa 120 s como prazo do cliente. O prazo não interrompe por si só uma
decodificação ou inferência já em execução no servidor. RA-08 deve medir latência,
memória e concorrência com o motor real e decidir se é possível aproveitar a
decodificação da validação. Os tempos do pipeline Python sem HTTP são evidência
separada. A contagem v2 continua preliminar.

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
```

Exemplo real da RA-07 para um MP4 válido, com HTTP 503 e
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
  "message": "[BACKEND_NOT_READY] O motor real aguarda a integração da RA-08."
}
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
