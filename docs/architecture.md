# Arquitetura do AI Fitness Coach

## Integração local da Etapa 5.4

O Streamlit usa a fachada `src.pipeline.analyze_video`. A RA-03 valida os
artefatos e executa uma passagem MediaPipe pelo MP4. Máscaras e nove atributos XY
por frame alimentam tanto a agregação de 36 atributos por janela para o Random
Forest quanto o contador v2, acionado após a maioria estrita. O frontend recebe
`AnalysisResult`. Janelas, votos, eventos e tempos ficam nos diagnósticos Python.
Veja o [diagrama e a auditoria da RA-05](pipeline_analysis.md).

O React está na branch `codex/em-06-react-foundation`. O cliente multipart espera
as rotas e o cabeçalho de modo previstos na arquitetura REST. As rotas e a
ligação ao pipeline fazem parte de RA-07 e RA-08.

## Histórico — arquitetura v1.0, 16/11/2026

Fonte principal e hash registrados em [workspace_audit.md](workspace_audit.md).
Um repositório Python, três componentes lógicos: Modelo ML, Backend e Frontend.
Não é necessária API HTTP no MVP. Streamlit importa apenas a fachada pública.

| Componente | Responsável | Local e estado atual |
| --- | --- | --- |
| Frontend | Emersom | `app/main.py`: entrada provisória; produto EM-01 a EM-05 ainda planejado. |
| Dados/pose/features | Rafael | `src/data/`, `src/pose/`, `src/features/`: módulos científicos existentes. |
| ML | Rafael | `src/models/`: treinamento/inferência pendentes RA-02/03. |
| Contagem | Rafael | `src/counting/`: contadores pendentes RA-04, distintos da classificação. |
| Orquestração | Rafael | `src/pipeline/`: contrato/fachada preliminares; pipeline real pendente RA-05. |
| Reporting | Rafael | `src/reporting/`: relatórios científicos existentes; resposta final via AnalysisResult. |
| Contrato/testes/integração | Ambos | Revisão compartilhada, RA-06 e EM-04. |

```text
Online futuro:
MP4 temporário -> src.pipeline.analyze_video -> validação/OpenCV
  -> MediaPipe -> qualidade/máscaras -> features XY/janelas
  -> Random Forest -> contador temporal -> AnalysisResult -> Streamlit

Offline existente e futuro:
MM-Fit -> seleção/revisão -> poses/features -> divisão por participante
  -> [RA-01: congelar elegíveis] -> [RA-02: treinar/avaliar/salvar]
  -> [RA-03: inferência sem retreinar]

Preparação atual da UI:
src.pipeline.demo.analyze_video_demo -> AnalysisResult sintético + DEMONSTRAÇÃO
src.pipeline.analyze_video -> erro BACKEND_NOT_READY, sem fallback para demo
```

Contrato e exemplos em [integration_contract.md](integration_contract.md).
Features existentes têm nove atributos XY/frame e 36 agregados/janela. A camada
após revisão parcial contém 236 completas, 10 candidatas adicionais com NaN e 30
incertas, não métricas do classificador. RA-01 deve concluir ampliação/revisão antes
do congelamento; a divisão histórica por participante não é alterada nesta preparação.

Modelo externo de pose em `models/pretrained/` não é o Random Forest. Código de ML
fica em `src/models/`; binários/dados ficam locais e suas proveniências leves ficam
versionadas. Novos componentes reutilizam os módulos científicos; a UI não importa
internos de MediaPipe, modelos, geometria ou contagem. Veja os [tickets](tasks/README.md).

O plano v1.0 inclui contagem no fluxo de entrega, ampliando o MVP inicial abaixo.
Os módulos de extração/features e processamento já existem, embora o texto inicial
os descreva como futuros. Os registros anteriores são mantidos para rastrear decisões.

## Histórico — plano inicial preservado

### Visão geral

A arquitetura organiza o AI Fitness Coach em três módulos lógicos. Esta descrição é um plano; os diretórios ainda não contêm implementações desses módulos.

| Módulo | Diretórios | Responsabilidade |
| --- | --- | --- |
| Interface | `app/` | Receber entrada local, iniciar a análise e apresentar a resposta. Streamlit é uma opção planejada. |
| IA | `src/data/`, `src/pose/`, `src/features/`, `src/models/` | Preparar entradas, estimar poses, gerar características e classificar o exercício. OpenCV, MediaPipe e scikit-learn são tecnologias planejadas. |
| Resposta | `src/reporting/` | Converter a saída da IA e os avisos de qualidade em informações compreensíveis. |

`src/counting/` fica reservado à futura contagem de repetições, fora do MVP inicial. A interface deverá chamar a lógica de IA, sem conter o algoritmo de classificação ou iniciar treinamento durante a análise.

## Fluxo de inferência: analisar um vídeo novo

```text
Vídeo local recebido pela interface
  -> validação e leitura de frames (data)
  -> extração de pose e controle de pontos ausentes (pose)
  -> características por trecho/janela temporal (features)
  -> transformações e classificador já treinados (models)
  -> classe prevista ou aviso de análise inviável
  -> formatação da resposta (reporting)
  -> apresentação pela interface (app)
```

A seleção de frames, o tamanho das janelas, as características e a estratégia de agregação ainda serão definidos. O pipeline deverá preservar a ordem temporal. Falta de pose ou vídeo inválido deverá gerar um estado explícito; não se deve produzir uma classificação como se a entrada fosse válida.

## Fluxo de treinamento: produzir e avaliar o classificador

```text
MM-Fit obtido em etapa futura -> data/raw/
  -> inspeção das modalidades, rótulos, licença e participantes
  -> definição de treino, validação e teste sem vazamento
  -> extração/preparação de poses e características
  -> dados derivados em data/processed/
  -> ajuste de transformações e classificador apenas no treino
  -> escolha de configuração usando validação
  -> avaliação final em teste separado
  -> artefatos reais em models/ e registro de métricas/metadados
```

Quando implementados, comandos em `scripts/` coordenarão essas etapas usando o código de `src/`. A exploração documental confirmou vídeos RGB e formatos declarados de poses, mas sua adequação e o alinhamento dos arquivos reais ainda precisam ser verificados. O carregamento será adaptado às modalidades realmente disponíveis; veja [dataset.md](dataset.md).

Participantes ou sessões devem ser separados antes de formar janelas, conforme os metadados permitirem. Janelas sobrepostas ou frames de um mesmo vídeo não devem aparecer simultaneamente no treino e no teste. Normalização e outras transformações que aprendem parâmetros devem ser ajustadas somente com o conjunto de treino.

## Separação entre treinamento e inferência

| Aspecto | Treinamento | Inferência |
| --- | --- | --- |
| Entrada | Dados rotulados e divisão definida. | Vídeo novo, sem exigir rótulo. |
| Ação | Ajustar e avaliar o classificador e as transformações. | Aplicar transformações e classificador salvos. |
| Saída | Artefatos, métricas e metadados reais. | Resultado do vídeo e avisos de qualidade. |
| Frequência | Quando dados ou configuração mudarem. | A cada solicitação de análise. |

Ambos os fluxos deverão compartilhar a definição das características, sua ordem, normalização e mapeamento de classes. O artefato futuro deverá registrar as versões das dependências e a configuração utilizada. Na ausência de um artefato válido, a análise deverá indicar que é necessário treinar o classificador, sem gerar previsões fictícias.

## Código, dados e artefatos

- `src/models/` armazena código; `models/` armazena arquivos gerados pelo treinamento.
- `src/data/` armazena código; `data/raw/` e `data/processed/` armazenam dados locais.
- `tests/` verifica o ambiente e a inspeção com arquivos sintéticos temporários.
- `docs/` registra requisitos e decisões; `scripts/inspect_dataset.py` inspeciona arquivos locais sem integrar o pipeline de treinamento ou inferência.

Os dados originais são preservados, e os derivados ficam separados. O `.gitignore` mantém dados, vídeos e artefatos fora do Git. Há 21 CSVs e o vídeo w16 locais. A inspeção usa NumPy para consultar arrays e OpenCV em `scripts/inspect_video.py` para metadados/prévias de vídeo. Os exemplos internos das três classes foram revisados, mas o alinhamento temporal das fronteiras continua pendente; veja [dataset.md](dataset.md). Não há extração de pose, modelo, métricas de classificação, interface ou configuração de GPU.

Na Etapa 2.4, `src/data/selection.py` passou a validar a seleção de trechos, enquanto `scripts/review_alignment.py` gera materiais de revisão locais. O manifesto leve em `docs/manifests/` preserva as anotações originais e separa candidatos de decisões humanas. Apenas entradas explicitamente aprovadas são devolvidas por `approved_segments`: três no manifesto v2, após revisão do usuário. Essa porta deverá ser consultada pela futura extração de poses, preservando a ressalva de mãos fora do enquadramento no polichinelo. Contagens de repetições não são atribuídas às seleções parciais.
