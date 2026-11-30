# Detector de repouso v1: calibração e medição

Gerado por `scripts/calibrate_rest_detector.py` em 2026-11-30T00:39:32. Todos os números abaixo saem de `data/processed/rest_detector/results.json` (não versionado).

## Método

- Estatística (`src/live/rest_detector.py`): em janelas de 1 s (30 quadros, passo 0,5 s), segundo maior desvio-padrão 2D entre 12 articulações principais (ombros, cotovelos, punhos, quadris, joelhos, tornozelos), dividido pelo comprimento do tronco. Janela sem pose suficiente tem score indefinido e não é repouso.
- Pose: MediaPipe PoseLandmarker full (float16 oficial), modo VIDEO, CPU, 1 pessoa, 30 FPS, lado maior 960 px.
- Amostra: até 12 séries rotuladas (uma por exercício, depois extras de agachamento, rosca e polichinelo) e até 12 intervalos por treino, até 20 s cada. Intervalo = entre séries consecutivas, cortando 2 s de cada borda, mantendo só os com pelo menos 6 s depois do corte.
- Calibração (limiar escolhido só aqui): w05, w11, w14, w16, w19. Medição (limiar congelado): w17, w12 (w17 é o participante de validação). Proibidos e nunca abertos: w13, w18, w20 (o script aborta se aparecerem).
- Critério: maximizar a acurácia balanceada (recall ativo + taxa de repouso nos intervalos)/2, com a restrição de pelo menos 98% das janelas ativas dos 3 exercícios do produto acima do limiar. O limiar final é o ponto médio até o próximo score observado.

## Limiar

**threshold = 0.01798** (comprimentos de tronco por janela de 1 s). Curva completa (4316 pontos) em `data/processed/rest_detector/calibration_curve.json`.

## Calibração

Janelas com score: 4315 de 4317. Recall dos exercícios do produto: 98.1%; intervalos classificados como repouso: 23.5% das janelas; acurácia balanceada: 61.1%.

| Exercício | Janelas | Recall ativo |
|---|---|---|
| bicep_curls (produto) | 369 | 95.7% |
| dumbbell_rows | 167 | 100.0% |
| dumbbell_shoulder_press | 184 | 99.5% |
| jumping_jacks (produto) | 74 | 100.0% |
| lateral_shoulder_raises | 172 | 100.0% |
| lunges | 195 | 100.0% |
| pushups | 171 | 99.4% |
| situps | 174 | 100.0% |
| squats (produto) | 379 | 100.0% |
| tricep_extensions | 182 | 94.5% |

Percentis do score por janela (calibração):

| Grupo | Janelas | p1 | p5 | p10 | p25 | p50 | p75 | p90 |
|---|---|---|---|---|---|---|---|---|
| ativo_produto | 822 | 0.015 | 0.022 | 0.027 | 0.041 | 0.185 | 0.421 | 0.583 |
| ativo_todos | 2067 | 0.016 | 0.026 | 0.035 | 0.104 | 0.258 | 0.410 | 0.544 |
| intervalo | 2248 | 0.003 | 0.005 | 0.007 | 0.020 | 0.089 | 0.202 | 0.317 |

## Medição (limiar congelado)

Janelas com score: 1627 de 1627.

Matriz de confusão por janela:

| Verdade \ Previsto | Ativo | Repouso | Sem score |
|---|---|---|---|
| Série rotulada | 704 | 4 | 0 |
| Intervalo | 613 | 306 | 0 |

Recall ativo por exercício (w17 + w12 juntos):

| Exercício | Janelas | Recall ativo |
|---|---|---|
| bicep_curls (produto) | 99 | 97.0% |
| dumbbell_rows | 44 | 100.0% |
| dumbbell_shoulder_press | 66 | 100.0% |
| jumping_jacks (produto) | 20 | 100.0% |
| lateral_shoulder_raises | 39 | 100.0% |
| lunges | 78 | 100.0% |
| pushups | 45 | 100.0% |
| situps | 78 | 100.0% |
| squats (produto) | 181 | 100.0% |
| tricep_extensions | 58 | 98.3% |

Percentis do score por janela (medição):

| Grupo | Janelas | p1 | p5 | p10 | p25 | p50 | p75 | p90 |
|---|---|---|---|---|---|---|---|---|
| ativo_produto | 300 | 0.019 | 0.029 | 0.039 | 0.097 | 0.291 | 0.537 | 0.720 |
| ativo_todos | 708 | 0.022 | 0.038 | 0.056 | 0.170 | 0.316 | 0.486 | 0.660 |
| intervalo | 919 | 0.003 | 0.004 | 0.006 | 0.012 | 0.040 | 0.119 | 0.272 |

Por treino:

- w17: recall dos exercícios: bicep_curls 96.1% (76 jan.), dumbbell_rows 100.0% (22 jan.), dumbbell_shoulder_press 100.0% (31 jan.), jumping_jacks 100.0% (20 jan.), lateral_shoulder_raises 100.0% (39 jan.), lunges 100.0% (39 jan.), pushups 100.0% (22 jan.), situps 100.0% (39 jan.), squats 100.0% (78 jan.), tricep_extensions 97.1% (35 jan.); intervalos: média de 22.4% das janelas em repouso, 1 de 12 com maioria em repouso, 0 nunca em repouso.
- w12: recall dos exercícios: bicep_curls 100.0% (23 jan.), dumbbell_rows 100.0% (22 jan.), dumbbell_shoulder_press 100.0% (35 jan.), lunges 100.0% (39 jan.), pushups 100.0% (23 jan.), situps 100.0% (39 jan.), squats 100.0% (103 jan.), tricep_extensions 100.0% (23 jan.); intervalos: média de 45.3% das janelas em repouso, 4 de 12 com maioria em repouso, 0 nunca em repouso.

Intervalos (w17 + w12): média de 33.8% das janelas em repouso; 5 de 24 intervalos com maioria em repouso; 0 totalmente em repouso; 0 nunca em repouso.

**Ressalva sobre os intervalos:** os intervalos do MM-Fit incluem caminhar, pegar e largar o peso, ajustar a posição e mexer no equipamento. Não são repouso puro (nos percentis acima, os intervalos têm uma cauda de scores muito baixos, pessoa parada, e uma massa bem acima do limiar, pessoa andando ou manuseando peso); portanto uma taxa de repouso baixa nos intervalos não significa que o detector falhe em reconhecer uma pessoa parada, e a medição aqui subestima a especificidade para repouso real. Além disso, o alinhamento fino dos rótulos com o vídeo não está totalmente confirmado em `docs/dataset.md` (offset de origem não resolvido); o corte de 2 s nas bordas reduz mas não elimina esse risco.

## Máquina de estados

Trecho contínuo de 300 s de w17 (séries + intervalos), entrar em repouso após 2.0 s e sair após 0.7 s, decisões a cada 0,5 s, estado inicial repouso.

- Séries rotuladas no trecho: 6; períodos ativos detectados: 16.
- Séries rotuladas com período detectado correspondente: 6; divididas em mais de um período: 0.
- Períodos ativos sem série rotulada: 10 (durações em s: [2.0, 17.0, 1.5, 1.5, 2.5, 12.0, 2.5, 6.5, 10.5, 7.0]).
- Erro mediano absoluto do início: 2.2 s; do fim: 5.5 s.
- Séries rotuladas (s, relativo ao trecho): [(2.0, 25.6, 'squats'), (59.8, 73.5, 'squats'), (101.7, 123.3, 'squats'), (145.7, 165.7, 'squats'), (215.0, 229.0, 'pushups'), (259.4, 274.0, 'pushups')]
- Períodos detectados (s): [(0.5, 27.0), (29.5, 31.5), (33.0, 50.0), (53.0, 54.5), (58.0, 81.0), (82.5, 84.0), (87.0, 89.5), (99.0, 125.0), (126.5, 138.5), (140.5, 143.0), (145.0, 176.5), (178.0, 234.5), (236.0, 242.5), (247.5, 279.5), (281.0, 291.5), (293.0, 300.0)]

## Comparação opcional: regressão logística

Treinada nas janelas de calibração com os 12 desvios por articulação; avaliada em 1090 janelas de w17+w12.

| Método | Recall ativo | Repouso nos intervalos | Acurácia balanceada | Recall produto |
|---|---|---|---|---|
| Regra (limiar) | 100.0% | 31.5% | 65.7% | 100.0% |
| Regressão logística | 84.1% | 87.0% | 85.6% | 80.6% |

## Limitações

- Amostra pequena (7 treinos, poucos participantes; sem os 3 do teste reservado) e cenário de academia com câmera fixa; celular em mãos, outro ângulo e roupas diferentes podem deslocar a escala do score.
- Janelas de séries só incluem os trechos centrais de séries rotuladas; transições e pausas dentro de uma série não são medidas.
- Detectores de pose tremem em pessoas paradas; o limiar absorve esse ruído só para as condições vistas.
- Exercícios com pouco movimento aparente (por exemplo, rosca com pouca amplitude ou tríceps) são os candidatos a serem confundidos com repouso; veja o recall por exercício acima.
- w12 não contém todos os exercícios (a lista no CSV termina antes), então o recall por exercício na medição vem sobretudo de w17.
