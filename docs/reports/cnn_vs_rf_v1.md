# Experimento 1: CNN 1D vs Random Forest (v1)

Resumo em uma frase: com os mesmos dados e a mesma divisão por participante, a CNN 1D empata com a Random Forest (RF) congelada no teste. A diferença é de 1 a 2 pontos percentuais, menor que o ruído deste conjunto.

## 1. O que é uma CNN 1D aqui

A RF olha para 36 números por janela (média, desvio, mínimo e máximo de 9 sinais ao longo de 1 segundo). Esses números resumem a janela e descartam a ordem dos frames. A CNN 1D recebe a janela inteira como uma pequena série temporal, 9 sinais x 30 frames, e aprende sozinha quais "formas" de movimento importam. Ela desliza filtros curtos (5 frames) pelo tempo e, no fim, faz a média do que encontrou.

```
entrada (9 sinais x 30 frames), padronizada por sinal
  -> Conv1d 9->32, janela 5  -> BatchNorm -> ReLU
  -> Conv1d 32->32, janela 5 -> BatchNorm -> ReLU
  -> média no tempo (global average pooling)  -> 32 números
  -> Dropout 0.3 -> Linear 32->3
saída: squats / bicep_curls / jumping_jacks
```

- Parâmetros treináveis da CNN: **6.851**.
- RF congelada: 200 árvores de profundidade máxima 5. Não tem "parâmetros" no mesmo sentido, são regras de decisão (limiares) em vez de pesos.
- Treino: Adam (lr 1e-3, weight decay 1e-4), lotes de 32, 150 épocas fixas, sem parada antecipada, entropia cruzada com peso por classe (balanceado, como a RF). Aumento de dados só no treino: ruído gaussiano (sigma 0,05), escala de amplitude U(0,9; 1,1) e deformação temporal (velocidade U(0,9; 1,1)).
- Nenhuma busca de hiperparâmetros. Tudo foi declarado antes (`docs/experiments/cnn1d_v1.json`, com hashes do código e dos dados) e o teste foi aberto uma única vez.
- Variantes: **CNN-A** treina com janelas sobrepostas (passo de 5 frames, 734 janelas, mesmos segmentos de treino revisados). **CNN-B** treina exatamente nas 155 janelas originais. A diferença entre as duas mostra o efeito da sobreposição.
- 5 sementes (0 a 4) por variante.

## 2. Dados: como as sequências foram reconstruídas

Os sinais por frame já estavam salvos (`frame_features.npz` da etapa 4.3.2). Nenhuma pose foi extraída de novo. Para cada janela dos splits originais (155 treino, 45 validação, 82 teste, mesmos `window_id`), peguei os 30 frames e os 9 sinais. Aplicando a agregação do próprio projeto (`aggregate_windows`) às sequências reconstruídas, obtive as 36 features guardadas.

**Prova de consistência: diferença máxima = 0,0** (treino, validação e teste, 282 janelas, nenhuma exceção).

- O projeto não interpola frames ausentes. Ele agrega só os frames válidos e exige cobertura de pelo menos 80% por sinal. Por isso a prova usa a sequência bruta, com NaN nos buracos.
- Para entrar na CNN, os buracos (poucos) são preenchidos por interpolação linear dentro da janela, com as bordas repetidas.
- Janelas sobrepostas: 748 candidatas, 14 descartadas por cobertura incompleta (mesma regra das 36 features válidas), 734 mantidas. As 155 originais estão entre elas, com as mesmas 36 features (diferença 0,0). Nenhuma janela caiu sobre trecho `needs_review`.
- Validação e teste continuam exatamente as janelas originais.

## 3. Resultados

Dummy é o classificador que sempre responde a classe mais frequente. Os valores da RF vêm dos arquivos de métricas dela (congelada, nada foi retreinado). CNNs: média ± desvio padrão sobre 5 sementes.

| Modelo | Validação macro F1 | Validação acurácia | **Teste macro F1** | **Teste acurácia** |
|---|---|---|---|---|
| Dummy | 0,111 | 0,200 | 0,203 | 0,439 |
| RF (congelada) | 0,877 | 0,867 | **0,960** | 0,963 |
| CNN-A (sobreposta) | 0,790 ± 0,030 | 0,831 ± 0,033 | **0,950 ± 0,017** | 0,963 ± 0,019 |
| CNN-B (155 janelas) | 0,720 ± 0,025 | 0,756 ± 0,024 | **0,946 ± 0,009** | 0,968 ± 0,006 |

Ordem das classes nas matrizes: squats, bicep_curls, jumping_jacks. Linhas = verdadeiro, colunas = previsto.

**Teste**

- RF: `[[34,2,0],[0,36,0],[0,1,9]]`
- CNN-A, soma das 5 sementes (divida por 5 para a média): `[[170,6,4],[0,180,0],[0,5,45]]`
- CNN-B, soma das 5 sementes: `[[172,0,8],[0,180,0],[0,5,45]]`

Por semente, o teste da CNN-A ficou em macro F1 0,920 a 0,969 e o da CNN-B em 0,938 a 0,957.

**Validação (apenas para relatar)**

- RF: `[[22,6,0],[0,9,0],[0,0,8]]`
- CNN-A, soma das 5 sementes: `[[122,18,0],[0,45,0],[20,0,20]]`
- CNN-B, soma das 5 sementes: `[[105,30,5],[0,45,0],[20,0,20]]`

### Que erros cada modelo comete

- **Agachamento (squats):** a RF confunde 2 de 36 com rosca (bicep_curls). A CNN-A erra em média 1,2 de 36 para rosca e 0,8 para polichinelo. A CNN-B erra quase só para polichinelo (1,6 de 36), nunca para rosca.
- **Rosca:** todos acertam 36 de 36.
- **Polichinelo (jumping_jacks):** a RF e as duas CNNs erraram 1 de 10 janelas, sempre para rosca. Em todas as sementes das CNNs o erro foi o mesmo (1 janela), o que sugere uma janela difícil (não verifiquei se é a mesma janela da RF).
- **Validação:** as CNNs erraram 4 das 8 janelas de polichinelo (participante 6), todas acertadas pela RF, e confundiram agachamento com rosca mais do que a RF. A validação tem só 2 participantes, então esse número é frágil.

### Exploratório (somente validação, não faz parte da comparação predeclarada)

A RF com as mesmas 36 features, treinada nas 734 janelas sobrepostas, deu na validação macro F1 0,976 e acurácia 0,978, contra 0,877 e 0,867 com as 155 originais. Ou seja, a sobreposição parece ajudar também a RF. Isso não foi testado no teste (e não deve ser, para não reabrir o protocolo). Para o teste, a RF oficial continua sendo a congelada.

## 4. Interpretação honesta

- **Empate no teste.** RF 0,960, CNN-A 0,950 ± 0,017, CNN-B 0,946 ± 0,009. A diferença é de 1 a 2 pp. O conjunto de teste tem 82 janelas, então 1 janela vale cerca de 1,2 pp de acurácia. Diferenças de 2 a 3 pp contam como empate. A RF é um único modelo e a CNN tem variação entre sementes (até 5 pp entre a melhor e a pior semente da CNN-A).
- **Janelas não são independentes.** Janelas do mesmo segmento e da mesma pessoa são parecidas entre si. Na prática há 3 pessoas no teste, e 10 pessoas no total. Um erro de uma pessoa vira vários erros seguidos.
- **A CNN não ganhou da RF.** O argumento para a CNN seria usar a ordem temporal. Aqui, com 1 s por janela e poucos dados, a RF com 36 resumos já faz o trabalho. Uma CNN não é necessariamente melhor nesse regime, e o resultado não mostra o contrário.
- **Validação pior que teste, nas CNNs.** Na validação (participantes 3 e 6) as CNNs ficaram claramente abaixo da RF, no teste não. A validação tem 45 janelas e só um participante com polichinelo. Isso mostra que a ordem do ranking pode mudar de acordo com quem está no conjunto, mais um motivo para não concluir pela diferença pequena.
- **Sobreposição (CNN-A vs CNN-B):** ajudou muito na validação (0,79 vs 0,72) e praticamente nada no teste (0,950 vs 0,946). Não dá para afirmar um efeito.
- Nenhuma variante ficou no nível do dummy na validação, então nenhuma correção predeclarada foi usada.
- Limites herdados: 10 pessoas, 3 exercícios, só trechos anotados de exercício (sem descanso ou transição). Não são medidas de precisão biomecânica.

## 5. Tempo de treino (CPU, máquina ocupada)

- CNN-A: cerca de 22 s por semente (109 s para 5 sementes).
- CNN-B: cerca de 5 s por semente (25 s para 5 sementes).
- Fase de validação completa (10 treinos + a RF exploratória): cerca de 2,5 min, com prioridade baixa, 4 threads de torch e outro processamento rodando.
- A RF treina em poucos segundos ou menos (o tempo exato dela está em `validation_metrics.json` do experimento 5.1).

## 6. Como reproduzir

```
.venv-cnn\Scripts\python.exe scripts\train_cnn.py freeze --data-root <repo com data/processed>
.venv-cnn\Scripts\python.exe scripts\train_cnn.py train  --data-root <repo com data/processed>
.venv-cnn\Scripts\python.exe scripts\train_cnn.py test   --data-root <repo com data/processed>
```

Saídas (fora do Git): `data/processed/experiments/cnn1d/v1/`. As fases `train` e `test` recusam rodar de novo. Ambiente: `requirements-cnn.txt` (torch 2.10.0 CPU, numpy 2.5.5, scikit-learn 1.9.0).

## 7. Seguimento: RF com janelas sobrepostas

O resultado exploratório da seção 3 foi avaliado de forma formal em `docs/reports/rf_overlap_v1.md` (protocolo congelado antes, teste aberto uma vez). Números principais: a RF-overlap (seed 42) tem validação macro F1 0,976 (a RF congelada tem 0,877) e **teste macro F1 0,960, idêntico ao da RF congelada** (mesmas 3 janelas erradas; McNemar p = 1,0). Com as seeds 0 a 4, teste 0,944 ± 0,032. Contra a CNN-A, McNemar p = 1,0 e os ICs 95% por segmento incluem zero. É empate; a RF de produção continua a congelada.
