# Tickets v2.0 e mapa GitHub

Os IDs existentes foram preservados. EM-01/02/03 mantêm o escopo e o corpo histórico Streamlit; EM-04/05 evoluem para web/REST. Nenhuma Issue foi fechada ou reaberta pela migração. Comentários e responsáveis existentes foram preservados.

Rafael é responsável pelos tickets RA; Emersom pelos EM. A conta autenticada de Rafael é rafaelmslima; a conta de Emersom não foi confirmada. Nenhuma atribuição foi inventada. Os onze originais foram preservados também em [history/v1](history/v1/).

| Ticket e entrega | Responsável | Dependências | Issue |
| --- | --- | --- | --- |
| [RA-01 — Finalizar dataset e divisão por participante](RA-01.md) | Rafael | Contrato disponível / trabalho independente | [#1](https://github.com/rafaelmslima/ai-fitness-coach/issues/1) |
| [RA-02 — Treinar e avaliar Random Forest](RA-02.md) | Rafael | RA-01 | [#2](https://github.com/rafaelmslima/ai-fitness-coach/issues/2) |
| [RA-03 — Implementar motor de inferência](RA-03.md) | Rafael | RA-02 | [#3](https://github.com/rafaelmslima/ai-fitness-coach/issues/3) |
| [RA-04 — Implementar contador de repetições](RA-04.md) | Rafael | Contrato disponível / trabalho independente | [#4](https://github.com/rafaelmslima/ai-fitness-coach/issues/4) |
| [RA-05 — Integrar pipeline de análise](RA-05.md) | Rafael | RA-03, RA-04 | [#5](https://github.com/rafaelmslima/ai-fitness-coach/issues/5) |
| [RA-06 — Testes e validação do backend](RA-06.md) | Rafael | RA-05 | [#6](https://github.com/rafaelmslima/ai-fitness-coach/issues/6) |
| [RA-07 — Implementar camada FastAPI e contrato REST](RA-07.md) | Rafael | Contrato disponível / trabalho independente | [#12](https://github.com/rafaelmslima/ai-fitness-coach/issues/12) |
| [RA-08 — Integrar API ao pipeline real](RA-08.md) | Rafael | RA-05, RA-06, RA-07 | [#13](https://github.com/rafaelmslima/ai-fitness-coach/issues/13) |
| [EM-01 — Estrutura inicial Streamlit](EM-01.md) | Emersom | Contrato disponível / trabalho independente | [#7](https://github.com/rafaelmslima/ai-fitness-coach/issues/7) |
| [EM-02 — Upload de MP4](EM-02.md) | Emersom | EM-01 | [#8](https://github.com/rafaelmslima/ai-fitness-coach/issues/8) |
| [EM-03 — Tela de processamento e resultados](EM-03.md) | Emersom | EM-02 | [#9](https://github.com/rafaelmslima/ai-fitness-coach/issues/9) |
| [EM-04 — Integrar frontend web à API REST](EM-04.md) | Emersom | EM-09, EM-10, RA-08 | [#10](https://github.com/rafaelmslima/ai-fitness-coach/issues/10) |
| [EM-05 — Polimento e documentação do frontend web](EM-05.md) | Emersom | EM-04, EM-11 | [#11](https://github.com/rafaelmslima/ai-fitness-coach/issues/11) |
| [EM-06 — Estrutura React + TypeScript](EM-06.md) | Emersom | Contrato disponível / trabalho independente | [#14](https://github.com/rafaelmslima/ai-fitness-coach/issues/14) |
| [EM-07 — Design System](EM-07.md) | Emersom | EM-06 | [#15](https://github.com/rafaelmslima/ai-fitness-coach/issues/15) |
| [EM-08 — Página inicial e dashboard](EM-08.md) | Emersom | EM-06, EM-07 | [#16](https://github.com/rafaelmslima/ai-fitness-coach/issues/16) |
| [EM-09 — Upload e pré-visualização](EM-09.md) | Emersom | EM-06, EM-07 | [#17](https://github.com/rafaelmslima/ai-fitness-coach/issues/17) |
| [EM-10 — Dashboard de resultados](EM-10.md) | Emersom | EM-07, EM-09 | [#18](https://github.com/rafaelmslima/ai-fitness-coach/issues/18) |
| [EM-11 — Responsividade e experiência do usuário](EM-11.md) | Emersom | EM-08, EM-09, EM-10 | [#19](https://github.com/rafaelmslima/ai-fitness-coach/issues/19) |

## Milestones

- [Milestone 1 — Machine Learning](https://github.com/rafaelmslima/ai-fitness-coach/milestone/1)
- [Milestone 2 — Backend e API](https://github.com/rafaelmslima/ai-fitness-coach/milestone/2)
- [Milestone 3 — Frontend Web](https://github.com/rafaelmslima/ai-fitness-coach/milestone/3)
- [Milestone 4 — Integração e entrega](https://github.com/rafaelmslima/ai-fitness-coach/milestone/4)

## Paralelismo e início

RA-07 pode começar enquanto o trabalho científico RA-01/02/03 continua. RA-04 pode avançar com poses/features existentes; RA-05 conecta motor e contador. EM-06 começa agora, depois EM-07; telas EM-08/09/10 usam mock explícito. RA-08 e EM-04 entregam a comunicação real. EM-11 e EM-05 concluem experiência e demonstração.

A implementação Streamlit está preservada na [branch de Emersom](https://github.com/rafaelmslima/ai-fitness-coach/tree/feature/em-01-streamlit/app), commit 4d7d0c0. Código na branch não comprova aceite completo; não foi feito merge automático.

## Sincronização segura

O script v2 consulta Issues abertas e encerradas, preserva comentários/estado/assignees, guarda o corpo anterior e backup local, cria somente IDs ausentes, adiciona labels sem remover existentes, organiza milestones e referências cruzadas. Não rodar duas instâncias ao mesmo tempo.

```powershell
python scripts/sync_backlog_v2.py
# Somente com autorização explícita (já fornecida para esta reorganização):
python scripts/sync_backlog_v2.py --apply
```

scripts/publish_issues.py permanece como utilitário v1 dos onze IDs originais; não é o sincronizador do novo backlog. O mapa verificável é [github_map.json](github_map.json). Projects não foi alterado: falta read:project no token; não foram ampliadas permissões automaticamente.
