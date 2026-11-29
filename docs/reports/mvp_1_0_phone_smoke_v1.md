# Smoke de formato com vídeos reais de celular

Verificação em 29/11/2026 com a API real da `main` em `d428793` e
MediaPipe 1.2.3. O cliente enviou os arquivos por HTTP em loopback.
O motor registrou localmente o mesmo resultado de oito campos e os
diagnósticos internos da análise. Os tempos abaixo são de ponta a ponta.
O objetivo era verificar a aceitação do formato e dos timestamps.
As saídas já foram observadas e estes três clipes ficam excluídos
da [avaliação externa cega](external_eval_protocol_v1.md).

## Resultado de upload por modo

| MP4 | OpenCV | `grid30` | Votos | `strict` | Tempo grid / strict |
|---|---|---|---|---|---:|
| `1000214711.mp4` | Android, 720 × 1280, rotação 90°, 232 quadros, 29,8901 FPS declarados | HTTP 200, rosca bíceps, `null` | 6/6 elegíveis, de 7 janelas | HTTP 422 `UNSUPPORTED_FPS` | 17,614 / 0,842 s |
| `WhatsApp Video 2026-11-17 at 09.11.01.mp4` | 478 × 850, 217 quadros, 30,0059 FPS declarados | HTTP 200, rosca bíceps, 3 repetições | 7/7 | HTTP 422 `UNSUPPORTED_FPS` | 13,215 / 0,306 s |
| `WhatsApp Video 2026-11-17 at 09.12.43.mp4` | 478 × 850, 225 quadros, 30,0061 FPS declarados | HTTP 200, rosca bíceps, 4 repetições | 7/7 | HTTP 422 `UNSUPPORTED_FPS` | 13,254 / 0,288 s |

Em `strict`, classe e contagem são `null`, a lista de avisos está vazia
e o metadado de reamostragem é `none; only CFR 30 FPS` nos três casos.
Em `grid30`, todos registraram `FPS_RESAMPLED` e `PARTIAL_TAIL`, além
dos avisos comuns de conjunto fechado, limite qualitativo, contagem
preliminar, adaptação por trecho, bordas e modalidade da rosca.
O Android registrou uma janela excluída e contagem inconclusiva.
O primeiro arquivo do WhatsApp também registrou `UNPAIRED_NOT_COUNTED`.

| MP4 | FPS pela mediana de PTS | Cadência | Maior lacuna | Fonte/detector | Snap | Nearest | Interp | Empty |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| Android | 30,0100 | Variável | 66,644 ms | 232/232 | 75 | 0 | 157 | 0 |
| WhatsApp 09.11.01 | 30,0100 | Constante | 33,411 ms | 217/217 | 160 | 0 | 56 | 0 |
| WhatsApp 09.12.43 | 30,0100 | Constante | 33,367 ms | 225/225 | 75 | 0 | 149 | 0 |

As contagens da tabela de `metadata["resampling"]` coincidem entre
posições planejadas e montadas. A grade é de 30 Hz.

## Contagem indisponível no Android

O contador retornou `one_or_both_arms_inconclusive` em modo
`undetermined_quality`. O diagnóstico de `per_arm` registra:

| Braço | Ciclos observados | Contagem por braço | Eventos na grade | Trechos válidos |
|---|---:|---:|---|---|
| Esquerdo | 2 | `null` | 52–75 e 175–201 | 0–137 e 139–231 |
| Direito | 3 | 3 | 49–76, 115–141 e 175–202 | 0–231 |

A posição 138, a 4,600 s, foi a única observação inválida no braço esquerdo
e o único reset. A quebra divide o trecho esquerdo durante o segundo
movimento observado no braço direito. As amplitudes estimadas dos dois
trechos válidos do braço esquerdo superaram o mínimo do contador.

A maior lacuna da fonte está entre 33,333 e 99,978 ms. A posição 2
foi interpolada nesse intervalo e passou pelas máscaras. A posição
inválida aos 4,600 s também é interpolada, entre os quadros 137 e 138
da fonte, em outro trecho. No diagnóstico pós-merge do #51, as máscaras
estáticas de ombro, cotovelo e punho estavam válidas nessa posição. A
distância projetada entre cotovelo e punho esquerdos era **0,54 px** na
grade, abaixo do mínimo geométrico de **1 px** para calcular o ângulo.
Entre os quadros de origem, o quadro 137 já estava abaixo do mínimo
(0,73 px) e o quadro 138 media 9,53 px. A grade usou 2,77% do segundo
quadro. O reset decorre dessa degeneração geométrica aos 4,600 s.
O resultado da API preserva a contagem indisponível.

## Repetição após as correções

No commit `06679c6`, os três corpos HTTP, diagnósticos de reamostragem e
arrays disponíveis coincidiram com a análise anterior. Os tempos
`grid30` / `strict` foram 14,408 / 0,779 s (Android), 9,519 / 0,239 s
(WhatsApp 09.11.01) e 9,671 / 0,265 s (WhatsApp 09.12.43).
[PR das correções](https://github.com/rafaelmslima/ai-fitness-coach/pull/51)

O teste em celular físico pela rede local segue no
[checklist de aceite](../mvp_final_validation_checklist.md).
