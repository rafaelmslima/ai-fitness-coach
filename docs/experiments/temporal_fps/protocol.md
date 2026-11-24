# rf_temporal_v1 — Protocolo antes do treino

## Hipóteses

Janelas definidas por segundos e derivadas com Δt medido podem tornar as previsões menos sensíveis à densidade de observação. Treinar com densidades misturadas pode melhorar o resultado a taxas menores frente ao treino só a 30 FPS. Comparar médias por observação e ponderadas pelo tempo ajuda a medir o efeito de aglomerar amostras. O resultado pode ser negativo por perda de extremos, cobertura insuficiente ou baixa diversidade de pessoas.

## Dados e denominador

A unidade é um intervalo dentro de um recorte revisado. Usar a divisão congelada `stage5_1_v1`, pessoas 0, 1, 2, 5 e 8 no treino e 3 e 6 na validação. As pessoas 4, 7 e 9 ficam reservadas. Nunca carregar suas poses, máscaras, features ou arquivos de teste para ajuste ou avaliação. As janelas de 1 s são exatamente os alvos de 30 frames já aprovados no manifesto (155 treino, 45 validação). Para 1,5 e 2 s, use apenas janelas por inteiro dentro do recorte cuja união de janelas aprovadas cubra todo o intervalo. Denominadores distintos serão informados. Métricas do teste histórico servem apenas de contexto. Avaliar no teste reservado exige congelamento novo e autorização específica.

Antes de usar um recorte, verificar recibos e SHA-256 de landmarks e máscaras, identidade, PTS brutos provenientes de `opencv_pos_msec`, ordenação, continuidade dos índices, geometria e procedência. Registrar FPS declarado pelo arquivo e cadência dos PTS auditados. Fase A usa apenas observações existentes, sem rodar o MediaPipe novamente. A duração total de recorte é último PTS menos primeiro mais a mediana do intervalo fonte, baseada na cadência auditada. Tolerância numérica nas fronteiras de 1 ns.

## Cenários de amostragem

CFR fonte usa todos os frames. Para alvos 5, 10, 15, 20, 24, 25 e 30, usar a primeira observação disponível no ou após cada tick e remover índices duplicados. Manter os PTS e índices originais. Recusar alvo acima da taxa medida da fonte. A média observada não certifica CFR. O cenário variável alterna 10 Hz e 20 Hz a cada 0,5 s. Dois cenários partem da grade de 15 Hz, com descarte Bernoulli de 20% ou uma rajada de 0,35 s com início sorteado de modo a caber no recorte. O sorteio usa seed 42 com derivação SHA-256 por segmento e cenário. Reportar PTS observados por segundo e min, mediana, P95 e máximo dos intervalos; a sequência variável documenta também a irregularidade sem perda simulada. Os dados são subamostras de poses obtidas a 30 FPS. A cadência nativa de novas câmeras e o comportamento do rastreador durante perdas exigem Fase B.

## Features e qualidade

Roscas, agachamentos e polichinelos têm o mesmo esquema experimental com 36 colunas. Reutilizar geometria e máscara estática canônicas dos seis ângulos e da distância entre tornozelos, com escala causal do primeiro tronco válido observado preservada desde o início do recorte. As alternativas da oitava feature são ΔY normalizado entre observações, velocidade × 1/30 s e soma assinada de ΔY válidos dentro da janela (sem computar movimento entre pares indisponíveis). A nona é ΔY/Δt real. Pares usam observações retidas adjacentes, ambas válidas, e máximo Δt de 0,25 s. NaN permanece ausente. Na variante equivalente, medir a relação linear com velocidade (incluindo verificação algébrica no mesmo suporte).

Filtrar velocidades XY em diagonais por segundo por articulação. Usar piso 1, mediana + 6 × 1,4826 × MAD e aquecimento de oito transições finitas. Comparar lote completo com a fórmula original como referência experimental, histórico estritamente anterior, histórico anterior dos últimos 2 s (principal) e limiar fixo max(1, P99 das velocidades elegíveis em todo treino fonte por articulação). O lote do MVP tem uma regra de aquecimento diferente e permanece intacto no modelo A. Nos causais nenhum frame posterior pode alterar janelas fechadas; testar inclusive com contraprova no modo em lote.

Janelas sem sobreposição de 1, 1,5 ou 2 s, fechadas no limite direito. Uma observação dentro da janela pode receber o intervalo entre ela e a observação anterior, cortado na fronteira esquerda, se ambas as poses estáticas relevantes ou o par temporal forem válidos. Intervalos maiores que 0,25 s recebem peso zero. Sem extensão depois da última amostra. Na agregação por tempo, usar esses pesos para média e desvio-padrão populacional. A variante por observação dá peso igual para esses dois momentos. Calcular mínimo e máximo entre observações válidas em ambas; comparar amplitudes entre densidades no mesmo intervalo.

Cada janela exige ao menos teto de 4 observações por segundo e gap máximo de 0,25 s incluindo as bordas. Cada feature exige ≥75% de valores válidos e ≥65% da duração com suporte temporal. Movimento exige ≥65% da janela com pares de pelo menos seis articulações principais e pelo menos um punho observados, e velocidade máxima ≥0,15 troncos/s em ≥20% desse suporte. Falhas de observabilidade geram rejeição explícita. Os limiares são experimentais e definidos antes dos resultados, sem imputação. Ausência de pose não é evidência de repouso.

## Modelos e ablações

- **A** usa a floresta congelada e a matriz de validação congelada, só no cenário compatível nativo.
- **B** depende de adaptador EM-13/EM-14 revisado e integrado. Apenas registrar sua disponibilidade, sem implementação paralela.
- **C** usa a representação temporal principal (1 s, média/desvio ponderados, ΔY equivalente a 1/30 s, filtro passado de 2 s) com treino na fonte.
- **D** mantém a mesma representação e inclui todos os cenários do treino. Peso da linha é inverso ao número de versões elegíveis daquela janela e ao número de janelas originais elegíveis da sua pessoa, normalizado a média 1. Versões derivadas nunca mudam de grupo.
- Ablações D trocam uma dimensão por vez, com ΔY bruto, acumulado, pesos por observação, filtro lote, todo o histórico, fixo, janela 1,5 s e janela 2 s. Modelo principal não será trocado por resultados das ablações. Ranqueamento exploratório causal de janelas de 1 s pela média do macro-F1 inclusivo nos seis FPS menores, seguido de melhor cobertura média e ordem declarada em empate.
- RF novo começa com os parâmetros históricos, sem busca de hiperparâmetros. Nenhum estimador recebe participante, FPS, cenário ou rótulo como entrada. Expor importância das features e a limitação de importância por impureza quando colunas estão correlacionadas.

## Métricas e decisão

Medir acurácia, macro-F1, precision, recall, F1 por classe, matriz de confusão com coluna inconclusiva, cobertura, proporção inconclusiva e motivos. Reportar métricas condicionais à elegibilidade e inclusivas, em que abstenção conta como erro para a classe verdadeira. Desagregar por cenário e pessoa, com macro-F1 da pessoa somente nas classes representadas. Medir concordância entre predições numéricas no mesmo alvo com fonte e declarar o denominador. Reportar segundos de construção/treino/predição. Os derivados são correlacionados; as evidências de generalização dependem das pessoas, especialmente para polichinelo.

Uma densidade regular pode ser chamada aceitável **nesta amostra** para D se cobertura ≥0,80, macro-F1 inclusivo ≥0,75, recall inclusivo de cada classe ≥0,65 e perda de macro-F1 ≤0,08 contra D na fonte. A fonte também precisa perder ≤0,05 contra A nas mesmas 45 janelas. A hipótese de benefício do augmentation requer ganho médio inclusivo D−C ≥0,03 nos seis FPS menores sem violar o critério da fonte. Cenários com perdas são reportados e não promovem uma densidade. Para recomendar generalização são necessários ao menos dois participantes de validação por classe com 10 janelas elegíveis no total por classe, repetição em clipes nativos e estabilidade causal. Nesta entrega, Fase B será recomendada apenas se houver sinal de robustez nas condições de Fase A e será planejada separadamente.

## Contagem

Executar o contador v2 intacto com classe humana e features originais subamostradas usando PTS/índices verdadeiros e máscaras originais. Usar somente as nove referências humanas do recorte exato. Medir MAE, acerto exato condicional e cobertura total, diferenciando posição do extremo perdido, perda de suporte e fragmentação imposta pelos índices. Diagnóstico preliminar, sem calibração com essas referências ou mudanças no contador.
