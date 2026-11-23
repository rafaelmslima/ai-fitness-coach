# Etapa 4.3.1 — registro da revisão visual informada pelo usuário

As decisões abaixo foram explicitamente relatadas pelo usuário nesta conversa. Referem-se aos vídeos parciais da fila da ampliação direcionada. Não representam aprovação automática, validação biomecânica, avaliação numérica de landmarks ou desempenho de classificação.

O instante de registro está no [relatório estruturado](stage4_3_1_human_review_v1.json). O horário em que os vídeos foram assistidos não foi informado e permanece `null`. A [resposta transcrita](stage4_3_1_human_review_v1_input.json) preserva os status, limites e observações, inclusive as referências a “mesma coisa do anterior”.

## Decisões e intervalos

Os índices são absolutos no vídeo original, baseados em zero e inclusivos. Todos coincidem com os intervalos exibidos na fila: 120 frames por trecho, aproximadamente quatro segundos a 30 FPS. Nenhuma fronteira foi alterada.

| Segmento | Exercício | Frames | Decisão |
| --- | --- | --- | --- |
| w13-row028 | jumping_jacks | 69431–69550 | Aprovado com ressalvas |
| w13-row029 | jumping_jacks | 71345–71464 | Aprovado com ressalvas |
| w13-row030 | jumping_jacks | 72797–72916 | Aprovado com ressalvas |
| w13-row001 | squats | 5701–5820 | Aprovado |
| w13-row002 | squats | 7138–7257 | Aprovado |
| w13-row003 | squats | 9431–9550 | Aprovado |
| w13-row022 | bicep_curls | 55930–56049 | Aprovado |
| w13-row023 | bicep_curls | 57210–57329 | Aprovado |
| w13-row024 | bicep_curls | 59023–59142 | Aprovado |
| w12-row001 | squats | 6026–6145 | Aprovado |
| w12-row002 | squats | 7414–7533 | Aprovado |
| w12-row003 | squats | 9175–9294 | Aprovado |
| w12-row022 | bicep_curls | 70225–70344 | Aprovado |

**Ressalva dos três polichinelos de w13:** o usuário confirmou o movimento correto e relatou que as mãos saem do enquadramento quando sobem, considerando o corte pouco intenso. As observações de row029 e row030 remetem à mesma ressalva de row028. Isso não permite presumir que todos os punhos serão estimados com confiança suficiente pelo MediaPipe.

## Manifestos e alcance da liberação

Foram criados [w12_selection_v2.json](../manifests/stage4_3_1/w12_selection_v2.json) e [w13_selection_v2.json](../manifests/stage4_3_1/w13_selection_v2.json). Os manifestos `pending_v1`, a fila HTML e os relatórios anteriores permanecem preservados como histórico da aquisição. Por esse motivo, o HTML original continua descrevendo a situação pendente existente quando foi gerado; as decisões posteriores estão neste relatório e nos novos manifestos.

No esquema existente, ambas as aprovações usam `status=approved_human`, `assessment=reliable_interior` e `usable_for_pose=true`. A distinção entre aprovação simples e com ressalvas está em `human_review.outcome`, com as observações originais e a ressalva explícita. `reliable_interior` registra a decisão qualitativa sobre o recorte; não certifica todo frame como válido para qualquer atributo.

São **13 novos trechos aprovados visualmente**, sendo dez sem ressalvas registradas e três com ressalvas: seis agachamentos, quatro roscas e três polichinelos; **1.560 frames** ao todo. Somados aos 69 trechos anteriormente aprovados, são **82 trechos de dez participantes**. Isso não aumenta automaticamente a quantidade de janelas de features utilizáveis: os trechos novos ainda não foram processados.

As seleções continuam parciais, com `selection_repetitions=null`. Os rótulos originais, contagens das séries e arquivos brutos não foram alterados. O mapeamento global CSV/vídeo permanece não calibrado; a aprovação abrange os recortes explicitamente assistidos. A proposta de divisão por participante permanece sem ativação.

## Verificações executadas

```powershell
.\.venv\Scripts\python.exe scripts/expand_dataset.py validate-review --response docs/reports/stage4_3_1_human_review_v1_input.json
.\.venv\Scripts\python.exe scripts/review_alignment.py validate --manifest docs/manifests/stage4_3_1/w12_selection_v2.json
.\.venv\Scripts\python.exe scripts/review_alignment.py validate --manifest docs/manifests/stage4_3_1/w13_selection_v2.json
.\.venv\Scripts\python.exe -m pytest tests/test_selection.py tests/test_review_queue.py tests/test_expansion_review.py -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pip check
```

A resposta passou no validador existente, incluindo IDs, versão da fila e limites exibidos. Os dois manifestos passaram na validação de esquema, hashes MD5/SHA-256 dos vídeos, hashes dos CSVs, metadados e correspondência das anotações. Os clipes, posters e folhas temporais foram conferidos contra os hashes da fila. Passaram **41 testes em 2,53 segundos**; `pip check` retornou `No broken requirements found.` A suíte completa não foi repetida nesta alteração de dados e documentação.

O [registro de verificações](stage4_3_1_human_review_v1_checks.json) guarda os hashes dos arquivos anteriores conferidos e dos manifestos novos. As alterações locais que já existiam foram preservadas. A referência remota `origin/main` foi atualizada antes do trabalho e tinha o mesmo commit de `HEAD`.

## Próximo passo

Executar o pipeline existente de poses somente nos novos intervalos aprovados; avaliar os overlays, calcular máscaras de qualidade e depois atributos. Nos polichinelos, conferir especialmente os punhos nas fases de braços elevados. A aprovação do vídeo não autoriza inventar coordenadas fora do enquadramento, preencher atributos ausentes com zero ou dispensar as máscaras. Nenhum download, processamento de poses, treinamento ou nova divisão foi executado neste registro.
