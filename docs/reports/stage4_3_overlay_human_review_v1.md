# Revisão humana dos overlays prioritários — Etapa 4.3

Origem: revisão visual relatada pelo usuário nesta conversa, com três esclarecimentos explícitos. O [feedback e as confirmações](stage4_3_overlay_review_v1_input.json) foram preservados. O [registro estruturado](stage4_3_overlay_human_review_v1.json) é uma cópia preenchida do template, vinculada ao relatório e aos hashes dos artefatos da execução v1.

Foram registrados **14 overlays novos aprovados: seis sem ressalvas e oito com ressalvas**. Os 52 overlays novos não examinados individualmente continuam pendentes. As três revisões anteriores de w16 permanecem separadas e preservadas. Não houve aprovação de precisão numérica, biomecânica, política integral ou desempenho de classificação.

| Segmento | Decisão | Observação |
| --- | --- | --- |
| w05-row028 | Aprovado | Usuário informou que é possível ver tudo. |
| w05-row029 | Aprovado | Aprovação explícita. |
| w05-row030 | Aprovado | Aprovação explícita. |
| w16-row032 | Aprovado com ressalvas | Cabeça e mãos cortadas. |
| w16-row033 | Aprovado com ressalvas | Mesmas ressalvas de row032. |
| w17-row025 | Aprovado com ressalvas | Pontos amarelos no cotovelo/braço direito; decisão confirmada após esclarecimento. |
| w17-row026 | Aprovado com ressalvas | Pontos amarelos quando o braço abaixa; decisão confirmada. |
| w17-row027 | Aprovado com ressalvas | Mesma limitação, com qualidade melhor segundo o usuário; decisão confirmada. |
| w17-row034 | Aprovado | Aprovação do acompanhamento corporal; pausa anterior permanece no registro de rótulos. |
| w18-row023 | Aprovado | Aprovação explícita. |
| w18-row028 | Aprovado | Usuário confirmou que havia digitado row038 por engano. A ressalva temporal anterior permanece. |
| w20-row025 | Aprovado com ressalvas | Parada relatada aproximadamente aos dois segundos. |
| w20-row026 | Aprovado com ressalvas | Parada relatada aproximadamente aos três segundos; mapeamento dos membros considerado correto. |
| w20-row027 | Aprovado com ressalvas | Esqueleto piscando/trocando de posição; aprovação com ressalva confirmada. A causa permanece não estabelecida. |

## Pontos amarelos e o gráfico de cobertura

Na prévia, amarelo/laranja indica ponto dentro da imagem cujo score de visibilidade/presença está baixo ou ausente. Não é reprovação automática nem prova de posição errada. As máscaras existentes já impedem o uso do ponto quando a política não é satisfeita; não foram alteradas para fazer o gráfico parecer melhor.

Os registros numéricos confirmam baixa visibilidade do cotovelo direito em:

| Segmento | Frames com visibilidade baixa | Total |
| --- | ---: | ---: |
| w17-row025 | 66 | 120 |
| w17-row026 | 57 | 120 |
| w17-row027 | 52 | 120 |

São 175 frames. O cotovelo direito participa tanto do seu próprio ângulo quanto do ângulo do ombro direito. Na validação, ambos têm 1.025 frames válidos entre 1.200, isto é, **85,4167%**, arredondados para **85,4%** no gráfico. Isso explica o destaque observado, sem confundir disponibilidade com acurácia.

## Esqueleto piscando em w20-row027

Há pose retornada nos 120 frames. Os registros contêm 130 alertas XY de ponto/transição, distribuídos em dez transições de frames, e quatro mudanças na condição de desenho de pontos. Alertas podem acompanhar movimento rápido real ou instabilidade da estimativa; mudança de cor/visibilidade também pode afetar o desenho. Esses números não estabelecem a causa do efeito relatado, nem comprovam defeito no MP4. A ressalva foi preservada, sem corrigir coordenadas ou aprovar precisão automaticamente.

## Aprovação do overlay e rótulos de pausa são decisões diferentes

A aprovação responde se o acompanhamento corporal parece coerente. Uma pessoa parada também pode ter um esqueleto bem estimado. Isso não torna uma janela parada um exemplo confiável de execução contínua do exercício.

As novas observações em **w20-row025 e w20-row026** afetam oito janelas de 30 frames, antes candidatas. Como não foram informados frames exatos da parada, todas as quatro janelas de cada trecho ficam conservadoramente sinalizadas para revisão de rótulo. Isso **não afirma que as oito sejam repouso**; algumas podem conter execução. Nenhum corte automático foi aplicado a partir de dois/três segundos.

As dez janelas de w17-row034/w18-row028 e as 12 de observabilidade limitada em w16 continuam sinalizadas. A aprovação dos overlays não apaga essas dúvidas anteriores. Os valores, máscaras, classes do MM-Fit e manifestos v3 foram preservados.

## Elegibilidade atualizada sem sobrescrever a execução

Foi criada uma camada nova em `data/processed/supervised_preparation/stage4_3/human_overlay_review_v1/`. A execução v1 e seus números continuam intactos como histórico. Os novos arquivos apenas selecionam linhas dos mesmos arrays e atualizam metadados de elegibilidade; X e y são idênticos às respectivas linhas originais.

| Conjunto | Antes desta revisão | Após sinalizar as oito janelas |
| --- | ---: | ---: |
| Candidatas completas | 244 | 236 |
| Candidatas com possíveis NaN | 254 | 246 |
| Janelas incertas | 22 | 30 |

Os dois conjuntos de candidatas se sobrepõem: as completas são um subconjunto das candidatas com possíveis ausências. Nenhuma feature foi recalculada ou imputada.

| Grupo | Agachamento completo | Rosca completa | Polichinelo completo |
| --- | ---: | ---: | ---: |
| Treino | 59 | 62 | 34 |
| Validação | 16 | 5 | 8 |
| Teste | 24 | 24 | 4 |

Os quatro candidatos completos de polichinelo no teste pertencem agora somente a **w20-row027**, que tem a ressalva de rastreamento. Portanto, a conclusão anterior de prontidão técnica precisa ser lida junto desta revisão: é recomendável identificar janelas de execução nos trechos com pausa e examinar essa ressalva antes do primeiro treinamento. Não é necessário repetir toda a revisão dos 69 clipes para resolver essas questões específicas; o foco é a elegibilidade das janelas afetadas.

Arquivos da camada nova:

- `candidates_complete_case.npz`: 236 janelas, mantendo os 36 atributos e metadados separados.
- `candidates_with_missing.npz`: 246 candidatas, com NaN e máscaras preservados.
- `uncertain_windows.npz`: as 30 janelas sinalizadas, sem alteração do alvo original.
- [additional_window_review.csv](../../data/processed/supervised_preparation/stage4_3/human_overlay_review_v1/additional_window_review.csv): lista exata das oito janelas novas para revisão.
- [label_eligibility_update.json](../../data/processed/supervised_preparation/stage4_3/human_overlay_review_v1/label_eligibility_update.json): números, justificativas e vínculos com o conjunto anterior.
- [validation.json](../../data/processed/supervised_preparation/stage4_3/human_overlay_review_v1/validation.json): validações e hashes.

A página e os metadados da execução v1 mantêm o estado histórico anterior à decisão humana; este relatório registra o estado posterior. Não foram reescritos os templates, resultados brutos, máscaras, features, manifestos, aprovações anteriores ou relatórios anteriores. Não houve downloads, nova inferência ou treinamento. O horário registrado é o do registro da decisão; o momento exato em que os clipes foram assistidos não foi informado.

A pasta continua sem repositório Git identificado, portanto não foi possível verificar uma main remota.
