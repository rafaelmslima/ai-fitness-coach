# Backlog — MVP 1.0 e evolução 2.0

**Prioridade absoluta: entregar o AI Fitness Coach 1.0 funcional.** O Activity Detector é uma melhoria posterior; nenhuma Issue 2.0 bloqueia a entrega 1.0. Todos os IDs/históricos anteriores são preservados, sem fechamento/reabertura automática.

Fonte atual: [release_plan.json](../releases/release_plan.json), [roadmap](../roadmap.md) e [regras de sincronização](../releases/github_sync.md). A antiga numeração “arquitetura v2.0” era a revisão da stack web, que integra o produto 1.0.

## Milestones do produto

| Entrega | Critério e prioridade | GitHub |
| --- | --- | --- |
| AI Fitness Coach 1.0 — MVP funcional | MVP funcional, prioridade absoluta; sem reconhecimento ML de repouso. | [Milestone #5](https://github.com/rafaelmslima/ai-fitness-coach/milestone/5) |
| AI Fitness Coach 2.0 — Atividade e repouso | Melhoria futura, prioridade baixa; somente após aceite 1.0. | [Milestone #6](https://github.com/rafaelmslima/ai-fitness-coach/milestone/6) |

Os quatro milestones anteriores por área continuam como histórico, sem exclusão ou encerramento implícito. EM-01/02/03 mantêm seus corpos e milestones anteriores.

## Tickets e dependências

| Ticket | Responsável | Entrega | Dependências | Issue |
| --- | --- | --- | --- | --- |
| [RA-01 — Finalizar dataset e divisão por participante](RA-01.md) | Rafael | 1.0 | Contrato/ciência existentes | [#1](https://github.com/rafaelmslima/ai-fitness-coach/issues/1) |
| [RA-02 — Treinar e avaliar Random Forest](RA-02.md) | Rafael | 1.0 | RA-01 | [#2](https://github.com/rafaelmslima/ai-fitness-coach/issues/2) |
| [RA-03 — Implementar motor de inferência](RA-03.md) | Rafael | 1.0 | RA-02 | [#3](https://github.com/rafaelmslima/ai-fitness-coach/issues/3) |
| [RA-04 — Implementar contador de repetições](RA-04.md) | Rafael | 1.0 | Contrato/ciência existentes | [#4](https://github.com/rafaelmslima/ai-fitness-coach/issues/4) |
| [RA-05 — Integrar pipeline de análise](RA-05.md) | Rafael | 1.0 | RA-03, RA-04 | [#5](https://github.com/rafaelmslima/ai-fitness-coach/issues/5) |
| [RA-06 — Testes e validação do backend](RA-06.md) | Rafael | 1.0 | RA-05 | [#6](https://github.com/rafaelmslima/ai-fitness-coach/issues/6) |
| [RA-07 — Implementar camada FastAPI e contrato REST](RA-07.md) | Rafael | 1.0 | Contrato/ciência existentes | [#12](https://github.com/rafaelmslima/ai-fitness-coach/issues/12) |
| [RA-08 — Integrar API ao pipeline real](RA-08.md) | Rafael | 1.0 | RA-05, RA-06, RA-07 | [#13](https://github.com/rafaelmslima/ai-fitness-coach/issues/13) |
| [EM-01 — Estrutura inicial Streamlit](EM-01.md) | Emersom | Histórico Streamlit | Contrato/ciência existentes | [#7](https://github.com/rafaelmslima/ai-fitness-coach/issues/7) |
| [EM-02 — Upload de MP4](EM-02.md) | Emersom | Histórico Streamlit | EM-01 | [#8](https://github.com/rafaelmslima/ai-fitness-coach/issues/8) |
| [EM-03 — Tela de processamento e resultados](EM-03.md) | Emersom | Histórico Streamlit | EM-02 | [#9](https://github.com/rafaelmslima/ai-fitness-coach/issues/9) |
| [EM-04 — Integrar frontend web à API REST](EM-04.md) | Emersom | 1.0 | EM-09, EM-10, RA-08 | [#10](https://github.com/rafaelmslima/ai-fitness-coach/issues/10) |
| [EM-05 — Polimento e documentação do frontend web](EM-05.md) | Emersom | 1.0 | EM-04, EM-11 | [#11](https://github.com/rafaelmslima/ai-fitness-coach/issues/11) |
| [EM-06 — Estrutura React + TypeScript](EM-06.md) | Emersom | 1.0 | Contrato/ciência existentes | [#14](https://github.com/rafaelmslima/ai-fitness-coach/issues/14) |
| [EM-07 — Design System](EM-07.md) | Emersom | 1.0 | EM-06 | [#15](https://github.com/rafaelmslima/ai-fitness-coach/issues/15) |
| [EM-08 — Página inicial e dashboard](EM-08.md) | Emersom | 1.0 | EM-06, EM-07 | [#16](https://github.com/rafaelmslima/ai-fitness-coach/issues/16) |
| [EM-09 — Upload e pré-visualização](EM-09.md) | Emersom | 1.0 | EM-06, EM-07 | [#17](https://github.com/rafaelmslima/ai-fitness-coach/issues/17) |
| [EM-10 — Dashboard de resultados](EM-10.md) | Emersom | 1.0 | EM-07, EM-09 | [#18](https://github.com/rafaelmslima/ai-fitness-coach/issues/18) |
| [EM-11 — Responsividade e experiência do usuário](EM-11.md) | Emersom | 1.0 | EM-08, EM-09, EM-10 | [#19](https://github.com/rafaelmslima/ai-fitness-coach/issues/19) |
| [RA-09 — Dataset de atividade e repouso](RA-09.md) | Rafael | 2.0 | **Gate MVP entregue**; RA-06, RA-08, EM-05 | [#21](https://github.com/rafaelmslima/ai-fitness-coach/issues/21) |
| [RA-10 — Treinamento do Activity Detector](RA-10.md) | Rafael | 2.0 | **Gate MVP entregue**; RA-09 | [#22](https://github.com/rafaelmslima/ai-fitness-coach/issues/22) |
| [RA-11 — Integração da classificação hierárquica](RA-11.md) | Rafael | 2.0 | **Gate MVP entregue**; RA-10, RA-03, RA-04, RA-05, RA-08 | [#23](https://github.com/rafaelmslima/ai-fitness-coach/issues/23) |
| [RA-12 — Avaliação da arquitetura com dois modelos](RA-12.md) | Rafael | 2.0 | **Gate MVP entregue**; RA-11 | [#24](https://github.com/rafaelmslima/ai-fitness-coach/issues/24) |
| [EM-12 — Dashboard de atividade e repouso](EM-12.md) | Emersom | 2.0 | **Gate MVP entregue**; RA-11, EM-05 | [#25](https://github.com/rafaelmslima/ai-fitness-coach/issues/25) |

## Responsáveis e estado real

Rafael: ML/backend/API; conta autenticada confirmada @rafaelmslima. As quatro novas Issues RA estão atribuídas a essa conta. Emersom: frontend e EM-12; sua atribuição GitHub depende de conta confirmada. Os assignees dos 19 tickets anteriores foram mantidos.

O RF congelado e as implementações RA-03/04/05 foram verificados localmente.
O contador v2 segue preliminar, com cinco divergências nas nove referências
humanas. A RA-07 valida uploads e tem modo demo explícito. As Issues permanecem
com seus estados no GitHub.

## Próximos tickets

Rafael e Emersom revisam a consolidação e os contratos compartilhados.
RA-06 cobre a validação em vídeos próprios. RA-08 liga o motor à API e mede
o fluxo HTTP real. Emersom verifica essa jornada no React em EM-04.
As melhorias 2.0 continuam condicionadas ao gate 1.0.

## Histórico e limites

O [índice anterior](../history/tasks_index_before_product_releases.md), o [mapa anterior](../history/github_map_before_product_releases.json) e os tickets v1 em [history/v1](history/v1/) foram preservados. O plano anterior em backlog_v2.json e os utilitários publish_issues.py/sync_backlog_v2.py são históricos; não reaplicá-los sobre o planejamento atual.

O [mapa atual](github_map.json) e o [recibo de sincronização](../releases/github_sync_result.json) têm URLs verificadas. Nenhum conflito de ID foi encontrado; RA-09..12/EM-12 foram mantidos. Project não foi alterado porque o token não possui read:project.
