# RA-08 — React, FastAPI e pipeline real

A FastAPI chama `src.pipeline.analyze_video()` (RA-05) no worker que possui
o MP4 temporário. A validação de duração da RA-07 usa OpenCV antes da análise.
O pipeline faz uma passagem de MediaPipe, usa o RF congelado com 36
características por janela e aciona o contador v2 com as mesmas poses.
A resposta mantém os oito campos de `AnalysisResult`, com `confidence: null`
e `repetitions: null` quando a contagem é indisponível.

Na inicialização em modo real, a API reutiliza o carregador da RA-03 para
conferir bibliotecas, esquema, versões e integridade do RF e do Pose Landmarker.
Consulte `GET /api/v1/health`. Se `engine_available` for `false`, confira o
provisionamento e reinicie a API. A RA-05 ainda valida o bundle ao analisar
cada vídeo. Uma falha posterior de disponibilidade também desabilita o motor.

| Situação | Resposta |
| --- | --- |
| Upload válido e classificação definida | 200, `X-Analysis-Mode: real` |
| Motor ausente ou incompatível | 503 `MODEL_UNAVAILABLE` |
| Vaga única ocupada | 503 `SERVICE_BUSY` |
| MP4 inválido, FPS ou timestamps incompatíveis, análise inconclusiva | 422 com código específico, como `UNSUPPORTED_FPS` ou `INSUFFICIENT_POSE` |
| Falha interna ou falha do SDK de pose | 500 com mensagem pública |
| Demonstração selecionada explicitamente | `X-Analysis-Mode: demo` e resultado rotulado |

O upload aceita MP4 ou MOV de até 100 MiB e 30 s. O motor real usa PTS verificáveis
e uma grade de pose de 30 Hz. Aceita FPS constante ou variável a partir de
15 FPS medidos. `TEMPORAL_MODE=strict` ativa a regra original de 30 FPS CFR.
O multipart e a cópia temporária são fechados em
sucesso ou erro. Se a tarefa HTTP for cancelada durante o trabalho, a vaga e
os arquivos aguardam o worker terminar antes da limpeza. O timeout do cliente
não interrompe a inferência nativa em andamento.

## Provisionamento

Use um único ambiente Python para as dependências científicas e HTTP do
[guia da API](../src/api/README.md). A avaliação abaixo usou Windows x64,
Python 3.14.7, NumPy 2.5.4, MediaPipe 1.2.3, scikit-learn 1.9.0,
Node 24.19.0 e Chromium 145.0.7632.6.

Clone o repositório, instale os requisitos do guia da API e inicie o servidor.
O clone inclui o bundle congelado com `artifact_receipt.json` e o Pose
Landmarker. Confira a proveniência antes de carregar um Joblib. O hash do
modelo de pose identifica os bytes do [recibo oficial](models/pose_landmarker_full_official.json),
mesmo se o alias upstream mudar. O modelo é distribuído sem modificações sob a
[licença Apache 2.0](../models/pretrained/LICENSE-APACHE-2.0.txt).

| Arquivo | SHA-256 |
| --- | --- |
| `models/stage5_1/rf_v1/random_forest.joblib` | `fe74bece36c79d29e397fe7344f0977b40aa88d27f283a41c6991fabfc35e359` |
| `models/stage5_1/rf_v1/feature_schema.json` | `c36e522bd39c5e83683c20e8e7fe7f23e4e9696389731ba187cd414b231be321` |
| `models/pretrained/pose_landmarker_full_float16_official.task` | `4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad` |
| `docs/experiments/stage5_1_v1.json` | `40079661ac14ff48fca69a3aa8883e06d59f7618fc46042109d65517eb44a899` |

## Verificação ponta a ponta

Foi usado o recorte de desenvolvimento w12, frames 6026–6145, participante
3 do grupo de validação. O MP4 de referência tem SHA-256
`86774536a06ddd83390a374a0520497f8954b482a1049495dd9e000eac7ce75c`.
O Chromium headless abriu a tela React em viewport móvel de 390 × 844, fez o
upload multipart, recebeu 200 com cabeçalho `real` e exibiu **Agachamento,
2 repetições** e confiança **Indisponível**. A resposta registrou 120
quadros, 4 s de vídeo, oito campos e o aviso de contagem preliminar. O
clipe usa MP4V. A prévia falhou no Chromium utilizado, e a tela ainda
permitiu enviar e analisar o arquivo.

| Caso local | HTTP | Tempo observado | Tempo de RA-05 no servidor |
| --- | ---: | ---: | ---: |
| Upload pelo navegador | 200 | 6,02 s até a resposta, 6,10 s até exibir o resultado | 5,70 s |
| Mesmo clipe em cliente HTTP, após o navegador | 200 | 5,74 s | 5,61 s |
| Vídeo preto de 2 s | 422 `INSUFFICIENT_POSE` | 2,37 s | 2,32 s |
| MP4 inválido | 422 `INVALID_VIDEO` | 43 ms | — |
| Arquivo de teste a 25 FPS, no motor RA-08 original | 422 `UNSUPPORTED_FPS` | 49 ms | 10 ms até rejeição |
| Primeiro upload, com segundo concorrente | 200 | 4,99 s | 4,84 s |
| Segundo upload, com a vaga ocupada | 503 `SERVICE_BUSY` | 20 ms | — |
| MP4 válido sem bundle na worktree | 503 `MODEL_UNAVAILABLE` | 324 ms | — |

O health respondeu em 3,21 ms durante a análise concorrente. O diretório de
temporários ficou sem uploads após cada caso. O working set do processo
Uvicorn, amostrado a cada 50 ms, passou de **193 MiB** após inicializar o
motor a um máximo observado de **366 MiB** na sequência de testes. Os
tempos de servidor vêm do log `pipeline_real_ms`, medido em torno da fachada
RA-05. São medidas pontuais em loopback, para este clipe curto, sem estimativa
de desempenho para uploads de 30 s ou para outra máquina.

O teste automatizado abaixo repete o caso de sucesso com a composição real
da API e o recorte com o hash acima:

```powershell
$env:RA08_W12_REFERENCE_CLIP = "C:\caminho\w12_reviewed_squat.mp4"
.\.venv-api\Scripts\python.exe -m pip install -r requirements-api-dev.txt
.\.venv-api\Scripts\python.exe -m pytest tests/test_api_http.py -q -p no:cacheprovider
```

Passaram 435 testes científicos e de Streamlit, 86 de API e contratos
(incluindo o recorte real) e 18 do React. Os dois módulos de API foram
ignorados no ambiente científico e executados no ambiente combinado.
`pip check` passou nos dois ambientes, e o React passou no typecheck e build.

## Primeiro upload pelo celular

A integração está pronta para um primeiro teste controlado em rede local.
Grave de **5 a 20 segundos**, com uma pessoa e o corpo inteiro no quadro,
fazendo um exercício. Use MP4 ou MOV de **15 FPS medidos ou mais**, constante
ou variável. O limite é de 30 s e 100 MiB. Se o navegador não reproduzir a
prévia de um vídeo do iPhone, você ainda pode enviá-lo para análise.
Registre o modelo do celular, a orientação e os avisos da análise.

Para o teste, escolha o IP privado do computador na mesma rede Wi-Fi do
celular. Em um terminal, configure a API para esse IP. Em outro, configure
o React para chamar a API pelo mesmo IP:

```powershell
# Terminal da API, na raiz
$ipLocal = "192.168.1.10"  # Substitua pelo IP privado real do computador
$env:API_HOST = $ipLocal
$env:API_CORS_ORIGINS = "http://${ipLocal}:5173"
$env:ANALYSIS_MODE = "real"
.\.venv-api\Scripts\python.exe -m src.api.main
```

```powershell
# Terminal React, dentro de frontend, depois de npm ci
$ipLocal = "192.168.1.10"
$env:VITE_API_BASE_URL = "http://${ipLocal}:8000/api/v1"
$env:VITE_ANALYSIS_MODE = "real"
npm.cmd exec -- vite --host $ipLocal --port 5173 --strictPort
```

Abra `http://<IP-do-computador>:5173/#/analise` no celular. Teste em rede
privada de confiança e confira se o navegador consegue alcançar as portas
5173 e 8000. O teste em aparelho físico e a avaliação com um vídeo externo
ao MM-Fit permanecem pendentes. A contagem v2 continua preliminar: 4/9
contagens exatas nos recortes de referência, com cinco divergências e sem
validação externa independente.
