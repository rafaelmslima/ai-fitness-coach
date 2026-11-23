# Etapa 4.3.2 — aprovação visual dos 13 novos overlays

O usuário informou que os dados visualizados parecem corretos e confirmou explicitamente o alcance: **“Revisei e aprovo os 13 overlays”**, incluindo os oito vídeos nas seções recolhidas da auditoria. A pergunta de confirmação informou que seriam preservadas as ressalvas anteriores sobre as mãos fora do enquadramento nos polichinelos.

Foi criado um [registro estruturado](stage4_3_2_overlay_human_review_v1.json) a partir do template original preservado, vinculado ao SHA-256 do relatório da Etapa 4.3.2. A origem da decisão é a revisão visual relatada pelo usuário nesta conversa. O registro contém seu instante de gravação com fuso; o horário efetivo em que os vídeos foram assistidos não foi informado e permanece `null`.

| Status | Segmentos |
| --- | --- |
| Aprovado | w12-row001, w12-row002, w12-row003, w12-row022; w13-row001, w13-row002, w13-row003, w13-row022, w13-row023, w13-row024 |
| Aprovado com ressalvas | w13-row028, w13-row029, w13-row030 |
| Pendente nesta rodada de overlays | Nenhum |

A ressalva mantida nos três polichinelos é o corte das mãos na borda superior quando os braços sobem. A aprovação é qualitativa e visual: não certifica precisão biomecânica, erro numérico dos landmarks ou desempenho de um classificador. Scores, máscaras e alertas não foram alterados.

## Efeito nos dados

Uma nova pasta, `data/processed/supervised_preparation/stage4_3_2/human_overlay_review_v1/`, guarda a tabela de janelas e subconjuntos derivados com o status humano atualizado. Somente `pose_visual_review_status` mudou nas **52 janelas novas**. Nenhuma coluna numérica, máscara, classe, frame, timestamp ou grupo foi alterado. Os resultados originais em `v1/`, os manifestos e os relatórios anteriores continuam preservados.

As contagens permanecem: **328 janelas, 282 candidatas completas, 12 candidatas incompletas e 34 incertas**. Das 52 novas, há **46 candidatas completas, duas incompletas e quatro incertas**. Agora os 13 overlays novos têm decisão humana explícita, mas isso não elimina automaticamente os alertas de observabilidade temporal das quatro janelas. As pendências históricas de outros overlays também não foram aprovadas por extensão.

Na proposta de grupos já documentada, o teste continua com **dez candidatas completas de polichinelo**: seis novas de w13, agora com aprovação visual e ressalvas de enquadramento, e quatro antigas de w20 com a ressalva histórica de rastreamento. A confirmação dos overlays não ativa a proposta de divisão nem autoriza treinamento nesta tarefa.

## Verificações e próximos passos

O registro passou no validador existente `src.pose.quality.validate_review`, usando os 13 segmentos exatos do recibo de processamento e o hash do relatório numérico. Foram conferidos os hashes dos 244 arquivos de saída indexados, preservação de 302 arquivos anteriores, igualdade das colunas de janela exceto o status de revisão, máscaras/NaN, manutenção das contagens e separação de participantes.

Passaram **47 testes direcionados** de qualidade e processamento incremental, em 2,43 segundos:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_pose_quality.py tests/test_incremental_processing.py -q -p no:cacheprovider
```

Não houve mudança de código ou dependências nem repetição da suíte completa nesta alteração de registros. A Etapa 4.3.2 havia concluído 299 testes e `pip check` sem conflitos. O novo `validation.json` guarda as verificações desta revisão.

O próximo passo é definir a preparação do primeiro experimento supervisionado: confirmar a divisão por participante, manter as janelas incertas separadas e escolher como lidar com as ausências. A revisão visual dos 13 novos overlays está concluída; nenhum classificador foi treinado.
