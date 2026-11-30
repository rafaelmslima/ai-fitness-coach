# Experimento 2: Random Forest com janelas sobrepostas (v1)

Resumo em uma frase: treinar a RF com janelas sobrepostas melhorou muito a validação (macro F1 0,877 para 0,976), mas no teste o resultado ficou idêntico ao da RF congelada (0,960). Não houve ganho mensurável no teste. É empate.

## 1. O que são "janelas sobrepostas"

Cada exemplo de treino é uma janela de 30 frames (cerca de 1 segundo) de um trecho de exercício já revisado. Nos dados originais as janelas não se tocam: frames 1-30, 31-60, 61-90...

Com janelas sobrepostas, a janela anda de 5 em 5 frames: 1-30, 6-35, 11-40, 16-45...

- Sai o mesmo trecho de vídeo, visto de vários "ângulos" de tempo. Cada janela tem features um pouco diferentes (média, desvio, mínimo e máximo dos 9 sinais).
- Não há rótulo novo, dado novo nem trabalho manual: são os mesmos segmentos revisados.
- Resultado: 155 janelas de treino viram **734** (14 candidatas foram descartadas por cobertura incompleta; as 155 originais continuam entre as 734, com features idênticas).
- A sobreposição vale **só no treino**. Validação (45 janelas) e teste (82 janelas) são exatamente os mesmos de antes, e as pessoas continuam separadas (treino 0, 1, 2, 5, 8; teste 4, 7, 9).

Por que pode ajudar: com poucas janelas, a floresta aprende regras ruidosas. Mais visões do mesmo movimento deixam as regras mais estáveis, sem custo de coleta.

## 2. Protocolo

Tudo foi escrito e congelado antes de qualquer treino novo em `docs/experiments/rf_overlap_v1.json` (parâmetros, caminhos e hashes SHA-256 dos dados e do código).

- RF **idêntica** à congelada: 200 árvores, profundidade máxima 5, `min_samples_split` 6, `min_samples_leaf` 3, `class_weight` balanceado, `max_features` sqrt. Só muda o conjunto de treino (734 janelas).
- Principal: `random_state` 42 (o mesmo da RF congelada). Secundário, para ver a variação da floresta: `random_state` 0 a 4, média e desvio padrão.
- Métrica principal: macro F1 no teste.
- Teste aberto uma única vez (`test_started.json` impede repetir). Sem refit com a validação.
- **Honestidade sobre a escolha:** esta variante foi escolhida **depois** de ver o resultado exploratório na validação (0,976). Escolher pela validação é permitido; o teste nunca foi usado para essa escolha. Este é o **terceiro uso do teste** no projeto (RF v1, CNN v1 e este), cada um com configuração congelada antes de abrir.

## 3. Resultados

CNNs: média ± desvio padrão sobre 5 sementes (valores do experimento 1). RF-overlap seeds 0-4: média ± desvio padrão sobre as 5 florestas.

| Modelo | Validação macro F1 | Validação acurácia | **Teste macro F1** | **Teste acurácia** |
|---|---|---|---|---|
| Dummy | 0,111 | 0,200 | 0,203 | 0,439 |
| RF congelada (155 janelas) | 0,877 | 0,867 | 0,960 | 0,963 |
| **RF-overlap, seed 42 (principal)** | 0,976 | 0,978 | **0,960** | 0,963 |
| RF-overlap, seeds 0-4 | 0,939 ± 0,035 | 0,942 ± 0,030 | 0,944 ± 0,032 | 0,956 ± 0,015 |
| CNN-A (sobreposta) | 0,790 ± 0,030 | 0,831 ± 0,033 | 0,950 ± 0,017 | 0,963 ± 0,019 |
| CNN-B (155 janelas) | 0,720 ± 0,025 | 0,756 ± 0,024 | 0,946 ± 0,009 | 0,968 ± 0,006 |

Detalhe das seeds 0-4 da RF-overlap no teste (macro F1): 0,960; 0,881; 0,960; 0,960; 0,960. Uma semente (1) pior puxa a média e o desvio. Na validação: 0,954; 0,874; 0,934; 0,954; 0,976.

**A validação reproduziu o resultado exploratório exatamente** (mesma matriz, macro F1 0,9764, diferença 0).

### Matrizes de confusão

Ordem: squats, bicep_curls, jumping_jacks. Linhas = verdadeiro, colunas = previsto.

| | Validação | Teste |
|---|---|---|
| RF congelada | `[[22,6,0],[0,9,0],[0,0,8]]` | `[[34,2,0],[0,36,0],[0,1,9]]` |
| RF-overlap seed 42 | `[[27,1,0],[0,9,0],[0,0,8]]` | `[[34,2,0],[0,36,0],[0,1,9]]` |
| CNN-A seed 0 (teste) | - | `[[34,1,1],[0,36,0],[0,1,9]]` |
| CNN-A voto das 5 sementes (teste) | - | `[[35,0,1],[0,36,0],[0,1,9]]` |

Na validação a sobreposição consertou 5 dos 6 agachamentos que a RF congelada confundia com rosca. No teste, os erros da RF-overlap (2 agachamentos para rosca, 1 polichinelo para rosca) são os mesmos 3 da RF congelada.

CNN-B: soma das 5 sementes no teste `[[172,0,8],[0,180,0],[0,5,45]]` (ver relatório do experimento 1).

## 4. A diferença é real? (82 janelas de teste, 22 segmentos)

Duas ferramentas:

- **McNemar exato:** olha só as janelas em que um modelo acerta e o outro erra. Se cada um "ganha" quase o mesmo número de vezes, não há evidência de que um seja melhor.
- **Bootstrap por segmento:** sorteia segmentos (não janelas) com reposição 10.000 vezes (seed 0) e recalcula a diferença; o intervalo de 95% mostra o quanto a diferença balança por sorte. Fazemos por segmento porque janelas do mesmo segmento (mesma pessoa, mesmo movimento) são parecidas e correlacionadas: tratá-las como 82 casos independentes faria o intervalo parecer mais estreito do que é. O número honesto de "repetições" é mais próximo dos 22 segmentos e das 3 pessoas.

Diferença = RF-overlap (seed 42) menos o outro modelo.

| Comparação | Só RF-overlap acerta | Só o outro acerta | p (McNemar) | Dif. macro F1 [IC 95%] | Dif. acurácia [IC 95%] |
|---|---|---|---|---|---|
| vs RF congelada | 0 | 0 | 1,00 | 0,000 [0,000; 0,000] | 0,000 [0,000; 0,000] |
| vs CNN-A seed 0 | 2 | 2 | 1,00 | +0,011 [-0,037; +0,099] | 0,000 [-0,049; +0,048] |
| vs CNN-A voto majoritário (5 sementes) | 1 | 2 | 1,00 | +0,002 [-0,042; +0,088] | -0,012 [-0,052; +0,025] |

Voto majoritário: para cada janela, a classe mais votada pelas 5 sementes da CNN-A (empate resolvido pela semente 0).

**Interpretação.** Contra a RF congelada não há nada a comparar: as duas acertam e erram exatamente nas mesmas 82 janelas (diferença zero, p = 1). Contra a CNN-A, as diferenças são de 0 a 1 janela (1 janela vale cerca de 1,2 ponto percentual) e todos os intervalos de confiança incluem zero com folga, na ordem de ±5 pp. Nenhum p-valor chega perto de 0,05. Isso é um **empate**: com 82 janelas de 3 pessoas, este teste não consegue distinguir modelos que diferem por 1 ou 2 pontos, e não deve ser lido como "são iguais", apenas como "não vemos diferença". Note também que a mesma RF-overlap, com outra semente da floresta (seed 1), cai para macro F1 0,881 no teste: a variação entre sementes (até 8 pp) é maior do que qualquer diferença entre os modelos.

## 5. O que isso significa para o projeto

- **Validação melhorou muito, teste não mexeu.** A validação (45 janelas, só 2 pessoas) tem poucos exemplos por classe e exagera diferenças; o teste (82 janelas, 3 pessoas) mostrou empate exato com a RF congelada. A melhora na validação seria o tipo de ganho que pode ser sorte da composição dos conjuntos.
- **"O gargalo é dado, não modelo": confirmado, com cautela.** Três famílias de modelo (RF, RF-overlap, CNN 1D com e sem sobreposição) chegam todas a macro F1 0,94 a 0,96 no teste, dentro do ruído. Mudar o modelo ou ampliar artificialmente as janelas não separou ninguém. O que muda a conclusão é ter mais **pessoas** e mais **variedade** (cada nova pessoa é uma repetição realmente independente), não mais um algoritmo. A sobreposição não cria pessoas novas: ela só reaproveita as mesmas 5 do treino.
- **A RF de produção não mudou** (`models/stage5_1/rf_v1`, congelada e intocada). Adotar a RF-overlap seria uma decisão separada do Rafael; pelos números não há razão forte para trocar. Se for adotada, a vantagem seria ligeiramente mais estabilidade na validação, ao custo de um treino um pouco maior (734 janelas em vez de 155, ainda em segundos).
- Limites herdados: 10 pessoas, 3 exercícios, só trechos anotados (sem descanso ou transição), nada disso mede precisão biomecânica.

## 6. Como reproduzir

```
.venv-cnn\Scripts\python.exe scripts\train_rf_overlap.py freeze --data-root <repo com data/processed>
.venv-cnn\Scripts\python.exe scripts\train_rf_overlap.py train  --data-root <repo com data/processed>
.venv-cnn\Scripts\python.exe scripts\train_rf_overlap.py test   --data-root <repo com data/processed>
```

Saídas (fora do Git): `data/processed/experiments/rf_overlap/v1/` (modelos joblib, `validation_metrics.json`, `test_metrics.json`, `test_predictions.csv` com a previsão de cada janela). As fases `train` e `test` recusam rodar de novo. Código: `src/models/rf_overlap_experiment.py`. Testes: `tests/test_rf_overlap_experiment.py`.
