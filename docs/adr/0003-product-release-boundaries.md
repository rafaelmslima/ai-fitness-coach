# ADR-0003 — separar MVP 1.0 da evolução hierárquica 2.0

Data: 17/11/2026. Status: decisão de planejamento adotada pelo usuário.

## Contexto

A revisão anterior chamada “arquitetura v2.0” escolheu React + FastAPI, ainda no PR
#20. A nova numeração se refere às entregas do produto: a stack web integra o MVP
1.0; o produto 2.0 acrescentará um Activity Detector depois da entrega funcional.
Essa distinção evita bloquear contagem, API e frontend pelo treinamento de outro modelo.

## Decisão

1.0: três exercícios, contagem, pipeline/API, interface, qualidade, avaliação externa,
testes e demonstração. Sem exigência de reconhecer repouso por ML. 2.0: dataset de
atividade/repouso, comparação de detectores, cascata preservando o RF original,
avaliação independente e dashboard temporal, todos sujeitos ao gate de entrega 1.0.

Não há dependência de um ticket 1.0 em um ticket 2.0. Qualidade insuficiente é
inconclusiva, não evidência de repouso. Manter o contrato v1 estável e definir a
extensão temporal de modo versionado em RA-11. Nenhum código/treino da cascata agora.

## Consequências

Dois milestones de produto, com os recortes anteriores por área preservados como
histórico. Cinco melhorias futuras de prioridade baixa. IDs, comentários, assignees
existentes e estados de Issues preservados; sem encerramento automático. Aprendizado
ativo e retreinamento periódico ficam como pesquisa opcional, fora do aceite de ambas.

Esta decisão não autoriza merge/push na main, mudança do RF, downloads ou interrupção
do desenvolvimento em andamento. A documentação de stack anterior continua no histórico.
