# Etapa 4.3 — processamento dos segmentos aprovados

Resultado real: **69/69 segmentos, 8302 frames**, com 8302 frames com pose detectada. MediaPipe foi executado em 66 segmentos / 7942 frames; três resultados anteriores foram reutilizados.

Participantes: 0, 1, 2, 5, 6, 7, 8, 9. Segmentos por classe: {'squats': 25, 'bicep_curls': 25, 'jumping_jacks': 19}.

Foram produzidas **276 janelas**, todas com 30 frames, passo 30 e cobertura mínima por atributo de 80%. Subconjuntos: `{'all_windows': 276, 'candidates_with_missing': 254, 'candidates_complete_case': 244, 'uncertain_windows': 22, 'no_eligible_features': 0}`.

## Janelas por grupo e classe

| Grupo | Classe | Todas | Candidatas com ausências | Candidatas completas | Rótulo a revisar |
| --- | --- | ---: | ---: | ---: | ---: |
| train | squats | 60 | 60 | 59 | 0 |
| train | bicep_curls | 64 | 64 | 62 | 0 |
| train | jumping_jacks | 46 | 34 | 34 | 12 |
| validation | squats | 16 | 16 | 16 | 0 |
| validation | bicep_curls | 12 | 12 | 5 | 0 |
| validation | jumping_jacks | 12 | 8 | 8 | 4 |
| test | squats | 24 | 24 | 24 | 0 |
| test | bicep_curls | 24 | 24 | 24 | 0 |
| test | jumping_jacks | 18 | 12 | 12 | 6 |

## Qualidade, ausências e pausas

Observações ponto/frame que passam na máscara estática: 268719/273966. Alertas temporais XY/Z: 405/2325. Isso não mede precisão.

NaN nos nove atributos por frame: **867**; nos 36 agregados: **164**. Causas são detalhadas no relatório JSON e no inventário: pontos rejeitados pela política, referência corporal ainda indisponível, primeiro frame sem anterior, transições XY não confiáveis ou geometria degenerada. Agregados ficam ausentes quando há menos de 24 amostras válidas em 30. Nada foi imputado.

Frames sem janela completa: `{'w18-row028': [117131, 117132, 117133, 117134, 117135, 117136, 117137, 117138, 117139, 117140, 117141, 117142, 117143, 117144, 117145, 117146, 117147, 117148, 117149, 117150, 117151, 117152]}`. Esses frames continuam nos landmarks e atributos por frame; não foram preenchidos, truncados silenciosamente ou usados como uma janela completa.

Janelas incertas: **22**. Motivos: `{'insufficient_motion_observability': 12, 'human_reported_pause_or_transition_unlocalized': 10}`. Todos os intervalos de 30 frames em w17-row034 e w18-row028 são sinalizados por haver pausa relatada sem fronteira exata. Outros alertas usam velocidade máxima dos pontos observáveis abaixo de 0,15 troncos/s em ao menos 80% dos pares válidos e cobertura de pares de 80%; é uma heurística fixa, não uma detecção validada de pausa. Sem punhos suficientes para observar movimento, a janela também fica para revisão. Os rótulos originais e os segmentos aprovados permanecem intactos; não foram inferidos cortes ou offsets globais.

## Representação e generalização

Pré-processamento aqui significa validar fontes, extrair pontos, aplicar máscaras e calcular medidas. Cada frame tem os mesmos nove atributos XY; cada janela agrega média, desvio padrão populacional, mínimo e máximo, resultando em 36 números. X contém somente esses números, y contém a classe em outro array. Pessoa, sessão, frames, tempos e grupo são metadados separados.

Foram preservados largura/altura no cálculo de ângulos e o primeiro tronco válido como referência causal. Nenhum NPY de pose do MM-Fit foi misturado ao MediaPipe. Não houve ajuste de imputador, scaler ou seletor nos dados de treino, validação ou teste.

A divisão por participante foi mantida (treino 0/1/2/5/8, validação 6, teste 7/9), sem sobreposição de pessoas. As janelas da mesma série continuam correlacionadas; mais janelas não significam mais pessoas independentes. A capacidade de reconhecer pessoas novas será medida somente em treinamento/avaliação futuros, sem prometer métricas nesta etapa.

## Prontidão

Subconjunto completo tem as três classes nos três grupos: **True**. O subconjunto completo permite preparar um primeiro experimento exploratório com elegibilidade explícita. Isso não aprova os esqueletos novos: os 66 overlays continuam pendentes de revisão, priorizando os casos listados em `priority_pose_audit.json`. Janelas incertas estão separadas e não entram nos candidatos. Caso se utilize o conjunto com NaN, a estratégia deve ser ajustada só no treino. Nenhum classificador foi treinado.

Erros documentados: `[]`. Configurações e hashes estão em `started.json`; tempo de inferência novo: 189.08 s; soma do tempo dos segmentos: 612.91 s. Esses tempos não incluem todas as etapas de hash e relatório.

## Artefatos

Pasta: `data/processed/supervised_preparation/stage4_3/v1`. A [documentação da etapa](../supervised_preparation.md) descreve comandos e esquemas. [Auditoria visual](../../data/processed/supervised_preparation/stage4_3/v1/audit.html), [relatório numérico](../../data/processed/supervised_preparation/stage4_3/v1/dataset_report.json), [janelas a revisar](../../data/processed/supervised_preparation/stage4_3/v1/dataset/windows_requiring_review.csv).

A verificação final de pytest, pip check, hashes e preservação será registrada em `verification.json`, na pasta da execução. A pasta original não contém repositório Git, portanto não foi possível consultar uma main remota.


## Verificações finais e limites observados

A suíte completa passou: **235 testes em 25,82 segundos**, incluindo 14 testes novos. `pip check` retornou `No broken requirements found.` Não houve instalação de dependências. A verificação detalhada de hashes, subconjuntos, índices, participantes e links locais está em `verification.json` da execução.

Foram concluídos **69/69 segmentos sem erro documentado**. Os 66 novos somam 7.942 frames; os 360 frames antigos foram reutilizados sem nova inferência ou recálculo geométrico. Todos os 8.302 PTS usados vieram do OpenCV, com índices/timestamps validados; não houve fallback. Isso não comprova alinhamento global com o CSV, que continua não calibrado: o vínculo usado são os intervalos locais visualmente aprovados no v3.

Os valores brutos mostram 723 observações ponto/frame com visibilidade baixa, 44 com presença baixa e 4.524 projeções fora da imagem. Esses motivos podem coexistir no mesmo ponto e não devem ser somados como frames únicos. A máscara estática aceita 98,08% das observações ponto/frame; os nove atributos têm cobertura média de 98,84%. Scores altos e detecção em 100% dos frames não comprovam precisão das articulações.

Das 867 células ausentes por frame: 713 decorrem de pontos rejeitados pela máscara, 138 são os dois atributos de movimento no primeiro frame dos 69 trechos, e 16 decorrem de vetores muito curtos/geometria degenerada. Nos agregados há 164 NaN, correspondentes a quatro estatísticas para 41 combinações atributo/janela com cobertura insuficiente. Nenhum valor foi substituído por zero ou imputado.

As 22 janelas incertas se dividem em **dez por pausa relatada sem limites exatos** (quatro de w17-row034 e seis de w18-row028) e **12 por observabilidade insuficiente de punhos/movimento** (quatro de cada um dos três polichinelos w16). A heurística de baixa velocidade não levantou novos candidatos de pausa nesta execução; isso não demonstra ausência de pausas. Os 12 casos de observabilidade não são pausas confirmadas. Esses alertas não revogam a aprovação dos clipes ou a revisão anterior dos três overlays w16.

O subconjunto de 244 janelas completas conserva as três classes em todos os grupos: 155 no treino, 29 na validação e 60 no teste. Há mais dez candidatas com NaN e 22 incertas separadas. A rosca na validação tem somente cinco janelas completas, todas do mesmo participante; as avaliações futuras serão exploratórias e limitadas pelo tamanho/diversidade. Há 15 segmentos na fila prioritária de auditoria (14 extrações novas e uma reutilizada). Os demais overlays novos também permanecem sem aprovação humana automática.

O runtime emitiu os mesmos tipos de aviso já observados no ambiente: suporte a tensores esparsos, realocação por alinhamento de memória e projeção `NORM_RECT`. O OpenCV também emitiu aviso da tag FOURCC VP80 no contêiner WebM. Não houve exceção no processamento concluído; as prévias foram decodificadas e permanecem material de auditoria, sem uma declaração automática de correção visual ou numérica.
