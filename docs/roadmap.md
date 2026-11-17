# Roadmap v2.0 e dependências

Planejamento, não declaração de aceite. Os 11 tickets existentes estavam abertos na
auditoria; nenhuma conclusão/reabertura é inferida da migração. RA-07/08 e EM-06 a
EM-11 são novos. Histórico de Streamlit em EM-01/02/03 é preservado.

| Milestone | Entrega | Tickets |
| --- | --- | --- |
| 1 — Machine Learning | Dados finais, Random Forest e inferência | RA-01, RA-02, RA-03 |
| 2 — Backend e API | Contadores, pipeline, validação e FastAPI | RA-04, RA-05, RA-06, RA-07 |
| 3 — Frontend Web | React, design system, telas e UX | EM-06 a EM-11 |
| 4 — Integração e entrega | API real, integração web e demonstração | RA-08, EM-04, EM-05 |

Milestones são agrupamentos de entrega, não barreiras ao trabalho paralelo.
RA-07 e EM-06 podem começar com o contrato, sem esperar pelo treino. RA-04 pode
evoluir com poses/features existentes. EM-08/09/10 usam mock explícito. Nenhuma data
final foi inventada. EM-01/02/03 conservam milestone anterior (nenhuma na auditoria).

```mermaid
flowchart LR
  RA01[RA-01] --> RA02[RA-02]
  RA02 --> RA03[RA-03]
  RA03 --> RA05[RA-05]
  RA04[RA-04] --> RA05
  RA05 --> RA06[RA-06]
  RA05 --> RA08[RA-08]
  RA06 --> RA08
  RA07[RA-07] --> RA08
  EM06[EM-06] --> EM07[EM-07]
  EM06 --> EM08[EM-08]
  EM07 --> EM08
  EM06 --> EM09[EM-09]
  EM07 --> EM09
  EM07 --> EM10[EM-10]
  EM09 --> EM10
  EM08 --> EM11[EM-11]
  EM09 --> EM11
  EM10 --> EM11
  EM09 --> EM04[EM-04]
  EM10 --> EM04
  RA08 --> EM04
  EM04 --> EM05[EM-05]
  EM11 --> EM05
  EM01[EM-01 Streamlit] --> EM02[EM-02 Streamlit]
  EM02 --> EM03[EM-03 Streamlit]
```

## Próximos passos recomendados

Rafael: verificar recibos/publicação e concluir o aceite de RA-01/RA-02 em andamento,
depois RA-03; RA-07 pode começar em paralelo com contratos já preparados. Não reiniciar
o treinamento ativo por causa desta reorganização. Emersom: preservar a branch
Streamlit, iniciar EM-06 e depois EM-07. Não aguardar o classificador para estruturar
o frontend. Integração real só após RA-08 e as telas prontas.

Critério de entrega final: MP4 real percorre web/API/pipeline, erros/null/avisos claros,
temporários limpos, testes reproduzíveis e métricas científicas reais com limitações.
Sem promessa de correção biomecânica ou de desempenho ainda não demonstrado.
