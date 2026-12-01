# AI Fitness Coach

Você grava um vídeo curto de um exercício e o sistema diz **qual exercício é** e **quantas
repetições** foram feitas, com dicas simples para melhorar a próxima gravação. Reconhece
**agachamento, rosca bíceps e polichinelo**, a partir de vídeos de celular (MP4 do Android,
MOV do iPhone). Projeto acadêmico: não avalia a técnica do movimento nem substitui um profissional.

## Rodar em 3 passos

Requisitos: Python 3.14 e Node 22 ou mais novo. O clone já inclui os modelos.

```powershell
py -3.14 -m venv .venv-api
.\.venv-api\Scripts\python.exe -m pip install -r requirements.txt -r requirements-api.txt
.\.venv-api\Scripts\python.exe scripts\run_demo.py
```

1. Instale as dependências (as duas primeiras linhas).
2. Rode `scripts\run_demo.py`: ele gera o app, sobe a análise real e mostra um endereço e um **QR code**.
3. Abra o endereço no navegador do notebook ou aponte o celular (na mesma rede Wi-Fi) para o QR code.

Passo a passo para o dia da apresentação, firewall do Windows e plano B com hotspot:
[docs/demo.md](docs/demo.md).

## Treino ao vivo (beta)

A página **Ao vivo** (`#/ao-vivo`) usa a câmera do notebook ou do celular: reconhece o exercício,
conta as repetições durante a série e lista as séries ao final.

```powershell
.\.venv-api\Scripts\python.exe -X utf8 scripts\run_demo.py --https
```

- `--https` é necessário para o celular liberar a câmera (certificado próprio: toque em
  "Avançado" e continue). No próprio notebook, `http://localhost` também funciona.
- **Como usar:** de frente para a câmera, corpo inteiro no quadro. Fique **parado ~3 s entre as
  séries**: é assim que o sistema separa uma série da outra.
- **Como funciona:** a série começa quando você se mexe e é reanalisada a cada 1 s com o mesmo
  pós-pose do upload (RF v1 e contador v2). A contagem vale desde o início do movimento. Séries sem
  nenhuma repetição contada (ex.: andar) não entram na lista. Detalhes: [docs/live_contract_v1.md](docs/live_contract_v1.md).
- **Variáveis de ambiente (opcionais):**

| Variável | Padrão | Efeito |
|---|---|---|
| `LIVE_REST_THRESHOLD` | `0.045` | limiar de "parado" (ruído da webcam parada: 0,018–0,038) |
| `LIVE_ENTER_REST_SECONDS` | `3.0` | tempo parado (com a janela de 1 s) para fechar a série; o calibrado é 2,0 |
| `LIVE_REQUIRE_COUNT` | `1` | `0` mantém séries sem repetição contada |
| `LIVE_GATE` | `0` | `1` liga o filtro de exercício ao fechar a série (`models/exercise_gate_v1/`) |
| `LIVE_SEGMENTER` | `0` | `1` (com `LIVE_GATE=1`) liga o segmentador exercício × repouso |
| `LIVE_GATE_MODEL` | — | caminho de outro modelo de filtro (ex.: `models/exercise_gate_v2/gate_v2.joblib`) |
| `LIVE_LLM_FEEDBACK` | `1` | `0` desliga o feedback experimental do LLM por série (só funciona com o LLM configurado no `.env`; envia ao LLM só estatísticas de ângulos, nunca imagens) |
| `LIVE_DEBUG` | `0` | `1` registra, a cada 0,5 s, movimento, estado e a decisão do contador |

O filtro e o segmentador funcionam nos vídeos do MM-Fit (12 de 15 séries certas e 5 falsas em
w17 + w12), mas **não generalizaram para a webcam** no teste de 30/11: a probabilidade oscilou no
agachamento. Por isso ficam desligados por padrão. O **gate v2**, retreinado com MM-Fit + Mendeley
([relatório](docs/reports/exercise_gate_v2.md)), melhorou no teste do Mendeley, mas na webcam também
piorou o ao vivo: no agachamento as janelas ficaram inválidas por vários segundos e a série não abriu.

## Como funciona

```mermaid
flowchart LR
    A[Vídeo] --> B[Poses<br/>MediaPipe]
    B --> C[Grade de 30 Hz]
    C --> D[9 medidas<br/>por quadro]
    D --> E[Janelas de 1 s<br/>36 features]
    E --> F[Random Forest]
    F --> G[Votação<br/>das janelas]
    G --> H[Contador de<br/>repetições]
    H --> I[Exercício,<br/>repetições e dicas]
```

O vídeo vira 33 pontos do corpo por quadro; ângulos e distâncias formam o que o Random Forest
usa para reconhecer o exercício em cada janela de 1 s, e a maioria das janelas decide o exercício.
Um contador próprio acompanha o ciclo do movimento (posição inicial, ida e volta) para contar.
As dicas na tela vêm de regras fixas sobre o que o sistema observou; não há modelo de linguagem.

## Resultados

| Avaliação | Resultado | Denominador |
|---|---|---|
| Experimento original (teste reservado, pessoas não vistas no treino) | **79/82 janelas, 96,34%**, macro-F1 **0,9596** | 82 janelas de teste |
| RA-17: vídeos reamostrados a 30 FPS | Identidade **57/57** resultados iguais à referência | 57 recortes de desenvolvimento |
| RA-17: menor cadência aprovada | **15 FPS** (classe 51/53, contagem dentro de ±1 em 44/44) | 53 recortes conclusivos |
| Avaliação externa com celulares de pessoas fora do MM-Fit | **em andamento** | [protocolo](docs/reports/external_eval_protocol_v1.md) |

Adendo da RA-17: a variante de 25 FPS ficou abaixo do limiar de classe (50/53) em parte porque a
reamostragem perde a janela final dos recortes; nas janelas comparáveis, mudou 1 previsão em 150.
Detalhes em [docs/reports/ra17_fps_validation_v1.md](docs/reports/ra17_fps_validation_v1.md#adendo-janela-final-e-interpretação).
Os números do experimento original vêm de recortes curtos do conjunto MM-Fit e não provam
desempenho em vídeos de celular; por isso a avaliação externa ainda é necessária.

## Limitações

- Só reconhece três exercícios. Qualquer outro movimento será classificado como um deles ou recusado.
- Funciona melhor com **o corpo inteiro no quadro, uma pessoa, um exercício por vídeo, de 5 a 20 s**,
  começando e terminando parado. Grave de frente ou na diagonal: de perfil, a Etapa 2 mostrou que
  quase nenhuma janela é válida.
- Não diz se a técnica está certa ou errada; só reconhece o exercício e conta repetições.
- Vídeos de celular ainda não foram avaliados de forma cega: o teste externo está em andamento.
- A contagem pode não ser possível em alguns vídeos; nesse caso o app avisa e explica o que ajustar.
- Aceita MP4 e MOV de até 100 MB e 30 s, a partir de 15 imagens por segundo. A análise leva de
  alguns segundos a cerca de 1 minuto, no notebook.

## Experimentos e modelos treinados

| Experimento | Relatório | Modelos |
|---|---|---|
| CNN 1D × Random Forest | [cnn_vs_rf_v1](docs/reports/cnn_vs_rf_v1.md), [rf_overlap_v1](docs/reports/rf_overlap_v1.md) | regeneráveis com `scripts/train_cnn.py` e `scripts/train_rf_overlap.py` |
| Filtro de exercício e segmentador (ao vivo) | [exercise_gate_v1](docs/reports/exercise_gate_v1.md), [exercise_segmenter_v1](docs/reports/exercise_segmenter_v1.md) | `models/exercise_gate_v1/` |
| Etapa 1: dados (teste grande do MM-Fit, Mendeley com 26 pessoas) | [etapa1_dados_v2](docs/reports/etapa1_dados_v2.md) | — |
| Etapa 2: RF v2 e CNN v2 com mais pessoas | [etapa2_modelos_v2](docs/reports/etapa2_modelos_v2.md) | `models/experiments/etapa2_v2/` (com `manifest.json` e sha256) |

- **O produto continua com o RF v1** (`models/stage5_1/rf_v1`), pelo critério congelado da Etapa 2.
  Achado da Etapa 2: **de perfil, praticamente nenhuma janela é válida** (os sinais usam os dois
  lados do corpo); grave de frente ou na diagonal.
- **Dados não são versionados** (vários GB e licenças próprias). Para reproduzir: baixe o MM-Fit e o
  Mendeley ("A Multi-View Raw Video Dataset of Seven Fitness Exercises", DOI 10.17632/kgbb3yn47p.2,
  CC BY 4.0) e rode os scripts de extração (`scripts/extract_full_workouts.py`,
  `scripts/extract_mmfit_test_reserved.py`, `scripts/download_mendeley_v2.py`,
  `scripts/prepare_mendeley_v2.py`). Os protocolos congelados ficam em `docs/experiments/`.
- **CNN:** ambiente separado, `py -3.14 -m venv .venv-cnn` e `pip install -r requirements-cnn.txt` (torch CPU).
- **Regra dos testes reservados:** os participantes 4, 7 e 9 do MM-Fit e as 6 pessoas de teste do
  Mendeley (`split.json`) só são usados na fase de teste, uma vez, com tudo congelado antes.

## Estrutura do repositório

| Pasta | Conteúdo |
|---|---|
| `frontend/` | App web (React + TypeScript), área do Emersom. |
| `src/api/` | API FastAPI (`/api/v1`) e envio de vídeos. |
| `src/pipeline/`, `src/models/`, `src/pose/`, `src/features/`, `src/counting/` | Análise: poses, medidas, classificação e contagem. |
| `scripts/` | Utilitários, incluindo `run_demo.py`. |
| `models/` | Random Forest congelado (produto), modelo de pose, filtro/segmentador do ao vivo e modelos da Etapa 2. |
| `app/` | Protótipo Streamlit preservado. |
| `docs/` | Documentação e relatórios. `data/` e vídeos ficam só no computador local. |
| `tests/` | Testes automatizados. |

## Documentos

- [Demonstração no notebook e celulares](docs/demo.md)
- [Treino ao vivo: contrato e regras](docs/live_contract_v1.md)
- [Contrato da API](docs/api_contract.md) e [OpenAPI](docs/openapi.json)
- [Arquitetura](docs/architecture.md) e [guia da API](src/api/README.md)
- [Contagem de repetições](docs/counting_refinement_v2.md) e [inferência em vídeo](docs/video_inference.md)
- [Validação por FPS (RA-17)](docs/reports/ra17_fps_validation_v1.md) e [teste com celulares](docs/reports/mvp_1_0_phone_smoke_v1.md)
- [Protocolo da avaliação externa](docs/reports/external_eval_protocol_v1.md)
- [Roadmap](docs/roadmap.md), [versão 1.0](docs/releases/1.0.md) e [checklist final](docs/mvp_final_validation_checklist.md)
- [README histórico das etapas anteriores](docs/history/README_historico.md)

## Testes

```powershell
.\.venv-api\Scripts\python.exe -m pip install -r requirements-api-dev.txt
.\.venv-api\Scripts\python.exe -m pytest tests -q
cd frontend; npm ci; npm run typecheck; npm test; npm run build
```
