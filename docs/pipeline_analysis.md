# Etapa 5.4 — Auditoria e integração RA-05

## Estado do GitHub em 23/11/2026

O remoto autenticado `origin` aponta para o repositório privado
[rafaelmslima/ai-fitness-coach](https://github.com/rafaelmslima/ai-fitness-coach).
A branch padrão `main` estava em `2ca1fd0`. A `main` local estava em
`4d7d0c0`, um commit à frente e nenhum atrás. Esse commit já estava publicado em
`origin/feature/em-01-streamlit`, com divergência 0/0 em relação ao HEAD local.
O workspace começou com nove arquivos rastreados modificados, 49 entradas não
rastreadas e nenhuma alteração staged. Entre elas estavam RA-03, RA-04, a ligação
preliminar à RA-05 e a correção local de reprodução do Streamlit.

| Branch remota | HEAD | Conteúdo |
| --- | --- | --- |
| `main` | `2ca1fd0` | Base principal e contrato Python preliminar |
| `feature/em-01-streamlit` | `4d7d0c0` | Streamlit de Emersom, EM-01 a EM-04 |
| `chore/architecture-v2` | `14d3445` | Tipos, OpenAPI e backlog REST |
| `docs/release-roadmap-1-2` | `06b109c` | Roadmap e validação pendente do contador |
| `codex/em-06-react-foundation` | `f758228` | Aplicação React de Emersom, sobre a branch do roadmap |

Havia dois PRs, ambos abertos e em rascunho. O [#20](https://github.com/rafaelmslima/ai-fitness-coach/pull/20)
propõe a arquitetura REST para a `main`. O [#26](https://github.com/rafaelmslima/ai-fitness-coach/pull/26)
propõe o roadmap sobre `chore/architecture-v2`. As branches Streamlit e React
não tinham PR associado na lista consultada.

Na branch React, cinco commits assinados por Emerson Nascimento (`nascvicent`)
adicionam a base React e o design system (`07b1738`), o novo layout e tema claro
(`e4586f3`), o upload e a prévia (`5246ccd`), os resultados (`854b131`) e os ajustes
de acessibilidade e responsividade (`f758228`).

## Frontend e fronteiras

| Superfície | Verificação | Pendência de integração |
| --- | --- | --- |
| Streamlit local | Página inicial, guia, upload de até 50 MiB, player, temporário, análise síncrona, cenários demo opt-in e apresentação de classe, contagem e avisos. A prévia local converte MP4V para WebM. | Revisar a entrega com Emersom e testar vídeos próprios. |
| React na branch remota | Vite/TypeScript com páginas Início, Análise e Componentes. Inclui seleção por arraste, prévia nativa, verificação de limite de tamanho/duração, limpeza de prévias e estado, painel e cliente REST. Em cópia isolada com Node 24.19.0, passaram 18 testes, typecheck e build. | Validar a jornada no navegador e testar reprodução dos codecs reais. A prévia React usa o player nativo sem a conversão do Streamlit. |
| REST | `src/api/contracts.py` e OpenAPI na branch de arquitetura. O cliente React envia `POST /api/v1/analyze` com multipart `file` e exige `X-Analysis-Mode: real\|demo`. A documentação prevê `GET /api/v1/health` e `GET /api/v1/exercises`. | RA-07 implementa rotas, limites, erros e CORS. RA-08 liga o MP4 temporário à RA-05 e valida o comportamento real via HTTP. |

O cliente React espera exatamente os oito campos da dataclass; chaves adicionais são
rejeitadas pelo validador atual. O adaptador REST deverá mapear códigos como
`UNSUPPORTED_FPS`, `NO_ELIGIBLE_WINDOWS` e `NO_STRICT_MAJORITY` para o status
HTTP e o tratamento visual acordados na RA-07/08. O frontend React tem modo real
por padrão e modo demo explícito, com prazo padrão de 120 s no cliente real.

Foram consultadas [RA-03](https://github.com/rafaelmslima/ai-fitness-coach/issues/3),
[RA-04](https://github.com/rafaelmslima/ai-fitness-coach/issues/4),
[RA-05](https://github.com/rafaelmslima/ai-fitness-coach/issues/5),
[RA-07](https://github.com/rafaelmslima/ai-fitness-coach/issues/12),
[RA-08](https://github.com/rafaelmslima/ai-fitness-coach/issues/13) e EM-01 a EM-11
(Issues #7–#11 e #14–#19). Todas estavam abertas na auditoria. Implementação
local ou branch existente é evidência de progresso. O aceite conjunto depende
de revisão, teste de uso e publicação dos componentes que hoje só existem localmente.

## Fluxo local

```mermaid
flowchart LR
    Video[MP4 local] --> Public[analyze_video]
    Public --> Validate[OpenCV valida leitura, FPS e timestamps]
    Validate --> Pose[MediaPipe em uma passagem]
    Pose --> XY[Máscaras e nove atributos XY por frame]
    XY --> Windows[Janelas de 30 frames e 36 atributos]
    Windows --> Forest[Random Forest e maioria estrita]
    Forest -->|Classe definida| Count[Contador v2]
    XY --> Count
    Forest -->|Inconclusivo| Result[AnalysisResult]
    Count --> Result
    Forest --> Diagnostics[Diagnósticos Python locais]
    Count --> Diagnostics
```

`analyze_video(video_path: str) -> AnalysisResult` lê um MP4 local, com 30 FPS
constantes e timestamps regulares. As janelas usam passo de 30 frames, máscara
de validade, cobertura mínima de 80% por atributo e a ordem congelada no esquema.
Somente janelas elegíveis votam. A classe vencedora precisa de mais da metade
dos votos. Com classe definida, o mesmo conjunto de atributos por frame,
timestamps e máscaras temporais alimenta o contador.

A resposta conserva `status`, `exercise`, `repetitions`, `confidence`,
`duration_seconds`, `processed_frames`, `warnings` e `message`. Ausências
viram `null` ao serializar. Contagem indisponível conserva a classe com
`repetitions=None`; zero é uma contagem observada. `confidence=None` permanece
até existir medida de confiança validada.

`src.pipeline.real_analysis.analyze_video_detailed` oferece diagnósticos para
uso técnico local. A RA-03 guarda janelas válidas e excluídas com seus motivos,
votos, concordância, arrays e hashes. O contador v2 guarda contagem por braço,
modalidade, instantes dos eventos, versão e parâmetros. Os tempos distinguem
validação do vídeo, artefatos, decodificação e pose, atributos, votação e contagem.
Uma futura exposição desses campos exige revisão conjunta e versão do contrato.

## Verificação local

Python 3.14.7, MediaPipe 1.2.3. A suíte completa passou com 431 testes e
`pip check` não encontrou conflitos. O upload foi exercitado por AppTest
com a análise real e a prévia WebM. O teste do Streamlit verificou o componente
e o processamento. A reprodução com clique em um navegador fica para a revisão
de uso com Emersom.

| Caso | Resultado | Frames | Janelas elegíveis | Tempo do pipeline |
| --- | --- | ---: | ---: | ---: |
| Recorte de validação w12 via Streamlit | Agachamento, 2 repetições | 120 | 4/4 | 9,10 s |
| Prévia w16 de desenvolvimento via Python | Rosca alternada, 2 repetições (1 por braço) | 120 | 4/4 | 4,26 s |
| Vídeo preto de 2 s | `INSUFFICIENT_POSE` | 60 | 0/2 | 1,85 s |
| MP4 inválido | `INVALID_VIDEO` | 0 | 0 | 0,41 s |
| MP4 a 25 FPS | `UNSUPPORTED_FPS` | 0 | 0 | 0,03 s |

Cada clipe de exercício recebeu quatro votos para a classe indicada. Foram
contadas uma inicialização do detector e 120 chamadas de pose por clipe.
O primeiro pipeline mediu 6,07 s em decodificação e pose, 0,13 s em qualidade
e atributos, 0,04 s em predição/votação e 0,007 s em contagem. O teste de upload
com prévia e AppTest levou 28,29 s de ponta a ponta. Os casos são medições
pontuais, com custo de carga e contexto de execução diferentes. O teste de
Streamlit precisou de um prazo maior que os 3 s padrão do AppTest.

Os hashes dos vídeos de entrada, Random Forest, esquema, Pose Landmarker,
manifesto congelado e código do contador permaneceram iguais antes e depois
da execução. Os resultados pontuais servem à verificação de integração. A
validação externa do contador continua pendente.

## Executar localmente

Com Python 3.14, dependências de `requirements.txt` e os artefatos locais
referenciados no [guia de inferência](video_inference.md):

```powershell
.\.venv\Scripts\python.exe -c "from dataclasses import asdict; from src.pipeline import analyze_video; import json; print(json.dumps(asdict(analyze_video(r'caminho\video.mp4')), ensure_ascii=False, allow_nan=False))"
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pip check
```

Para usar o Streamlit, instale também `requirements-frontend.txt` e rode
`python -m streamlit run app/main.py` no ambiente ativo. Abra o endereço local
mostrado no terminal e deixe a demonstração desmarcada para testar o motor real.

## Sincronização e próximos passos

Antes de publicar, revisar os diffs locais e preparar commits temáticos
separados para RA-03, RA-04 e RA-05, excluindo datasets, modelos, uploads, logs
e resultados volumosos. Usar uma branch de revisão e comparar novamente com
a `main` atualizada. Coordenar os PRs #20 e #26 e a branch React, que parte da
pilha de arquitetura/roadmap. A `main` local já contém o commit Streamlit e
as mudanças pendentes estão no workspace. Preservar ambos ao integrar as branches.

Rafael pode preparar a revisão de RA-03/04/05 e RA-06, depois RA-07 e RA-08.
Emersom pode validar a reprodução e o upload, revisar os estados de erro/nulo no
React e conferir com Rafael a resposta HTTP e o cabeçalho de modo. A contagem v2
continua preliminar. A avaliação em vídeos próprios fica pendente.
