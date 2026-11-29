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
  começando e terminando parado. Na rosca, grave de lado.
- Não diz se a técnica está certa ou errada; só reconhece o exercício e conta repetições.
- Vídeos de celular ainda não foram avaliados de forma cega: o teste externo está em andamento.
- A contagem pode não ser possível em alguns vídeos; nesse caso o app avisa e explica o que ajustar.
- Aceita MP4 e MOV de até 100 MB e 30 s, a partir de 15 imagens por segundo. A análise leva de
  alguns segundos a cerca de 1 minuto, no notebook.

## Estrutura do repositório

| Pasta | Conteúdo |
|---|---|
| `frontend/` | App web (React + TypeScript), área do Emersom. |
| `src/api/` | API FastAPI (`/api/v1`) e envio de vídeos. |
| `src/pipeline/`, `src/models/`, `src/pose/`, `src/features/`, `src/counting/` | Análise: poses, medidas, classificação e contagem. |
| `scripts/` | Utilitários, incluindo `run_demo.py`. |
| `models/` | Random Forest congelado e modelo de pose. |
| `app/` | Protótipo Streamlit preservado. |
| `docs/` | Documentação e relatórios. `data/` e vídeos ficam só no computador local. |
| `tests/` | Testes automatizados. |

## Documentos

- [Demonstração no notebook e celulares](docs/demo.md)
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
