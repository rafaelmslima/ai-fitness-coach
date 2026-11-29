# README histórico

Conteúdo do README raiz até a Frente E (29/11/2026), preservado sem alterações. O README atual está em [../../README.md](../../README.md).

---

# AI Fitness Coach

Repositório privado: [rafaelmslima/ai-fitness-coach](https://github.com/rafaelmslima/ai-fitness-coach).
Veja o [estado da publicação e acesso do time](../github.md).

## Entregas do produto — prioridade MVP 1.0

**1.0:** inferência dos três exercícios, contagem, pipeline, FastAPI, React, avaliação
externa e entrega acadêmica. O RF já treinado não tem classe de repouso. Os resultados
originais de teste (96,34%/macro-F1 0,9596) não são métricas de atividade/repouso.

**2.0, futura:** detector atividade/repouso, classificação hierárquica preservando o
RF original, avaliação da cascata e dashboard temporal. Só começa após o MVP entregue;
RA-09..12 e EM-12 não bloqueiam a versão 1.0. Baixa qualidade continua inconclusiva.

- [Roadmap por versão](../roadmap.md), [gate 1.0](../releases/1.0.md) e [plano 2.0](../releases/2.0.md).
- [Backlog/URLs](../tasks/README.md), [dependências estruturadas](../releases/release_plan.json) e [registro da decisão](../adr/0003-product-release-boundaries.md).

A numeração “arquitetura v2.0” nas seções históricas abaixo descreve a revisão da
stack React/FastAPI, que integra o produto 1.0. Não confundir com a evolução de dois
modelos do produto 2.0. Esta tarefa não implementa nem treina esse segundo modelo.

## Estado da integração do MVP 1.0

Evolução adotada: **React + TypeScript + Vite** em frontend/ e **FastAPI + Python 3.14**
em src/api/, preservando o pipeline científico e o protótipo Streamlit em app/.
O React tem upload, prévia e resultados. A FastAPI valida o upload e,
pela fachada Python, chama o mesmo motor que o Streamlit usa. O modo real
carrega o Random Forest congelado e o Pose Landmarker versionados no Git.

O upload aceita MP4 de até **30 s** e **100 MiB**, com FPS constante ou
variável a partir de **15 FPS medidos**. O motor usa os timestamps do vídeo para
ajustar as poses à grade de 30 Hz. A validação interna preservou exatamente os
57 resultados de referência em 30 FPS. A variante de 25 FPS ficou abaixo do
limiar de classe após perder a janela final dos recortes. Nas janelas
comparáveis, mudou uma previsão em 150. [Adendo RA-17](../reports/ra17_fps_validation_v1.md#adendo-janela-final-e-interpretação)

### Rodar em três passos

1. Clone o repositório e entre em `ai-fitness-coach`. O clone inclui os modelos.
2. Na raiz, instale e inicie a API com Python 3.14.

   ```powershell
   py -3.14 -m venv .venv-api
   .\.venv-api\Scripts\python.exe -m pip install -r requirements.txt -r requirements-api.txt
   .\.venv-api\Scripts\python.exe -m src.api.main
   ```

3. Em outro terminal, inicie o React com Node 24 e abra
   [a tela local de análise](http://127.0.0.1:5173/#/analise).

   ```powershell
   cd frontend
   npm.cmd ci
   npm.cmd run dev
   ```

O health da API em `127.0.0.1:8000/api/v1/health` informa
`engine_available: true` quando o motor real está pronto. O Streamlit usa
a porta 8501. [Guia da API](../../src/api/README.md) · [Smoke final](../reports/mvp_1_0_smoke_2026_11_29.md)

- [Arquitetura e diagramas](../architecture.md) e [decisão ADR](../adr/0002-react-fastapi.md).
- [Contrato REST / OpenAPI](../api_contract.md), [guia web](../../frontend/README.md) e [UI/UX](../frontend_guidelines.md).
- [Roadmap e milestones](../roadmap.md), [19 tickets](../tasks/README.md) e [fluxo do time](../team_workflow.md).
- [Diagnóstico e verificações v2](../architecture_v2_audit.md), [compatibilidade](../compatibility.md).

O modo DEMONSTRAÇÃO é explícito. Dados científicos e vídeos permanecem
no ambiente local. O teste em celular físico, a avaliação externa e o
aceite conjunto estão no [checklist final](../mvp_final_validation_checklist.md).

## Histórico da preparação colaborativa — 16/11/2026

Workspace preparado para Rafael (ML + Backend) e Emersom (Frontend Streamlit), conforme
a arquitetura v1.0. **O Random Forest ainda não foi treinado e o pipeline online ainda
não está implementado.** A interface de produto será construída nos tickets EM-01 a EM-05.

- [Começar: ambiente Python 3.14 e Streamlit](../development.md).
- [11 tickets e dependências](../tasks/README.md).
- [Contrato frontend/backend e mock DEMONSTRAÇÃO](../integration_contract.md).
- [Fluxo de colaboração, branches e PRs](../team_workflow.md).
- [Auditoria inicial e preservação](../workspace_audit.md).
- [Primeiro commit e publicação segura](../publication.md).
- [Entrega e verificações finais](../workspace_preparation.md).

Emersom pode trabalhar sem dataset/modelo: em ambiente Python 3.14 novo, instale
`requirements-frontend.txt` e execute:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

Nesta máquina há `.venv-frontend` separado; veja o guia de desenvolvimento. A tela
atual é somente uma entrada provisória executável. Upload, layout final e resultados
continuam como tarefas de Emersom, sem implementação antecipada nesta preparação.

Contrato: `from src.pipeline import AnalysisResult, analyze_video`. A função real
retorna erro explícito `BACKEND_NOT_READY`. Para desenvolver a UI, use separadamente
`from src.pipeline.demo import analyze_video_demo`: cenários success/error/low_quality,
sempre rotulados DEMONSTRAÇÃO, sem confiança inventada. Não há API HTTP nesta versão.

Dados atuais: 69 segmentos/8 participantes/8.302 frames, 276 janelas. Após a
[revisão parcial](../reports/stage4_3_overlay_human_review_v1.md): 236 candidatas
completas, 10 candidatas adicionais com NaN e 30 incertas; 52 overlays novos ainda
pendentes. A ampliação 4.3.1 não é considerada concluída. Os relatos abaixo registram
etapas anteriores e são preservados como histórico científico.

## Histórico do projeto e das etapas anteriores

Projeto acadêmico de reconhecimento de exercícios físicos por vídeo, com desenvolvimento local em Python **3.14** e prazo previsto de **1 a 3 semanas**. Os exercícios iniciais são **agachamento, rosca bíceps e polichinelo**. O dataset planejado é o **MM-Fit**.

## Estado atual

Há 21 CSVs reais e o vídeo oficial `w16_rgb.mp4`, íntegros. O [manifesto v2](../manifests/w16_selection_v2.json) aprova três interiores parciais, um por classe, totalizando 360 frames (12 segundos); sete entradas permanecem pendentes. A Etapa 3.1 extraiu 33 landmarks por frame com MediaPipe Tasks, gerando dados numéricos e prévias. Houve detecção nos 360 frames, mas pontos fora da imagem exigem revisão visual: detecção não comprova precisão. Veja [os resultados](../dataset.md#etapa-31-extração-exploratória-de-poses) e o [guia de extração](../pose_extraction.md). Não há classificador treinado ou interface de produto.

A revisão visual do usuário aprovou os três overlays para engenharia exploratória, com ressalvas em agachamento/polichinelo, conforme [registro humano preservado](../reports/w16_pose_quality_human_review_v1.md). A **Etapa 3.2** acrescentou estatísticas, dez gráficos temporais e máscaras reversíveis, sem alterar landmarks. Veja o [relatório de qualidade](../reports/w16_pose_quality_analysis_v1.md) e a [política inicial](../pose_quality.md). Os novos gráficos/política começam com revisão pendente, separada da aprovação anterior dos overlays.

A **Etapa 3.3** registra a [revisão parcial de três gráficos](../reports/w16_quality_partial_review_v1.json), mantendo a avaliação integral pendente, e gera nove atributos XY por frame e 36 agregados por janela. São 360 frames e 12 janelas da mesma pessoa, com ausências preservadas por NaN/máscaras. Consulte o [guia de atributos](../features.md) e os [resultados observados](../reports/w16_features_analysis_v1.md). Não há treino ou métricas de classificação.

## Arquitetura planejada

O sistema terá três módulos:

1. **Interface:** recebe o vídeo e apresenta os resultados; ficará em `app/`.
2. **IA:** prepara dados, extrai poses e características e classifica exercícios; ficará em `src/data/`, `src/pose/`, `src/features/` e `src/models/`.
3. **Resposta:** transforma a classificação em uma saída compreensível; ficará em `src/reporting/`. `src/counting/` fica reservado para uma futura contagem de repetições.

OpenCV é usado para inspeção de vídeo e MediaPipe Tasks para extração exploratória de poses em CPU. Streamlit (interface) e scikit-learn (classificação) continuam para etapas futuras; não há configuração de CUDA ou GPU.

## Organização

| Diretório | Responsabilidade planejada |
| --- | --- |
| `app/` | Interface e coordenação das ações do usuário. |
| `src/data/` | Código para carregar, validar e preparar os dados. |
| `src/pose/` | Código para extrair pontos do corpo a partir dos frames. |
| `src/features/` | Atributos geométricos XY, máscaras por atributo e agregação temporal exploratória. |
| `src/models/` | Código de treinamento, avaliação e inferência do classificador. |
| `src/counting/` | Futura lógica de contagem de repetições. |
| `src/reporting/` | Formatação das respostas e dos resultados. |
| `scripts/` | Inspeção local do dataset; futuros comandos de preparação e avaliação. |
| `tests/` | Testes automatizados. |
| `docs/` | Requisitos e decisões de arquitetura. |
| `data/raw/` | Dados originais locais, sem alterações. |
| `data/processed/` | Dados derivados, poses e características preparadas. |
| `models/` | Modelos externos pré-treinados e futuros artefatos treinados; não contém código-fonte. |

As pastas vazias contêm `.gitkeep`, um arquivo marcador para permitir que o Git preserve a estrutura. Ele não implementa funcionalidades. Dados e modelos serão mantidos fora do versionamento.

## Preparar o ambiente local

Execute os comandos na raiz do projeto, no PowerShell do Windows. Use Python 3.14.

Para usar a análise real, clone o repositório e siga a instalação da [API](../../src/api/README.md)
e do [frontend](../../frontend/README.md). O clone já inclui o bundle do Random Forest e o Pose
Landmarker. Os hashes e os recibos estão no [guia de provisionamento](../ra08_integration.md#provisionamento).

Em uma nova cópia, **somente se `.venv/` ainda não existir**, crie o ambiente virtual:

```powershell
python --version
python -m venv .venv
```

Se a pasta já existir, reutilize-a e confira sua versão. Nesta máquina ela foi encontrada com Python 3.14.7. O ambiente virtual mantém as dependências do projeto separadas das de outros projetos.

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

Esses comandos usam diretamente o Python do ambiente, dispensando a ativação. Opcionalmente, ative-o com `.\.venv\Scripts\Activate.ps1` e use `python -m pytest -q`. Se a política do PowerShell impedir a ativação, os comandos diretos acima continuam válidos.

`requirements.txt` contém `pytest`, `numpy`, `opencv-contrib-python==5.0.0.93` e `mediapipe==1.2.3`. A variante contrib substitui `opencv-python`, pois MediaPipe a exige; mantenha somente uma distribuição OpenCV no ambiente. Ao atualizar um ambiente antigo que tenha `opencv-python`, remova esse pacote antes de instalar os requisitos (`python -m pip uninstall opencv-python`). O modelo externo `.task` é separado do pacote Python: origem, licença e SHA estão no [guia](../pose_extraction.md). NumPy e pytest ainda não estão fixados no arquivo; as versões testadas completas estão no relatório da execução.

## Testes

Na Etapa 3.1, **102 testes passaram** (71 anteriores e 31 novos); `pip check` passou. O teste de extração usa detector controlado e vídeo pequeno; separadamente, a execução real de 360 frames teve esquema, hashes e prévias auditados, com revisão humana da qualidade ainda pendente.

Na Etapa 3.2, **138 testes passaram** (102 anteriores e 36 novos); `pip check` passou. Os testes novos validam máscaras, diagnóstico temporal, esquema bruto, gráficos e registro manual de revisão. As aprovações visuais posteriores à extração permanecem em relatórios próprios.

Na Etapa 3.3, **179 testes passaram** (138 anteriores e 41 novos); `pip check` passou. Há testes de geometrias conhecidas, escala 1280×720, ausência, causalidade da referência corporal, máscaras, janelas/cobertura, timestamps, revisão parcial e preservação.

O pytest procura arquivos `test_*.py` e executa funções `test_*`. Os testes verificam Python 3.14, inspeção de dados e inspeção/prévias de vídeo usando arquivos temporários sintéticos pequenos. `tests/test_inspect_video.py` inclui um vídeo de 20 frames para conferir metadados, busca de frames e preservação do original. Uma condição `assert` falsa faz o teste falhar com uma mensagem explicativa. Os testes não medem reconhecimento de exercícios. A opção `-p no:cacheprovider` desativa apenas o cache entre execuções, evitando o aviso de permissão observado nesta máquina.

## Inspecionar dados locais

```powershell
.\.venv\Scripts\python.exe scripts/inspect_dataset.py data/raw
```

O script lista arquivos sem baixá-los. Para um CSV, mostra registros sem presumir cabeçalho; com `--mmfit-labels`, interpreta explicitamente as quatro colunas documentadas. Para `.npy`, informa dimensões e tipo dos dados usando mapeamento de memória somente de leitura. Vídeos têm somente nome/tamanho inspecionados. Veja [a investigação do MM-Fit e os exemplos de uso](../dataset.md).

Para metadados do vídeo real e leitura das anotações, sem presumir alinhamento:

```powershell
.\.venv\Scripts\python.exe scripts/inspect_video.py data/raw/mm-fit/w16/w16_rgb.mp4 --labels data/raw/mm-fit/w16/w16_labels.csv
```

O novo script informa FPS, frames, resolução e duração nominal. `--scan` audita toda a sequência; as prévias exigem uma hipótese explícita de origem das anotações e uma pasta nova. Gerar uma prévia não confirma automaticamente a sincronização.

Para conferir a seleção pendente e os arquivos de origem:

```powershell
.\.venv\Scripts\python.exe scripts/review_alignment.py validate --manifest docs/manifests/w16_selection_v2.json
```

`src/data/selection.py` valida o manifesto. `approved_segments` retorna apenas decisões humanas explícitas: três entradas no v2. O v1 foi preservado como histórico pendente. Repetições originais não são transferidas para janelas parciais. Os comandos para reproduzir imagens e relatório estão em [dataset.md](../dataset.md).

## Documentação e próximos passos

- [Requisitos e escopo](../requirements.md).
- [Fluxo e arquitetura](../architecture.md).
- [MM-Fit: fontes, organização, limitações e inspeção](../dataset.md).
- [Extração de poses: conceitos, comandos, esquema e revisão](../pose_extraction.md).
- [Qualidade das poses: estatísticas, critérios temporais, máscaras e revisão](../pose_quality.md).
- [Atributos XY: fórmulas, dependências, janelas, X/y e limites](../features.md).

Para extrair somente os três segmentos aprovados, com modelo oficial já disponível, use uma pasta nova:

```powershell
.\.venv\Scripts\python.exe scripts/extract_poses.py --output data/processed/poses/w16/nova_execucao
```

Antes de treinar, revise as prévias com esqueleto e os pontos problemáticos, defina características e o protocolo de avaliação por participante. As saídas exploratórias não resolvem todo o alinhamento do MM-Fit. Treinamento, avaliação de classificador, interface e resposta continuam para etapas posteriores.

## Versionamento

Na inspeção inicial, a pasta não era um repositório Git e não tinha remoto configurado.
Nesta preparação foi inicializado Git local em `main`, sem commit, staging ou remoto.
Nenhum push foi executado. Sem URL oficial não foi possível verificar a main remota.
Ao configurar um remoto, confira o estado do workspace e atualize a referência da
`main` antes de trabalhar, preservando alterações locais; siga o guia de publicação.

O `.gitignore` exclui ambientes virtuais, caches, dados, vídeos e modelos treinados. Ele evita a inclusão acidental de novos arquivos no Git; não criptografa os dados nem remove arquivos que já tenham sido versionados.
