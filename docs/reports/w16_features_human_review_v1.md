# MM-Fit w16 — revisão humana dos gráficos de atributos, v1

**Decisão:** o usuário considerou os gráficos visualmente coerentes para continuar os experimentos de engenharia de atributos e classificação. Origem: revisão humana relatada explicitamente nesta conversa; nome do revisor não informado.

> Os gráficos foram considerados visualmente coerentes para continuar os experimentos de engenharia de atributos e classificação. A aprovação não certifica precisão biomecânica nem valida o desempenho de um modelo de Machine Learning.

Registro em **16/11/2026, 00:52:33, America/Fortaleza** (03:52:33 UTC), horário consultado para registrar a decisão. A data/hora em que os gráficos foram examinados não foi informada. O [registro JSON](w16_features_human_review_v1.json) contém escopo, proveniência e hashes.

## Escopo

A decisão refere-se ao conjunto de gráficos de atributos XY da Etapa 3.3, execução `data/processed/features/w16/v2`, apresentado na entrega anterior:

- [Ângulos dos joelhos](../../data/processed/features/w16/v2/knee_angles.png).
- [Ângulos dos cotovelos](../../data/processed/features/w16/v2/elbow_angles.png).
- [Ângulos dos ombros](../../data/processed/features/w16/v2/shoulder_angles.png).
- [Distância entre tornozelos](../../data/processed/features/w16/v2/ankle_distance.png).
- [Deslocamento e velocidade do quadril](../../data/processed/features/w16/v2/hip_motion.png).

É uma avaliação qualitativa do conjunto; não foram fornecidos comentários individuais detalhados por figura. O JSON vincula a decisão aos arquivos exatos, aos metadados e às matrizes de atributos por SHA-256. O conjunto contém os três segmentos parciais w16, 360 frames e 12 janelas do participante 5.

## Limites e preservação

A autorização permite **continuar os experimentos exploratórios de atributos e classificação**. Ela não certifica precisão biomecânica ou numérica dos landmarks, nem valida desempenho de um modelo. As ausências, máscaras, ressalvas e limites de amostragem continuam registrados.

A avaliação integral da política da Etapa 3.2 permanece pendente. Esta decisão não estende aprovação aos sete gráficos de qualidade que não foram examinados na revisão parcial anterior. Os novos gráficos de atributos e os gráficos de qualidade anteriores têm escopos distintos.

Os relatórios anteriores e seus status históricos foram preservados, assim como dados brutos, máscaras e resultados de atributos. Este registro documenta a decisão posterior sem substituir o histórico. Nenhum treinamento foi executado nesta atualização.
