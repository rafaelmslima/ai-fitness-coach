# Revisão humana dos clipes da Etapa 4.1

Origem: revisão visual **relatada pelo usuário nesta conversa**, depois de assistir aos 20 clipes da fila HTML. O [registro estruturado](stage4_1_human_review_v1.json) preserva os comentários por sessão, intervalos, hashes dos clipes, decisões e horário de registro com fuso. O horário em que os vídeos foram assistidos não foi informado; não foi inventado.

Resultado: **19 novos segmentos aprovados**, sendo 17 sem ressalvas e dois com ressalvas de enquadramento. Um clipe revisado exige nova seleção e permanece pendente. Esta é uma avaliação qualitativa de classe, execução e visibilidade no trecho exibido, sem certificação biomecânica, de landmarks ou desempenho de ML.

| Sessão | Participante | Agachamento | Rosca bíceps | Polichinelo |
| --- | ---: | --- | --- | --- |
| w05 | 2 | Aprovado | Aprovado | Aprovado |
| w11 | 1 | Aprovado | Aprovado | Aprovado com ressalvas |
| w14 | 0 | Aprovado | Aprovado | Aprovado com ressalvas |
| w17 | 6 | Aprovado | Aprovado | Aprovado |
| w18 | 7 | Aprovado | Aprovado | Pendente de nova seleção |
| w19 | 8 | Aprovado | Aprovado | Nenhum clipe apresentado |
| w20 | 9 | Aprovado | Aprovado | Aprovado |

No polichinelo de w11, a mão pode ficar parcialmente cortada, mas os punhos permanecem visíveis. O usuário informou ressalva semelhante em w14 e considerou que os cortes não atrapalham. A detecção futura deverá manter a política de máscaras; a avaliação do vídeo não garante qualidade numérica de landmarks ainda não extraídos.

Em **w18-row028, frames 117113–117232**, o usuário observou polichinelo apenas aproximadamente no primeiro segundo, seguido de interrupção e conversa. Esse candidato continua com `status=pending_human`, `assessment=needs_review`, `usable_for_pose=false` e revisão registrada como `requires_reselection`. A revisão foi realizada, mas não liberou o clipe inteiro. Não se aprovou nem se criou um recorte de 30 frames: faltam limites exatos, e um trecho tão curto também exigiria avaliar utilidade temporal. Isso não reprova a pessoa, a sessão ou todos os seus polichinelos.

## Intervalos dos clipes efetivamente examinados

Índices absolutos do vídeo, base zero, inclusivos. Todos têm 120 frames. Nenhum intervalo foi deslocado ou corrigido.

| Segmento | Exercício | Frames | Resultado |
| --- | --- | --- | --- |
| w05-row001 | squats | 3033–3152 | Aprovado |
| w05-row022 | bicep_curls | 46449–46568 | Aprovado |
| w05-row028 | jumping_jacks | 56703–56822 | Aprovado |
| w11-row001 | squats | 3384–3503 | Aprovado |
| w11-row022 | bicep_curls | 50383–50502 | Aprovado |
| w11-row028 | jumping_jacks | 61565–61684 | Aprovado com ressalvas |
| w14-row001 | squats | 1821–1940 | Aprovado |
| w14-row019 | bicep_curls | 33534–33653 | Aprovado |
| w14-row028 | jumping_jacks | 47001–47120 | Aprovado com ressalvas |
| w17-row001 | squats | 2589–2708 | Aprovado |
| w17-row025 | bicep_curls | 45508–45627 | Aprovado |
| w17-row032 | jumping_jacks | 61578–61697 | Aprovado |
| w18-row001 | squats | 2083–2202 | Aprovado |
| w18-row022 | bicep_curls | 88957–89076 | Aprovado |
| w18-row028 | jumping_jacks | 117113–117232 | Pendente de nova seleção |
| w19-row001 | squats | 1202–1321 | Aprovado |
| w19-row022 | bicep_curls | 44110–44229 | Aprovado |
| w20-row001 | squats | 2517–2636 | Aprovado |
| w20-row019 | bicep_curls | 67423–67542 | Aprovado |
| w20-row025 | jumping_jacks | 89404–89523 | Aprovado |

## Manifestos e limites da aprovação

Foram criados sete arquivos `docs/manifests/stage4_1/wNN_selection_v2.json`, para w05, w11, w14, w17, w18, w19 e w20. Eles usam o esquema e o validador existentes. `approved_human` admite a aprovação com ressalvas, detalhada no campo `human_review.qualitative_caveat`; o esquema não foi alterado.

As entradas não exibidas permanecem idênticas às versões `*_selection_pending_v1.json`. Os manifestos anteriores, w16 v1/v2, CSVs, vídeos, inventário e comprovantes antigos foram preservados. Os relatórios anteriores continuam representando o estado histórico em que todos os novos clipes estavam pendentes; o presente relatório registra a decisão posterior.

As aprovações valem somente para os **frames exatos dos clipes**. Não abrangem outras séries, a sessão inteira, as fronteiras originais completas do CSV, nem uma equivalência temporal global. `mapping.status` continua `unresolved`, sem offset ou escala inventados. As seleções são parciais e continuam com `selection_repetitions=null`.

## Situação consolidada e próxima etapa

Os novos trechos liberados somam **2.280 frames**, com sete agachamentos, sete roscas e cinco polichinelos. Junto dos três trechos w16 previamente aprovados, há **22 segmentos / 2.640 frames / oito participantes** visualmente aprovados: oito agachamentos, oito roscas e seis polichinelos.

A proposta de separação por participante continua igual: treino 0/1/2/5/8, validação 6, teste 7/9. As seleções visuais aprovadas resultam em 14 trechos no treino, três na validação e cinco no teste. Isso ainda não é um conjunto novo de features pronto: nesta atualização não houve inferência MediaPipe nem cálculo de atributos.

Das 73 séries alvo das sessões selecionadas, permanecem **51 registros pendentes**: 43 não exibidos nas novas sessões, o clipe de w18 que exige nova seleção e sete registros antigos de w16. Há 47 candidatos pendentes com intervalo central e quatro registros sem candidato pela regra de duração. Essas contagens não representam repetições de exercício nem exemplos independentes de ML.

Próximo passo: adaptar a orquestração atualmente restrita a w16 para consumir somente os novos manifestos aprovados, extrair poses dos 19 segmentos liberados e aplicar a mesma política de qualidade e features XY. w18-row028 deve ficar excluído até uma nova seleção ser visualmente revisada. Nenhum classificador foi treinado.

## Validação executada

Para cada novo manifesto, foi executado o comando existente, por exemplo:

```powershell
.\.venv\Scripts\python.exe scripts/review_alignment.py validate --manifest docs/manifests/stage4_1/w05_selection_v2.json
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

Os sete comandos passaram: MD5/SHA-256 de vídeos, hashes dos CSVs, metadados, correspondência das anotações, evidências e esquema foram conferidos. Foram também conferidos os hashes dos 20 clipes revisados e dos 12 arquivos históricos protegidos nesta atualização. Os resultados por sessão estão em [human_review_v1/validation.json](../../data/processed/training_preparation/stage4_1/human_review_v1/validation.json).

**210 testes passaram em 6,08 s**. Não foram criadas funções novas ou dependências nesta atualização; usamos os validadores existentes. A pasta continua sem repositório Git identificado, portanto não foi possível verificar uma main remota.
