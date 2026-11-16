# Registro humano da segunda rodada — MM-Fit

As decisões foram informadas explicitamente pelo usuário nesta conversa. O [texto recebido](stage4_1_human_review_round2_v1_input.txt), o [relatório estruturado com proveniência](stage4_1_human_review_round2_v1.json) e a [confirmação adicional de w18](stage4_1_human_review_round2_v1_clarification.json) foram preservados. A data/hora registrada é a do registro da decisão; o horário em que os clipes foram assistidos não foi informado.

## Resultado da rodada

| Decisão informada | Registros |
| --- | ---: |
| Aprovado | 41 |
| Aprovado com ressalvas | 6 |
| Reprovado | 4 |
| Pendente | 0 |

São **47 novos segmentos aprovados**, totalizando 5.662 frames. Os 22 segmentos aprovados anteriormente foram mantidos sem alterações. Nas oito sessões selecionadas, o resultado consolidado é **69 segmentos visualmente aprovados, com 8.302 frames**, e quatro registros reprovados, de um total de 73 registros alvo. A aprovação continua limitada aos intervalos parciais exibidos/selecionados, não às séries completas ou a todo o MM-Fit.

| Classe | Segmentos aprovados |
| --- | ---: |
| squats | 25 |
| bicep_curls | 25 |
| jumping_jacks | 19 |

## Ressalvas mantidas

- **w11-row029 e w11-row030:** partes das mãos saem do enquadramento no polichinelo.
- **w17-row034, 66404–66523:** o usuário relatou parada perto dos três segundos e manteve aprovação com ressalva do clipe de quatro segundos. Nenhum recorte automático foi aplicado.
- **w18-row028, 116951–117152:** recorte manual de 202 frames, aproximadamente 6,73 segundos, dentro do vídeo de contexto exibido. O usuário relatou execução aproximadamente até cinco segundos e depois parada; ao ser consultado sobre a diferença, confirmou: **“Manter os frames informados com ressalva”**. O intervalo exato foi mantido, inclusive a pausa relatada, sem converter cinco segundos em outro limite.
- **w16-row032 e w16-row033:** o usuário observou cortes das mãos, braços e cabeça durante os saltos. A aprovação qualitativa foi mantida com essa ressalva; a qualidade futura dos landmarks precisa ser avaliada com as máscaras existentes.

Em **w16-row002 e w16-row003**, a observação de testa cortada no início foi preservada, assim como a decisão original **aprovado**. O usuário considerou o movimento suficientemente visível. A anotação não foi automaticamente recategorizada como outra decisão.

As paradas de w17-row034 e w18-row028 estão marcadas em `human_review.motion_interruption_reported` e no inventário consolidado de seleções. Sua aprovação visual não estabelece que cada frame/janela seja exercício ativo. Antes do treinamento, será necessário considerar essa mistura de execução e pausa na política de rótulos das janelas; nenhuma correção, exclusão adicional ou limite temporal exato foi inventado a partir de observações aproximadas.

## Reprovações

| Registro | Material revisado | Motivo informado |
| --- | --- | --- |
| w17-row031 | 61264–61353 | Um movimento até aproximadamente um segundo e depois interrupção. |
| w18-row029 | 118727–118846 | Um polichinelo seguido de parada. |
| w18-row030 | 121392–121511 | Um polichinelo seguido de parada. |
| w16-row030 | Contexto 76010–76169 | Pessoa parada, sem execução observada pelo usuário. |

Para w16-row030, o resumo fornecido continha `76010–76010`. Esse valor foi preservado como parte da resposta de reprovação, **sem criar um segmento aprovado de um frame**. O material apresentado era o contexto 76010–76169. As reprovações impedem o uso desses candidatos e não alteram o CSV, a classe original ou todos os registros de uma pessoa.

## Novas versões e preservação

Foram criados:

- `docs/manifests/stage4_1/w05_selection_v3.json`
- `docs/manifests/stage4_1/w11_selection_v3.json`
- `docs/manifests/stage4_1/w14_selection_v3.json`
- `docs/manifests/w16_selection_v3.json`
- `docs/manifests/stage4_1/w17_selection_v3.json`
- `docs/manifests/stage4_1/w18_selection_v3.json`
- `docs/manifests/stage4_1/w19_selection_v3.json`
- `docs/manifests/stage4_1/w20_selection_v3.json`

Os vídeos, CSVs, manifestos v1/v2, relatórios, página de revisão e resultados anteriores foram preservados. Todas as decisões desta rodada correspondem aos IDs e hashes da fila original. Os 22 registros aprovados antes desta rodada permanecem integralmente iguais em suas entradas.

Nos dois candidatos de três segundos aprovados de w05, o manifesto mantém o candidato anterior nulo e registra o intervalo aprovado em `revised_video_frames`, com justificativa e evidência. Em w18-row028, os frames manuais também ficam nesse campo. O novo início fica antes do início anotado no CSV, mas estava dentro do contexto que o usuário revisou; essa decisão local **não calibra um offset global**. `mapping.status` permanece `unresolved`, sem alterar origem, escala ou offset. Todos os trechos continuam parciais, com `selection_repetitions=null`.

O [inventário atualizado de seleções](../../data/processed/training_preparation/stage4_1/human_review_round2_v1/selection_inventory.json) referencia os oito manifestos novos e relaciona os intervalos aprovados, rejeitados, participantes, grupos propostos e alertas temporais. Os inventários anteriores permanecem como histórico; as decisões posteriores estão neste registro e nas versões v3.

## Divisão por participante e próxima etapa

| Grupo proposto | Participantes | Segmentos visualmente aprovados |
| --- | --- | ---: |
| Treino | 0, 1, 2, 5, 8 | 43 |
| Validação | 6 | 10 |
| Teste | 7, 9 | 16 |

Nenhuma pessoa aparece em dois grupos. Isso não representa treinamento ou avaliação executados, nem estabelece independência entre janelas próximas da mesma série.

Somente os três trechos iniciais de w16 já têm poses e atributos exploratórios produzidos. Restam **66 segmentos aprovados / 7.942 frames** para a extração de poses. A próxima etapa precisa generalizar a orquestração vinculada a w16 para ler os manifestos v3, reutilizar as saídas anteriores quando correspondentes e processar exclusivamente os trechos aprovados. Depois serão aplicadas as mesmas máscaras e features XY, preservando as ressalvas e a divisão por pessoa.

Esta atualização realizou somente registro e validação: sem novos downloads, inferência MediaPipe, features, contagem de repetições ou treinamento. A avaliação visual não certifica precisão biomecânica, qualidade numérica dos landmarks ou desempenho de um modelo.

## Verificações

O resumo foi convertido em [resposta estruturada](../../data/processed/training_preparation/stage4_1/human_review_round2_v1/user_response.json) e validado contra a versão/hash da fila, sem IDs faltantes ou duplicados. Os 51 clipes e suas imagens foram conferidos por SHA-256. As seleções aprovadas respeitam o material efetivamente exibido e os limites parciais do esquema.

Os oito manifestos passaram no comando existente, com conferência de hashes dos vídeos/CSVs, metadados, anotações e evidências. Exemplo:

```powershell
.\.venv\Scripts\python.exe scripts/review_alignment.py validate --manifest docs/manifests/stage4_1/w18_selection_v3.json
.\.venv\Scripts\python.exe scripts/prepare_review_round2.py --validate-response data/processed/training_preparation/stage4_1/human_review_round2_v1/user_response.json
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pip check
```

**221 testes passaram em 4,56 segundos**. `pip check`: `No broken requirements found.` Não houve mudanças no código ou dependências; foram utilizados os validadores existentes. Os resultados e hashes de preservação estão em [source_validation.json](../../data/processed/training_preparation/stage4_1/human_review_round2_v1/source_validation.json).

A pasta continua sem repositório Git identificado; os comandos iniciais de status/remotos retornaram `not a git repository`. Não foi possível verificar uma main remota.
