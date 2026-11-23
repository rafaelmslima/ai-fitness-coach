# Roadmap do produto — 1.0 primeiro, 2.0 depois

**Prioridade absoluta: entregar o MVP 1.0 funcional.** Activity Detector e dashboard
de repouso são melhorias futuras e não bloqueiam nenhum aceite 1.0.
Definições completas: [1.0](releases/1.0.md), [2.0](releases/2.0.md) e
[ADR-0003](adr/0003-product-release-boundaries.md).

## Nomes e histórico

A revisão anterior “arquitetura v2.0” escolheu a stack React + FastAPI. Essa stack
continua no produto **1.0**. A entrega do produto **2.0** passará a significar a
classificação hierárquica atividade/repouso + exercício, depois do MVP entregue.
O [roadmap anterior](history/roadmap_before_product_releases.md) e seus recortes por
área foram preservados, sem declarar concluídos os tickets de implementação.

## Entrega 1.0 — MVP funcional

| Frente | Tickets | Próximo resultado |
| --- | --- | --- |
| Ciência e motor | RA-01/02/03 | Revisar/publicar dados, experimento treinado e motor local validado. |
| Contagem/pipeline | RA-04/05 | Repetições e análise integrada, sem segundo modelo. |
| Backend/API | RA-06/07/08 | Validação, FastAPI e jornada real; avaliar vídeos externos ao MM-Fit. |
| Web em paralelo | EM-06 a EM-11 | React, Design System, upload, resultados e experiência. |
| Integração/entrega | EM-04/05, RA-06/08 | Correções, testes ponta a ponta, documentação e demonstração acadêmica. |

EM-01/02/03 mantêm o histórico Streamlit, sem fechamento/reabertura automática.
RA-03 tem evidência local da Etapa 5.2, ainda com publicação/revisão próprias. O
Random Forest original tem 200 árvores; 96,34% e macro-F1 0,9596 são do teste original
de três exercícios, não de repouso ou vídeos contínuos. Não repetir o treinamento
para reorganizar este roadmap nem transportar esses números para indicadores de atividade.

Critério central: MP4 → classe suportada → repetições → resultado/avisos reais numa
interface moderna. Qualidade insuficiente pode impedir a análise; não é repouso.
O classificador não tem classe de repouso nem validação de reconhecimento de desconhecidos.

## Entrega 2.0 — hierarquia e repouso

| Ticket futuro | Responsável | Dependência técnica além do gate 1.0 |
| --- | --- | --- |
| RA-09 — dataset atividade/repouso | Rafael | Aceite de RA-06, RA-08 e EM-05 |
| RA-10 — Activity Detector | Rafael | RA-09 |
| RA-11 — integração hierárquica | Rafael | RA-10, RA-03/04/05/08 |
| RA-12 — avaliação da cascata | Rafael | RA-11 |
| EM-12 — dashboard temporal | Emersom | Contrato RA-11 e EM-05 |

Todas são enhancement/future-release/priority-low e só começam após integração,
validação e entrega comprovada do MVP. Sem downloads ou novos treinamentos agora.

```mermaid
flowchart LR
  RA03[RA-03 motor] --> RA05[RA-05 pipeline]
  RA04[RA-04 contador] --> RA05
  RA05 --> RA06[RA-06 validação externa]
  RA05 --> RA08[RA-08 API real]
  RA06 --> RA08
  RA07[RA-07 FastAPI] --> RA08
  EM06[EM-06 React] --> EM07[EM-07 Design System]
  EM07 --> Web[Telas EM-08/09/10 e UX EM-11]
  Web --> EM04[EM-04 integração]
  RA08 --> EM04
  EM04 --> EM05[EM-05 entrega e documentação]
  RA06 --> Gate{MVP 1.0 entregue e aceito}
  RA08 --> Gate
  EM05 --> Gate
  Gate --> RA09[RA-09 dados atividade/repouso]
  RA09 --> RA10[RA-10 detector]
  RA10 --> RA11[RA-11 cascata e contrato]
  RA11 --> RA12[RA-12 avaliação independente]
  RA11 --> EM12[EM-12 dashboard temporal]
```

Setas indicam pré-requisitos, não obrigação de serializar toda a equipe. Nenhuma
seta de um ticket 2.0 volta para o aceite 1.0. O grafo completo está em
`docs/releases/release_plan.json`, com verificação de ausência de ciclos e bloqueio reverso.

## Prioridade imediata

Rafael: finalizar revisão/publicação de RA-03 e a validação humana de RA-04, cujo
contador preliminar já existe localmente; depois integrar RA-05. RA-07 pode continuar
em paralelo. Não reiniciar RA-02 nem refazer o contador. Emersom: EM-06, seguido de
EM-07, com mock explícito até integração real. Os PRs de preparação ainda precisam
de revisão; o código local não foi misturado por esta tarefa de planejamento.

## Pesquisa opcional posterior

Aprendizado ativo e retreinamento periódico são possibilidades futuras, fora dos
requisitos tanto de 1.0 quanto de 2.0. Exigem decisão, protocolo e autorização próprios;
não criam novos bloqueios, métricas, downloads, jobs ou execução automática neste plano.
