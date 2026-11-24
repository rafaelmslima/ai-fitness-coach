# rf_temporal_v1 — Resultados da Fase A

O modelo D atingiu o critério pré-definido já na grade de **5 observações/s**, com macro-F1 inclusivo de **0,9303** e cobertura de **43/45**. O sinal justifica uma Fase B controlada. O resultado vem de landmarks extraídos a 30 FPS e de dois participantes de validação. A câmera física, o rastreamento quando o detector recebe menos frames e a generalização ainda precisam de evidência.

## Dados e controles

O [protocolo](protocol.md) foi congelado no commit local `dd43cdf` antes do treino, com SHA-256 `b50adb645faf4e32530e4ea439038ecd8fd9126ed17802ac33b47f060670eee0`. O acervo tem **10 vídeos RGB e 21 CSVs**. A auditoria abriu os cabeçalhos dos sete vídeos de desenvolvimento (w05, w11, w12, w14, w16, w17 e w19). Todos reportaram 30 FPS e 1280×720. Nos 57 recortes, todos os PTS eram de `opencv_pos_msec`; o maior desvio de uma grade de 30 FPS relativa ao início foi cerca de 6,21 × 10⁻¹⁰ ms. São PTS observados dos arquivos. A taxa física de captura antes da codificação não foi medida.

| Grupo | Participantes | Recortes auditados | Janelas-alvo de 1 s | Agachamento / rosca / polichinelo |
| --- | --- | ---: | ---: | --- |
| Treino | 0, 1, 2, 5, 8 | 43 | 155 | 59 / 62 / 34 |
| Validação | 3, 6 | 14 | 45 | 28 / 9 / 8 |

Foram verificadas **6.780 poses** nos 6.780 frames de desenvolvimento. Os recibos conferiram os hashes de landmarks, máscaras e features históricas. Os recortes sem janela aprovada serviram apenas ao inventário, ou à calibração do filtro fixo quando pertenciam ao treino. Cada cenário de 1 s conservou as mesmas 155/45 janelas aprovadas. As pessoas 4, 7 e 9 ficaram fora das execuções experimentais e do cálculo de métricas. Na inspeção exploratória inicial de formato, uma busca abriu um NPZ de w13 e o esquema do consolidado que também contém a partição reservada. Essa leitura de inspeção não forneceu exemplos, estatísticas ou resultados ao estudo. O carregador experimental bloqueia a leitura da partição reservada e suas poses. O teste final continua fechado.

## Modelos e desempenho

- **A** reproduziu a avaliação histórica na validação com a matriz e o Random Forest congelados. Acurácia **39/45 (86,67%)** e macro-F1 **0,8767**. O resultado histórico no teste de 96,34% não entrou nas comparações.
- **B** ficou pendente. O [PR do EM-13](https://github.com/rafaelmslima/ai-fitness-coach/pull/42) ainda propõe estratégias em revisão. O adaptador EM-14 revisado não estava disponível.
- **C** treinou com 155 janelas a 30 FPS na [representação temporal](feature_schema_v1.json). Na validação fonte, acertou 41/45 e obteve macro-F1 de 0,9138.
- **D** usou a mesma representação, com 1.490 versões elegíveis das 155 janelas originais. Os dez cenários continham 1.550 candidatas de treino. Os pesos compensaram o número de versões de cada janela e o número de janelas de cada participante. Na fonte, o D acertou 45/45 nesta validação. As versões derivadas compartilham movimento e pessoa. O ganho médio de D sobre C nos seis alvos abaixo de 30 foi **0,1427** de macro-F1 inclusivo, acima do critério de 0,03.

Macro-F1 inclusivo conta uma abstenção como erro para a classe verdadeira. O macro-F1 elegível usa somente as janelas previstas. A cobertura se refere às 45 janelas de validação de 1 s de cada linha.

| Cenário | Mediana de observações/s | C · macro-F1 incl. | D · macro-F1 incl. | D · macro-F1 elegível | D · cobertura | D · acurácia incl. |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 5,00 | 0,6074 | 0,9303 | 0,9719 | 43/45 | 93,33% |
| 10 | 10,00 | 0,8487 | 1,0000 | 1,0000 | 45/45 | 100% |
| 15 | 15,00 | 0,8767 | 1,0000 | 1,0000 | 45/45 | 100% |
| Grade 20 | 20,00 | 0,9138 | 1,0000 | 1,0000 | 45/45 | 100% |
| Grade 24 | 24,00 | 0,9138 | 1,0000 | 1,0000 | 45/45 | 100% |
| Grade 25 | 25,00 | 0,9138 | 1,0000 | 1,0000 | 45/45 | 100% |
| Fonte 30 | 30,00 | 0,9138 | 1,0000 | 1,0000 | 45/45 | 100% |
| Variável 10/20 | 15,00 | 0,8950 | 0,9804 | 1,0000 | 44/45 | 97,78% |
| Perda aleatória a partir de 15 | 12,25 | 0,8586 | 0,9804 | 1,0000 | 44/45 | 97,78% |
| Rajada a partir de 15 | 13,75 | 0,7130 | 0,8171 | 1,0000 | 33/45 | 73,33% |

Os intervalos de 5, 10 e 15 foram aproximadamente 200, 100 e 66,67 ms. Nas grades 20, 24 e 25, ficaram entre 33,33 e 66,67 ms, portanto esses perfis são irregulares. O máximo observado foi 100 ms no perfil variável, 333,33 ms com perda aleatória e 466,67 ms com rajada. Na rajada, 12 janelas ficaram inconclusivas. Os motivos se sobrepõem: 11 lacunas excessivas, oito coberturas insuficientes e sete faltas de suporte para avaliar movimento. Essa queda mostra por que a média de observações/s e o F1 restrito às elegíveis precisam ser lidos junto com a cobertura.

Em 5 obs/s, houve duas roscas inconclusivas e um polichinelo previsto como agachamento. As 43 janelas elegíveis pareadas concordaram com a previsão de 30 FPS em **42/43**. No cenário de rajada, as 33 elegíveis concordaram com a fonte. Priorizando a cobertura, a rajada é um cenário de falha.

| D a 5 obs/s | Precision | Recall | F1 incl. | Classificáveis |
| --- | ---: | ---: | ---: | ---: |
| Agachamento | 0,9655 | 1,0000 | 0,9825 | 28/28 |
| Rosca | 1,0000 | 0,7778 | 0,8750 | 7/9 |
| Polichinelo | 1,0000 | 0,8750 | 0,9333 | 8/8 |

Na taxa mínima observada, o D teve 16/16 previsões corretas para a pessoa 3, que não tem polichinelos. Para a pessoa 6, teve 26/29, com cobertura de 27/29 e macro-F1 inclusivo de 0,8843. Os polichinelos de validação vêm todos dessa pessoa.

As matrizes são linhas de classe verdadeira e colunas agachamento/rosca/polichinelo/inconclusivo. A a 30: `[[22,6,0,0],[0,9,0,0],[0,0,8,0]]`. C a 30: `[[24,4,0,0],[0,9,0,0],[0,0,8,0]]`. D a 30: `[[28,0,0,0],[0,9,0,0],[0,0,8,0]]`. D a 5: `[[28,0,0,0],[0,7,0,2],[1,0,7,0]]`. As matrizes, métricas por classe e por pessoa, denominadores, concordância com 30 FPS e tempos de todos os cenários e ablações estão em `metrics.json`.

## Representação, ablações e estabilidade temporal

As nove features são agregadas em janelas sem sobreposição de 1 s. A versão principal pondera média e desvio populacional pelo tempo efetivamente respaldado por observações. Conserva apenas PTS reais e testa cobertura, número mínimo de amostras, lacunas e movimento. A velocidade usa ΔY/Δt. O deslocamento equivalente é velocidade/30. As quatro estatísticas das duas features tiveram correlação aproximadamente **1,0**, com resíduo algébrico máximo de 1,39 × 10⁻¹⁷. Essa redundância deve ser considerada antes de usar as importâncias para remover colunas. A maior importância por impureza em D foi o desvio da distância entre tornozelos (**0,126**), seguido do mínimo do joelho direito (**0,118**), do desvio da velocidade vertical (**0,098**) e do desvio do deslocamento equivalente (**0,094**). Essas importâncias são do modelo ajustado na amostra.

Em 43 pares elegíveis a 5 e 30, a diferença absoluta mediana para o mínimo do joelho esquerdo foi **2,57°** e para o máximo **0,14°**. A do máximo da velocidade vertical foi **0,456 comprimentos de tronco/s**. A sensibilidade à amostragem depende da estatística e da articulação.

| Ablação do D | Janelas-alvo de validação na fonte | Macro-F1 na fonte | Média nos seis alvos menores |
| --- | ---: | ---: | ---: |
| Principal · 1 s ponderado | 45 | 1,0000 | 0,9884 |
| Deslocamento bruto | 45 | 0,9543 | 0,9688 |
| Deslocamento acumulado | 45 | 1,0000 | 0,9884 |
| Peso por observação | 45 | 0,9764 | 0,9586 |
| Filtro em lote | 45 | 1,0000 | 0,9884 |
| Todo o histórico causal | 45 | 1,0000 | 0,9884 |
| Limiar fixo calibrado no treino | 45 | 1,0000 | 0,9884 |
| Janela de 1,5 s | 21 | 0,8489 | 0,8426 |
| Janela de 2 s | 22 | 0,7333 | 0,7333 |

A redução de denominador nas janelas longas decorre da exigência de cobertura por rótulos congelados. Os modelos longos também esperam 0,5 ou 1 s a mais para fechar uma janela. O desenho não permite atribuir a diferença de desempenho exclusivamente à duração.

A auditoria recomputou **400 janelas por política**, duas cadências (fonte e variável 10/20) nas 200 janelas aprovadas, em prefixos fechados no limite de cada janela. Nenhuma coluna, contagem ou razão de rejeição mudou, inclusive no lote nesses dados. O teste sintético acrescenta transições futuras e altera o resultado do MAD em lote. Histórico, janela passada e limiar fixo preservam o prefixo nesse teste. O experimento não reinicia o rastreador dentro de um recorte.

## Contador e próximos dados

Na fonte, o contador v2 retornou 9/9 contagens numéricas, **MAE 0,56** e **4/9** acertos exatos contra as referências humanas. Em todos os perfis subamostrados, houve **0/9** contagens numéricas, portanto MAE ficou indefinido. O contador quebra o trecho se os índices deixam de ser consecutivos, ainda que o intervalo PTS seja curto. Por exemplo, em w05-row022 a 5 obs/s os dois cotovelos preservaram **99,7% e 98,5%** da amplitude bruta original. Mesmo assim, 19 de 19 intervalos tinham salto de índice e os dois braços ficaram inconclusivos. A amostragem também afeta o encontro de extremos e ciclos parciais. Hoje o contador usa histerese e tempos em segundos para confirmação, ciclo, sincronização bilateral e observação contínua, além da adjacência ordinal e de quantis do trecho inteiro. Uma investigação separada pode distinguir amostragem deliberada de perda de suporte e reavaliar o tempo de confirmação e a calibração por braço com novos totais humanos.

**Recomendação.** Fazer a Fase B como piloto isolado. Começar com 5, 10, 15 e 30 obs/s, preservando duração e PTS, e comparar os landmarks reextraídos com Fase A antes de medir o classificador. Do lado Web, repetir pares com o mesmo Full e registrar observações/s, perdas e latência real em dispositivos representativos. A medição EN-01 de 56–63 ms por frame foi feita em replay desktop com Full/CPU. O presente estudo mede construção de features e inferência de classificação, sem incluir extração de pose. O polichinelo pede pelo menos **um participante de validação adicional e duas janelas elegíveis a 5 obs/s** para o critério mínimo. A rosca pede **três janelas elegíveis adicionais** nessa densidade. Para um primeiro piloto mais balanceado, estimar 12 clipes nativos de cerca de 4 s por perfil de captura, com dois clipes de cada exercício em cada um de dois participantes autorizados. Isso renderia cerca de 16 janelas candidatas por exercício e perfil antes dos filtros. O teste final permanece condicionado ao protocolo congelado, autorização e maior diversidade.

## Reprodução

Na worktree do experimento, use o Python e as dependências científicas locais. `--source` aponta para o checkout que contém os vídeos e artefatos já provisionados do histórico. Cada execução exige pasta de saída nova.

```powershell
python scripts/experiments/temporal_fps/run.py --source ../../.. --output .local/temporal-fps/v1
python scripts/experiments/temporal_fps/plot.py .local/temporal-fps/v1 --output .local/temporal-fps/v1/plots_final
python -m pytest tests/experiments/temporal_fps -q
```

A primeira Fase A levou **123,9 s** no ambiente local, incluindo leitura e hashes, avaliação e auditoria de prefixos. A construção principal levou 26,16 s, compartilhados por C e D. O ajuste levou 0,37 s em C e 0,70 s em D. Os `joblib` experimentais, inventário, recibo de pré-treino, schemas por ablação, métricas agregadas e gráficos permaneceram na pasta ignorada `.local/temporal-fps/v1`. O estudo validou novamente os SHA-256 da floresta, do schema e do manifesto congelados e do código do contador ao terminar.

Uma segunda execução reproduziu exatamente as métricas não temporais e os hashes dos dez modelos experimentais. O [manifesto leve](manifest_v1.json) registra os recibos, as versões e o limiar calibrado exclusivamente no treino. A suíte completa passou com 512 testes (20 novos), e `pip check` não apontou dependências quebradas.
