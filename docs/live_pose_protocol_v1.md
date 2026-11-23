# RA-13 — Protocolo live-pose/1

Proposta para revisão de Rafael e Emanuel, com Emersom na revisão da fronteira com React. O protocolo descreve amostras de pose e diagnósticos de um bloco. A RA-13 entrega registro e comparação **offline**. O [contrato REST v1](api_contract.md) continua sendo o contrato de upload. Veja também a [decisão de arquitetura](adr/0004-live-pose-browser-server.md) e o [procedimento de comparação](live_pose_parity.md).

## Representação

O [JSON Schema](contracts/live_pose_v1.schema.json) define `header`, `sample` e `status` separadamente. O arquivo de comparação tem um `header` seguido do array ordenado `samples`. Mudanças incompatíveis nas coordenadas, no relógio, na estrutura ou na semântica da ausência exigem outra versão do protocolo e nova avaliação científica.

| Campo | Regra |
| --- | --- |
| `header.protocol` | Valor literal `live-pose/1`. |
| `header.width`, `header.height` | Dimensões em pixels da imagem efetivamente enviada ao MediaPipe. Constantes no bloco. |
| `header.pose_model_sha256` | SHA-256 dos bytes do arquivo Pose Landmarker. |
| `header.runtime` | `kind` (`python` ou `web`), `sdk_version`, `delegate` (`CPU` ou `GPU`). Em evidência de bancada, informar também navegador, SO e classe do dispositivo em `environment`. |
| `header.source_sha256` | Hash do MP4 conhecido para o ensaio pareado. `null` para captura sem arquivo. |
| `sample.frame_index` | Inteiro seguro JS, zero no primeiro frame. Uma posição por frame na linha do tempo da fonte, mesmo quando a aplicação perde o frame. |
| `sample.timestamp_ms` | Tempo real do frame em ms, relativo ao primeiro (`0`). Preservar frações e ordem de origem. |
| `sample.state` | `pose`, `no_pose` (frame analisado, sem detecção) ou `frame_lost` (frame conhecido, sem resultado de pose). |
| `sample.landmarks` | Em `pose`, 33 linhas em ordem MediaPipe, cada uma com `[x, y, z, visibility, presence]`. Campo indisponível vira `null`. Para `no_pose` ou `frame_lost`, o campo inteiro é `null`. |
| `sample.rgb_sha256` | Somente no ensaio pareado, calcular para cada frame recebido, inclusive `no_pose`. SHA-256 de RGB uint8 intercalado, ordem de linhas do topo para baixo, sem alfa, padding ou cabeçalho. Omitir em `frame_lost`. |

Valores de landmark devem ser finitos e caber no intervalo numérico de float32. Preserve coordenadas fora do enquadramento, scores baixos e scores fora do intervalo como vieram do SDK para que a máscara identifique a causa. O cliente preserva `null` explicitamente quando a presença individual estiver ausente. A interface oficial Web define `presence` como opcional. A existência do campo na tipagem não demonstra sua disponibilidade em uma combinação específica de SDK, WASM e modelo. [Interface NormalizedLandmark do Google](https://developers.google.com/edge/api/mediapipe/js/tasks-vision.normalizedlandmark)

X e Y são normalizados pela largura e altura da **imagem de inferência**, com origem no canto superior esquerdo. Os lados esquerdo/direito são os do corpo, conforme os índices MediaPipe. Z é profundidade relativa normalizada. O v1 exige imagem orientada na vertical do corpo e sem espelhamento de selfie, recorte, barras ou alteração de proporção na preparação do ensaio pareado. O espelho da prévia pode ser aplicado só na exibição. Landmarks mundiais, classes, dados pessoais, URLs, vídeo e áudio ficam fora do payload. O identificador efêmero da sessão fica no contexto externo ao registro.

## Relógio, perdas e qualidade insuficiente

- Para clipes diagnósticos, reproduza os PTS fracionários fornecidos pela referência. Envie ao Pose Landmarker Web em `VIDEO` o timestamp arredondado de maneira igual ao Python (`round` para o par mais próximo em empate). Envie no registro o timestamp fracionário. O cálculo de velocidade usa a diferença real entre os dois PTS, em segundos. [Método detectForVideo](https://developers.google.com/edge/api/mediapipe/js/tasks-vision.poselandmarker)
- Para uma futura captura, use um relógio de frame da fonte que progrida e seja observável. Por exemplo, registre e verifique `mediaTime × 1000` e a diferença de `presentedFrames` em `requestVideoFrameCallback`. `mediaTime` pode ser zero em streams ao vivo, e callbacks podem pular frames. Registre a indisponibilidade se a fonte não fornecer evidência suficiente. Relógio de entrega do callback serve para medir latência. [Rascunho WICG de requestVideoFrameCallback](https://wicg.github.io/video-rvfc/)
- A referência é CFR 30 FPS. Para cada frame `i`, com início em zero, a distância de `i × 1000/30` deve ser no máximo 0,5 ms, conforme a tolerância de PTS do motor RA-03. Trinta callbacks por segundo em média não provam essa cadência. VFR e outras taxas podem ser registrados para diagnóstico e ficam inelegíveis para o RF v1. Não use um relógio sintético, duplicação, interpolação ou reamostragem para simular CFR.
- Se um frame se perdeu, informe `frame_lost` quando o timestamp real for conhecido. Senão, preserve o salto entre índices conhecidos. A ferramenta invalida o bloco para comparação. Na futura sessão, encerre o bloco no primeiro sinal de perda, mudança da fonte, atraso sem ordem garantida ou reconexão. Descarte a janela parcial e reinicie índices, relógio, rastreador e âncora no próximo bloco. Nunca reordene ou emende amostras.
- Um frame `no_pose` conserva o índice e o PTS e reduz a cobertura. As transições adjacentes ficam inválidas. Uma janela pode continuar elegível se cumprir todas as condições de qualidade. Ausência de pose é um estado de observação e não constitui uma classe de repouso.
- O perfil diagnóstico inicial limita um bloco a 900 amostras, com PTS em `[0, 30000)` ms. É um limite de trabalho desta proposta. Os limites operacionais de filas, tempo de retenção em memória e taxa de envio por sessão dependem do protótipo. Se houver sobrecarga, sinalize a perda e interrompa a inferência do bloco antes de acumular trabalho.

O objeto diagnóstico separado (`$defs/status`) permite `code` e opcionalmente `frame_index`. O transporte futuro poderá usá-lo sem expor dados do corpo na mensagem.

| Estado | Condição e ação |
| --- | --- |
| `PROTOCOL_MISMATCH`, `INVALID_SAMPLE`, `SESSION_ORIGIN` | Versão, forma ou origem do bloco inválida. Recusar o bloco. |
| `FRAME_ORDER`, `TIMESTAMP_ORDER` | Duplicata, regressão ou relógio sem informação válida. Recusar e reiniciar a coleta quando a fonte se estabilizar. |
| `FRAME_GAP`, `UNSUPPORTED_CADENCE` | Perda ou cadência incompatível. Registrar diagnóstico e suspender classificação do bloco. |
| `INSUFFICIENT_OBSERVABILITY` | Suporte abaixo dos requisitos ou janela sem evidência suficiente. Estado inconclusivo, sem classe. |
| `SESSION_LIMIT`, `SOURCE_CHANGED`, `CAPTURE_UNAVAILABLE` | Limite atingido, orientação/resolução/origem mudou ou captura foi interrompida/negada. Encerrar o bloco e liberar o estado. |

## Auditoria dos nove atributos

A implementação canônica está em [features/extraction.py](../src/features/extraction.py), [pose/quality.py](../src/pose/quality.py) e [models/video_engine.py](../src/models/video_engine.py). Multiplicar `x × largura` e `y × altura` converte para pixels antes da geometria. Ângulos medem a abertura entre dois vetores com vértice na articulação central, em graus de 0 a 180. Os dois vetores precisam ter pelo menos 1 px.

| Ordem | Feature | Landmarks MediaPipe e unidade |
| ---: | --- | --- |
| 1 | `left_knee_angle_deg` | 23–25–27, graus |
| 2 | `right_knee_angle_deg` | 24–26–28, graus |
| 3 | `left_elbow_angle_deg` | 11–13–15, graus |
| 4 | `right_elbow_angle_deg` | 12–14–16, graus |
| 5 | `left_shoulder_angle_deg` | 23–11–13, graus |
| 6 | `right_shoulder_angle_deg` | 24–12–14, graus |
| 7 | `ankle_distance_body` | Distância Euclidiana XY entre 27 e 28, dividida pelo comprimento de referência do tronco |
| 8 | `hip_vertical_displacement_body` | Diferença no Y do ponto médio de 23 e 24 entre frames consecutivos, dividida pela mesma escala, em comprimentos de tronco por transição |
| 9 | `hip_vertical_velocity_body_per_s` | Deslocamento anterior dividido pelo Δt real em segundos, em comprimentos de tronco por segundo |

A âncora é a média dos comprimentos 11–23 e 12–24 no **primeiro** frame com os quatro pontos válidos e ambos os comprimentos ≥1 px. A média tem que ser ≥20 px. A âncora fica fixa por bloco. Abertura e deslocamento usam a escala só quando ela já existe. Deslocamento e velocidade dão positivo para baixo (eixo Y da imagem) e exigem os dois quadris válidos em ambos os frames, âncora em ambos e pares temporais XY válidos. A primeira amostra tem deslocamento e velocidade ausentes.

A máscara estática exige pose detectada, XYZ finitos, XY em `[0,1]` e **ambos** os scores no intervalo `[0.5,1]`. Z participa dessa validade estática. A geometria das features usa apenas XY. A máscara de pares XY exige índices consecutivos, pontos estáticos válidos nos dois frames e ausência de salto XY. O salto é avaliado em diagonal da imagem por segundo, por articulação. Com menos de 20 transições observáveis, o limite é 1 diagonal/s. Com suporte suficiente, ele é `max(1, mediana + 6 × 1,4826 × MAD)`, em que MAD é o desvio absoluto mediano. Alertas isolados de Z não excluem um par XY. Essa estimativa usa as transições do bloco offline inteiro. Reproduzir um prefixo com a informação disponível no momento da janela pode mudar a máscara.

## Formação das 36 colunas

1. Partir do primeiro frame do bloco e formar janelas fechadas de 30 frames consecutivos, passo 30, sem sobreposição. A janela representa 1 s de captura a 30 FPS e há cerca de 966,7 ms entre o primeiro PTS e o último. Descartar a cauda parcial para fins de previsão e contabilizá-la no diagnóstico.
2. Cada feature exige pelo menos 24/30 valores válidos. Calcular por feature a média, desvio-padrão **populacional** (`ddof=0`), mínimo e máximo dos valores válidos, nessa ordem. Assim as primeiras quatro colunas são `left_knee_angle_deg__mean`, `__std`, `__min`, `__max`, seguidas das quatro do joelho direito, até a velocidade do quadril. A lista completa é verificada contra o esquema congelado. Intermediários ausentes permanecem `NaN` e máscara falsa.
3. Preservar a triagem RA-03 de movimento. Ela requer pelo menos 6 das 12 articulações principais em pelo menos 80% dos pares internos da janela, com um punho válido por par contado. Marca pouco movimento quando 80% ou mais dos pares observáveis têm velocidade máxima entre as articulações abaixo de 0,15 troncos/s. Qualquer alerta, falta de cobertura ou valor não finito impede a previsão dessa janela.
4. Apenas a matriz `float64` de 36 colunas ordenadas entra no RF. Cobertura, índice, timestamp, dimensões, identificação do segmento e classe humana ficam separados. O classificador tem três classes (`squats`, `bicep_curls`, `jumping_jacks`). Cobertura mede disponibilidade dos dados e não é confiança do classificador.

## Revisão do contrato

- **Emanuel** valida a ordem dos campos, o relógio disponibilizado pelo navegador, a exportação de `presence` por articulação e o intervalo real entre frames na EN-01. Use o [procedimento de comparação](live_pose_parity.md).
- **Rafael** revisa cadência, máscaras, normalização, cobertura, identidade dos artefatos e estabilidade por prefixo.
- **Emersom** revisa os estados para informar espera por janela, observabilidade insuficiente, pausas na captura e encerramento. A UI pode mostrar esses estados sem exibir uma classe fictícia. Upload, demonstração e contratos REST continuam em seus fluxos próprios.
