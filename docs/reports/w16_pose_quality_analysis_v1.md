# MM-Fit w16 — avaliação das poses, Etapa 3.2

Fonte: extração `mediapipe_full_run03`, três segmentos aprovados no manifesto v2, 120 frames cada. **Nenhuma nova extração de pose, correção de coordenadas, contagem de repetições ou classificação foi realizada.** A revisão visual anterior dos overlays permanece preservada em [seu relatório próprio](w16_pose_quality_human_review_v1.md).

Resultados finais desta auditoria: [HTML com gráficos e tabelas](../../data/processed/pose_quality/w16/v2/report.html), [JSON completo](../../data/processed/pose_quality/w16/v2/quality_report.json) e [política documentada](../pose_quality.md). A saída preliminar `v1` foi preservada; `v2` explicita a contagem de pares distintos de frames e separa as máscaras temporais XY/XYZ, sem mudar os limiares.

## Esquema confirmado

Os três NPZ contêm `(120,33,5)` para pontos de imagem e mundiais, com índices absolutos, sessão/segmento/classe, timestamps e máscara de detecção. Foram comparados exatamente com os 120 registros de cada JSONL, incluindo valores de coordenadas/scores e identificação. Os hashes dos arquivos coincidiram com a extração e com a revisão humana anterior. Pose presente em 360/360 frames; nenhum XYZ não finito, score ausente ou score fora de [0,1] nesta amostra.

## Cobertura da política estática

Uma observação é **um ponto em um frame**. Cada segmento tem 33×120 = 3.960 observações. Passar na máscara não significa precisão confirmada; falhar não reprova o segmento inteiro.

| Segmento | Observações que passam | Cobertura | Fora da imagem | Presença <0,5 | Visibilidade <0,5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Agachamento, w16-row001 | 3.840 / 3.960 | 96,97% | 120 | 0 | 0 |
| Rosca bíceps, w16-row024 | 3.960 / 3.960 | 100% | 0 | 0 | 0 |
| Polichinelo, w16-row031 | 2.882 / 3.960 | 72,78% | 1.078 | 1 | 0 |

A presença baixa do polichinelo já está entre as observações fora da imagem: não somar os dois motivos como se fossem exclusivos. Nenhum frame foi descartado por inteiro e nenhum valor bruto foi zerado.

- **Agachamento:** `left_foot_index` fica fora da imagem nos 120 frames. Quadris, joelhos e tornozelos, principais pontos deste exercício nos gráficos, passam na máscara estática nos 120 frames. Isso permite sua exploração sem exigir o ponto do pé para todo atributo.
- **Rosca:** todos os pontos passam na máscara estática; a visibilidade mínima do cotovelo direito é aproximadamente 0,793. Scores altos e ausência de alertas estáticos não eliminam a necessidade de avaliar os pontos conforme o atributo.
- **Polichinelo:** os punhos têm X/Y fora da imagem em 37 frames à esquerda e 28 à direita, deixando 83/120 e 92/120 observações elegíveis, respectivamente. Cabeça, dedos e pontas dos pés também apresentam projeções fora da imagem. Ombros, quadris e tornozelos passam nos 120 frames. A presença mínima de `left_foot_index` é aproximadamente 0,424 no frame 76689.

As estatísticas de cada um dos 33 pontos por segmento incluem visibilidade/presença, coordenadas de imagem/mundiais e variação entre frames. Consulte o JSON para valores completos, percentis, motivos e limiares; as tabelas HTML destacam as exclusões por ponto.

## Candidatos temporais: nenhuma conclusão automática de erro

Critério inicial por ponto/canal: `velocidade > max(piso, mediana + 6×1,4826×MAD)`, com 20 amostras mínimas para a referência robusta. Pisos: XY 1 diagonal de imagem/s; Z 2 unidades normalizadas/s. Nesta execução foram usadas 119 transições observadas por ponto, com PTS do OpenCV. Z não está em metros/s. A regra não foi calibrada com erros de referência.

| Segmento | Alertas XY | Alertas Z (ponto/transição) | Pares distintos de frames com alerta |
| --- | ---: | ---: | ---: |
| Agachamento | 0 | 48 | 13 |
| Rosca bíceps | 0 | 4 | 1 |
| Polichinelo | 0 | 80 | 17 |

Não são 132 erros confirmados: são **132 ocorrências ponto/transição**, distribuídas em 31 pares de frames dos três trechos. Um mesmo par pode sinalizar várias articulações. Todos os alertas desta configuração foram em Z; a ausência de alerta XY não prova que XY esteja correto. Movimento real rápido, perspectiva e instabilidade da profundidade podem explicar variações; essa análise não distingue suas causas.

Exemplos de articulações importantes para localizar nos gráficos/overlays:

| Exercício / ponto | Transição absoluta | Velocidade Z | Limiar Z |
| --- | --- | ---: | ---: |
| Agachamento / joelho direito | 4061 → 4062 | 3,093 | 2,436 |
| Rosca / punho direito | 61060 → 61061 | 3,514 | 2,163 |
| Polichinelo / punho esquerdo | 76675 → 76676 | 12,886 | 7,106 |

Os extremos dessas três transições passam na máscara estática. O evento não remove suas coordenadas. Somente a máscara temporal XYZ fica conservadoramente falsa para o par; a máscara temporal XY não é afetada por um alerta exclusivamente em Z. Nenhum alerta foi humanamente classificado como erro nesta etapa.

## Gráficos e máscaras gerados

São dez PNG com painéis X, Y, Z, visibilidade/presença e velocidades XY/Z, sempre esquerda/direita:

| Exercício | Gráficos |
| --- | --- |
| Agachamento | [Quadris](../../data/processed/pose_quality/w16/v2/w16-row001/hip.png), [joelhos](../../data/processed/pose_quality/w16/v2/w16-row001/knee.png), [tornozelos](../../data/processed/pose_quality/w16/v2/w16-row001/ankle.png). |
| Rosca | [Ombros](../../data/processed/pose_quality/w16/v2/w16-row024/shoulder.png), [cotovelos](../../data/processed/pose_quality/w16/v2/w16-row024/elbow.png), [punhos](../../data/processed/pose_quality/w16/v2/w16-row024/wrist.png). |
| Polichinelo | [Ombros](../../data/processed/pose_quality/w16/v2/w16-row031/shoulder.png), [punhos](../../data/processed/pose_quality/w16/v2/w16-row031/wrist.png), [quadris](../../data/processed/pose_quality/w16/v2/w16-row031/hip.png), [tornozelos](../../data/processed/pose_quality/w16/v2/w16-row031/ankle.png). |

Cada pasta contém `masks.npz`, com máscara estática, confiança para coordenadas mundiais, razões de exclusão e máscaras de transição XY/XYZ. Não contém landmarks corrigidos. O total de pares ponto/transição elegíveis é 3.808/3.761 (XY/XYZ) no agachamento, 3.927/3.923 na rosca e 2.746/2.693 no polichinelo; o máximo por trecho é 33×119 = 3.927.

## Revisão, preservação e avanço

A decisão qualitativa anterior continua: agachamento/polichinelo aprovados com ressalvas e rosca aprovada, liberados para engenharia exploratória. Os novos gráficos, alertas e política estão **pendentes de avaliação humana**; não houve aprovação gerada por scores. Há um [template simples](../../data/processed/pose_quality/w16/v2/review_template.json) com quatro status e um comando de validação descrito no [guia](../pose_quality.md#como-registrar-a-revisão-humana). Essa separação preserva a decisão anterior sem estendê-la automaticamente a conclusões numéricas novas.

Os hashes antes/depois dos **142 arquivos protegidos** coincidiram, incluindo dados originais, resultados anteriores da extração, manifestos e relatórios humanos anteriores. A auditoria final mediu 18,54 s após a validação inicial/fontes; não é benchmark de desempenho do modelo. Todas as saídas são derivadas, em pasta nova. Nenhum novo pacote precisou ser instalado; Matplotlib já disponível passou a dependência direta.

Para começar atributos, a base técnica está pronta: é necessário escolher os cálculos, seus pontos obrigatórios e a regra de validade de cada atributo/janela. Os alertas de Z merecem atenção antes de usar profundidade. Não usamos esta análise para aprovar um classificador ou afirmar generalização a outras pessoas.

## Testes e verificações finais

**138 testes passaram em 8,50 s**, mantendo os 102 anteriores e acrescentando 36 casos. Cobrem esquema NPZ/JSONL e divergências de valores/identificação, ausência de pose e scores opcionais, limites X/Y sem limitar Z, motivos sobrepostos, preservação dos arrays, saltos isolados, movimento rápido constante, lacunas e PTS inválidos, separação de alertas XY/Z, criação de gráficos, destinos protegidos e os quatro status de revisão. A primeira execução encontrou um parêntese não fechado no módulo novo; foi corrigido antes da análise real e a suíte final passou integralmente.

`pip check`: **No broken requirements found**. O template pendente passou em `validate-review`, sem converter esse resultado em aprovação humana. Uma auditoria separada confere os arquivos derivados e os hashes protegidos; o registro está em [validation_report.json](../../data/processed/pose_quality/w16/v2/validation_report.json).
