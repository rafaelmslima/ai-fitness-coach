# Arquitetura do produto — MVP 1.0 e evolução 2.0

React/TypeScript/Tailwind e FastAPI/Python 3.14 continuam sendo a stack do MVP 1.0.
A nomenclatura anterior “arquitetura v2.0” descrevia a revisão da stack, preservada em
[architecture_web_v2.md](history/architecture_web_v2.md) e na ADR-0002. O produto 2.0
é a evolução hierárquica posterior, conforme [ADR-0003](adr/0003-product-release-boundaries.md).
O [contrato REST](api_contract.md) e o [pipeline Python](pipeline_analysis.md)
descrevem o estado da integração.

## Versão 1.0 — um classificador de exercícios

```mermaid
flowchart LR
  User[MP4 no React] --> API[FastAPI /api/v1]
  API -->|motor indisponível| Pending[503 MODEL_UNAVAILABLE]
  API -->|worker chama RA-05| Pose[MediaPipe e qualidade]
  Pose --> Features[Features geométricas e temporais]
  Features --> RF[RF original de três exercícios]
  RF --> Count[Contagem por exercício]
  Count --> Result[Resultado e avisos]
  Result --> UI[Interface React]
  Result --> Proto[Streamlit]
  Pose -->|dados insuficientes| Unknown[Erro ou inconclusivo e avisos]
  Unknown --> UI
  Unknown --> Proto
  Proto -->|chamada Python| Pose
```

O RF identifica squats, bicep_curls e jumping_jacks. Não tem classe de repouso;
features válidas em repouso podem ser forçadas para uma classe conhecida. Scores de
landmarks e concordância de votos não são métricas de atividade. O MVP não produz
tempo em repouso/atividade nem é condicionado a treinar um segundo modelo.

Frentes: Rafael mantém src/, scripts/, modelos, contagem, pipeline e API; Emersom
mantém frontend/, interface/testes e o protótipo app/. Contratos são revisados pelos
dois. Caminhos científicos, dados e artefatos continuam nos locais existentes.
Uploads, limites de 100 MiB/30 s, portas, CORS e os oito campos estão no
[contrato v1](api_contract.md). Sem autenticação, banco, pagamentos ou nova infraestrutura.

## Versão 2.0 — dois estágios, após aceite do MVP

```mermaid
flowchart LR
  Video[Vídeo] --> MP[MediaPipe]
  MP --> F[Features e máscaras]
  F --> Quality{Qualidade elegível?}
  Quality -->|não| I[Inconclusivo]
  Quality -->|sim| AD[Activity Detector]
  AD -->|repouso elegível| R[Repouso sem classe de exercício]
  AD -->|atividade elegível| EC[Exercise Classifier RF original]
  AD -->|ambíguo ou transição| I
  EC --> RC[Contagem nos segmentos de atividade]
  RC --> Report[Relatório temporal futuro]
  R --> Report
  I --> Report
```

RA-09 prepara rótulos humanos nos vídeos já disponíveis; RA-10 compara referência
matemática, Regressão Logística e RF para atividade/repouso; RA-11 integra a cascata
preservando o modelo original; RA-12 mede efeitos e propagação de erros em vídeos
independentes. EM-12 consome exclusivamente os dados reais do contrato futuro.

Qualidade e atividade são eixos diferentes. Ausência de pose, cortes/visibilidade,
movimento lento, preparação e transição não recebem rótulo de repouso automaticamente.
Um detector binário não elimina a necessidade de estado inconclusivo fora de suas
condições de validade. Preservar participantes, dados, modelos e teste original;
nenhum ajuste é feito a partir do teste reservado.

O contrato temporal será versionado em RA-11, mantendo os consumidores de /api/v1.
Não incluir rest no enum atual de exercício, nem preencher métricas fictícias.
Activity confidence e exercise confidence, se existirem, terão semânticas distintas.
Aprendizado ativo/retreinamento periódico ficam como pesquisa opcional, não como
componentes obrigatórios destas duas entregas. Veja [o roadmap](roadmap.md).
