# MM-Fit w16 — revisão humana da qualidade das poses, v1

**Origem da decisão:** revisão visual informada pelo usuário nesta conversa. O usuário declarou ter assistido aos três vídeos com esqueleto sobreposto e confirmou que os landmarks acompanham corretamente os movimentos, sem problemas visuais relevantes.

Registro em 15/11/2026, às 23:10:03 UTC (20:10:03 em Fortaleza). Esse é o horário consultado para registrar a decisão; o horário em que os vídeos foram assistidos não foi informado. Revisor: usuário desta conversa, nome não informado. [Registro estruturado em JSON](w16_pose_quality_human_review_v1.json).

## Avaliação e liberação

| Segmento | Exercício | Frames originais inclusivos | Avaliação humana | Ressalva |
| --- | --- | --- | --- | --- |
| w16-row001 | Agachamento (`squats`) | 4045–4164 | **Aprovado com ressalvas** | A ponta do pé esquerdo foi estimada fora da imagem. |
| w16-row024 | Rosca bíceps (`bicep_curls`) | 61052–61171 | **Aprovado** | Nenhum problema visual relevante observado. |
| w16-row031 | Polichinelo (`jumping_jacks`) | 76604–76723 | **Aprovado com ressalvas** | Os punhos saem temporariamente do enquadramento. |

**Os três segmentos estão liberados para experimentos exploratórios de engenharia de atributos**, respeitando as ressalvas. São 120 frames por segmento, 360 no total. Continuam sendo recortes parciais: não há contagem de repetições atribuída a eles nem conversão em séries completas.

A avaliação é **qualitativa e visual**. Não representa validação numérica da precisão dos landmarks, comparação com coordenadas de referência ou garantia de profundidade/qualidade biomecânica. As ressalvas não foram removidas pela aprovação, e as ocorrências numéricas registradas anteriormente continuam válidas.

## Resultados aos quais a decisão se refere

A avaliação refere-se aos vídeos da execução final `data/processed/poses/w16/mediapipe_full_run03`, apresentados ao usuário na entrega anterior:

- [Agachamento — overlay.mp4](../../data/processed/poses/w16/mediapipe_full_run03/w16-row001/overlay.mp4).
- [Rosca bíceps — overlay.mp4](../../data/processed/poses/w16/mediapipe_full_run03/w16-row024/overlay.mp4).
- [Polichinelo — overlay.mp4](../../data/processed/poses/w16/mediapipe_full_run03/w16-row031/overlay.mp4).

O JSON desta revisão vincula cada decisão aos hashes SHA-256 do vídeo sobreposto, do `landmarks.npz` e do `raw_results.jsonl` correspondentes. Também identifica o [relatório de execução](../../data/processed/poses/w16/mediapipe_full_run03/run_metadata.json) e o [manifesto de seleção v2](../manifests/w16_selection_v2.json) pelos respectivos hashes. Assim, a aprovação não é estendida automaticamente a outra extração ou outros intervalos.

## Preservação e significado do histórico

Nenhum dado original, resultado bruto, manifesto v1/v2 ou relatório anterior foi modificado. Os status `pending_human` nos relatórios da extração descrevem o estado **naquela execução** e foram preservados. Este documento e seu JSON registram a decisão humana posterior, sem substituir o histórico.

Para a próxima etapa, esta revisão registra a elegibilidade dos três segmentos para experimentos exploratórios de atributos. Os arrays brutos continuam sendo a evidência; qualquer tratamento de pontos fora da imagem ou pouco confiáveis deverá ser explícito e produzir novas saídas derivadas. A liberação não inicia treinamento ou contagem de repetições.
