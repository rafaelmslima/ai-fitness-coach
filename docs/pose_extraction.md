# Extração exploratória de poses — Etapa 3.1

Esta etapa produz estimativas de pontos corporais dos **três interiores aprovados** do MM-Fit w16. O nome do exercício vem da seleção humana; o MediaPipe não está classificando exercícios. Não há treinamento, contagem de repetições ou interface de produto.

## Ambiente e modelo

Verificado localmente em 15/11/2026: Python 3.14.7 no Windows, MediaPipe **1.2.3**, OpenCV contrib **5.0.0.93** (`cv2` informa 5.0.0), NumPy 2.5.4 e pytest 9.2.0. O wheel MediaPipe `py3-none-win_amd64` foi aceito pelas tags deste interpretador; a criação da tarefa CPU/VIDEO e a inferência real foram executadas. A evidência é o ambiente testado, não apenas o nome do wheel. [Distribuição oficial no PyPI](https://pypi.org/project/mediapipe/1.2.3/).

MediaPipe exige `opencv-contrib-python`. Foi removido `opencv-python==5.0.0.93` e instalada a variante contrib **na mesma versão**, para manter uma única distribuição que fornece `cv2`. Não instale ambas: essa recomendação consta nas [instruções oficiais do OpenCV no PyPI](https://pypi.org/project/opencv-contrib-python/). Os demais pacotes adicionados são dependências transitivas exigidas pelo SDK; não foram adicionadas bibliotecas de classificação/interface. Todas as versões instaladas estão no campo `environment.packages` do relatório de execução.

Usamos [MediaPipe Tasks Pose Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker?tab=Python), modelo **Full, float16**, CPU, `VIDEO`, `num_poses=1`, limiares de detecção/presença/rastreamento 0,5 e máscaras de segmentação desativadas. Um objeto novo é criado para cada trecho, sem rastrear através dos grandes intervalos não processados. O bundle `.task` fornece o detector de pessoa e o estimador de landmarks exigidos pela tarefa.

- URL publicada na tabela oficial: <https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task>.
- Arquivo: `models/pretrained/pose_landmarker_full_float16_official.task` (9.398.198 bytes; fora do versionamento).
- SHA-256 local: `4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad`.
- Identidade: alias `latest`, geração HTTP `1682642787774579`, modificação HTTP 28/04/2023. Não presumimos versão numérica `/1/`: seu ETag diferiu. O SHA local fixa o arquivo efetivamente usado; não é um checksum SHA publicado pelo autor.
- HTTP 200, tamanho conferido e CRC dos membros do bundle validado: `pose_detector.tflite` e `pose_landmarks_detector.tflite`.
- Licença do modelo: **Apache 2.0**, declarada na página 2 da [ficha oficial BlazePose GHUM 3D](https://storage.googleapis.com/mediapipe-assets/Model%20Card%20BlazePose%20GHUM%203D.pdf). Essa licença não substitui os termos dos vídeos/CSVs MM-Fit.
- Recibo completo: [models/pose_landmarker_full_official.json](models/pose_landmarker_full_official.json), incluindo URL, tamanho, SHA e cabeçalhos HTTP.

O arquivo vem pré-treinado pelo fornecedor. Não é um classificador de fitness treinado neste projeto. Para outra máquina, obtenha o bundle pelo link oficial e confira o SHA acima antes de usar este recibo. Se `latest` mudar, não substitua o arquivo silenciosamente: registre uma aquisição nova e revise a compatibilidade. O comando de extração não baixa nada automaticamente.

## Como executar

Na raiz, reutilizando o ambiente já preparado:

```powershell
.\.venv\Scripts\python.exe scripts/review_alignment.py validate --manifest docs/manifests/w16_selection_v2.json
.\.venv\Scripts\python.exe scripts/extract_poses.py --output data/processed/poses/w16/minha_nova_execucao
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --tb=short
.\.venv\Scripts\python.exe -m pip check
```

`--output` é obrigatório: deve ser uma pasta **nova** dentro de `data/processed`. A CLI recusa saídas existentes e destinos fora dessa área. Valida manifesto, aprovação humana, CSV original, hashes do vídeo e do modelo antes da inferência. Esta etapa exige exatamente os três IDs/limites aprovados em w16; usar v1 ou uma aprovação incompleta falha. Não existe opção para processar toda a sessão ou outras sessões.

Os limites são índices absolutos do vídeo, **baseados em zero e inclusivos**. O total é `end - start + 1`. Há um seek por trecho e leitura sequencial até o último frame; somente esses frames são enviados à tarefa. O decoder pode precisar de um keyframe anterior internamente para realizar o seek, mas isso não produz chamadas adicionais ao MediaPipe. Não há aquecimento em frames pendentes.

## Fluxo e significado dos dados

**Estimar pose** é estimar onde estão pontos como ombros, cotovelos, quadris, joelhos e tornozelos. Cada frame decodificado pelo OpenCV está em BGR. `to_rgb` troca os canais para RGB, cria uma imagem SRGB da API e envia-a a `detect_for_video`. A tarefa entrega até uma pose com 33 landmarks e seus scores. O modelo já tem seu processamento interno; nós não normalizamos ou alteramos seus resultados.

Nas coordenadas de imagem, **X** acompanha a largura e **Y** a altura (cresce para baixo); 0 e 1 referenciam as bordas. **Z** estima profundidade relativa ao centro dos quadris; valores menores indicam mais proximidade à câmera, em escala comparável a X, sem medir distância real. Valores X/Y podem sair de [0,1] na saída observada e são preservados. Coordenadas mundiais (`world_landmarks`) são outra representação: estimativas em metros com origem entre os quadris; não são medições calibradas de laboratório. Consulte a [descrição das saídas da tarefa](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker?tab=Python).

**Visibilidade** é um score do modelo sobre o ponto estar visível, considerando oclusões; **presença** indica sua presença estimada na cena. **Ausência de pose** significa que a API não retornou uma lista de pose naquele frame: não é o mesmo que um ponto com score baixo. Campos opcionais não fornecidos também são uma condição distinta. Scores altos não comprovam que a posição está correta; a geometria projetada pode estar fora da imagem apesar desses scores. A semântica dos campos opcionais está na [referência NormalizedLandmark](https://developers.google.com/edge/api/mediapipe/python/mp/tasks/components/containers/NormalizedLandmark).

Usamos **VIDEO** porque o rastreador aproveita a sequência temporal e exige timestamps crescentes. Não é o modo assíncrono de câmera ao vivo. Todos os 120 frames de cada trecho são enviados, sem descarte para manter tempo real.

### Tempo e rastreabilidade

O relógio é reiniciado por trecho, mas os valores enviados continuam relativos ao início do **vídeo original**, não ao recorte. Guardamos `CAP_PROP_POS_MSEC` após a leitura como `timestamp_msec_raw`, sem arredondar esse registro. Se finito, não negativo, crescente e compatível (tolerância de um período) com o vídeo CFR já auditado, arredondamos para milissegundos inteiros da API.

Fallback: se PTS é inválido, repetido, regressivo ou inconsistente com o CFR, passamos a usar `frame_index * 1000 / fps` pelo restante do trecho. Se o inteiro resultante não superar o anterior, usamos `anterior + 1` e registramos o ajuste. `timestamp_source` e `timestamp_fallback_reason` permitem distinguir PTS de estimativa/ajuste. Essa estratégia é específica deste vídeo de taxa constante: para vídeo VFR seria necessária outra política, não aplicar cegamente índice/FPS.

Na execução real, **360/360 timestamps vieram do backend**; não houve fallback nem ajuste monotônico. Preservar índice absoluto permite voltar à imagem original, revisar erros e cruzar as decisões do manifesto. Esses tempos não calibram a origem dos frames do CSV; o mapeamento global anterior continua não resolvido.

## Arquivos e esquema de saída

- `src/pose/extraction.py`: seleção restrita, relógio, leitura de frames, conversão RGB, integração com a tarefa, arrays, máscaras descritivas, qualidade, prévias e conferência dos hashes. Funções pequenas como `result_arrays` e `VideoClock` podem ser testadas sem modelo.
- `scripts/extract_poses.py`: argumentos da linha de comando e chamada do módulo; sem downloads ou aprovação automática.
- `tests/test_pose_extraction.py`: testes com resultados controlados e vídeo MJPG de 12 frames, sem substituir a amostra MM-Fit real.
- `requirements.txt`: dependências diretas atuais; versões testadas completas também constam do relatório.
- `docs/models/pose_landmarker_full_official.json`: recibo do modelo externo, separado dos manifestos de seleção preservados.

Dentro de cada pasta de execução há `run_started.json` (início e hashes), `run_metadata.json` (ambiente, fontes, parâmetros, resultados, tempos e hashes antes/depois) e uma pasta por segmento. Se a execução falhar, a pasta parcial permanece como evidência e não é reutilizada silenciosamente; sem relatório final não se declara sucesso.

Cada segmento contém:

| Arquivo | Conteúdo |
| --- | --- |
| `raw_results.jsonl` | Um objeto JSON por frame, incluindo identificação, tempo, flag de detecção e todos os campos retornados pela API via `dataclasses.asdict`. Listas vazias e `null` são preservados. Máscaras de segmentação estão desativadas. |
| `landmarks.npz` | Arrays NumPy compactados, sem objetos/pickle; esquema abaixo. |
| `metadata.json` | Limites, nomes dos pontos/campos, qualidade por articulação, tempos, timestamps e hashes das saídas. `selection_repetitions=null`, `selection_is_complete_series=false`. |
| `overlay.mp4` | 120 frames, 30 FPS, sem áudio; imagem 640×360 com cabeçalho adicional de 48 pixels, total 640×408. Legendas não encobrem a imagem do corpo. |
| `temporal_review.jpg` | 12 amostras distribuídas ao longo do trecho, para observar fases diferentes do movimento. |
| `review.jpg`, `frame_<índice>.jpg` | Início/meio/fim e até três exemplos com mais pontos sinalizados; critérios automáticos não são aprovação humana. |

Em cada NPZ, `N=120`:

| Chave | Forma / tipo | Significado |
| --- | --- | --- |
| `frame_index` | `(N,)`, inteiro | Índice absoluto original, zero-based. |
| `timestamp_msec_raw` | `(N,)`, float64 | Tempo reportado pelo OpenCV; NaN se indisponível. |
| `timestamp_ms` | `(N,)`, inteiro | Tempo em ms efetivamente enviado ao MediaPipe. |
| `timestamp_source`, `timestamp_fallback_reason` | `(N,)`, Unicode | Origem e motivo do fallback; motivo vazio quando não houve. |
| `session`, `segment_id`, `exercise` | `(N,)`, Unicode | Proveniência e classe humana. |
| `pose_detected` | `(N,)`, bool | Lista de pose retornada ou não. |
| `landmarks` | `(N,33,5)`, float64 | Coordenadas de imagem e scores, ordem `x,y,z,visibility,presence`. |
| `world_landmarks` | `(N,33,5)`, float64 | Coordenadas mundiais e scores fornecidos, mesma ordem. |
| `in_frame_xy` | `(N,33)`, bool | X/Y finitos e dentro de [0,1]; não certifica acerto. |
| `score_available` | `(N,33,2)`, bool | Scores visibility/presence fornecidos e finitos. |
| `low_visibility`, `low_presence` | `(N,33)`, bool | Score fornecido abaixo de 0,5. |
| `usable_for_overlay` | `(N,33)`, bool | Ponto dentro da imagem, dois scores presentes e ≥0,5; apenas política de desenho. |

NaN é um marcador de **ausência**, nunca uma coordenada imputada. Um frame sem pose contém `pose_detected=false` e coordenadas/scores NaN; seu JSON bruto mantém listas vazias. Pontos estimados com score baixo ou fora dos limites continuam intactos nos arrays. Não há preenchimento por zeros, interpolação, clamp, normalização adicional ou descarte de frames. Verde na prévia significa apenas que a regra de desenho foi atendida; laranja indica score baixo/ausente. Pontos fora da imagem não são desenhados nem conectados. Não confundir verde com posição validada.

Para aprender a carregar os dados:

```python
import numpy as np

path = "data/processed/poses/w16/mediapipe_full_run03/w16-row001/landmarks.npz"
with np.load(path, allow_pickle=False) as data:
    print(data["frame_index"][[0, -1]])  # [4045, 4164]
    print(data["landmarks"].shape)       # (120, 33, 5)
    left_knee = data["landmarks"][:, 25, :3]  # coordenadas, ainda sem features
```

## Relatório observado e revisão necessária

Resultados e limitações desta execução estão em [dataset.md, Etapa 3.1](dataset.md#etapa-31-extração-exploratória-de-poses). O relatório registra mínimos/média/mediana de visibilidade, mínimo de presença, contagens de scores baixos, campos não fornecidos e coordenadas fora da imagem por ponto. `visibility_not_provided_frames` inclui frames sem pose; deve ser lido junto a `frames_without_pose`, não como medida de oclusão.

O runtime emitiu avisos sobre tensores esparsos, realocação de memória por alinhamento e projeção `NORM_RECT`. Não houve exceção da tarefa na execução concluída. Os avisos não provam erro nem comprovam correção geométrica. A ficha do modelo também alerta para limitações quando a cabeça não está visível e para profundidade sem precisão métrica. As prévias precisam de revisão independente dos scores.

Abra os três `overlay.mp4` e observe: o esqueleto acompanha as articulações durante o movimento? Há saltos ou trocas aparentes? Algum ponto acompanha um objeto em vez do corpo? Ao levantar as mãos, o modelo está estimando algo fora da imagem? Compare as folhas temporais e os frames destacados. A classe do trecho já foi aprovada; agora a pergunta é sobre **qualidade dos pontos**. A aprovação humana anterior não aprova automaticamente a extração. O status das prévias continua `pending_human`; registre qualquer nova decisão em um relatório novo, sem editar v1/v2.

## Uso posterior no aprendizado de máquina

Depois da revisão, sequências de landmarks poderão gerar características de movimento e ângulos para uma entrada `X`; a atividade aprovada fornecerá `y`. Máscaras e ausência precisam de uma política explícita, ajustada sem contaminar a avaliação. Sessão/frame servem à auditoria e ao agrupamento, não devem ser atalhos de entrada para prever a classe. Janelas vizinhas da mesma pessoa/série não são exemplos independentes para repartir aleatoriamente entre treino e teste.

Três trechos de quatro segundos são um teste técnico, insuficiente para avaliar generalização. Ainda faltam mais pessoas/sessões revisadas, protocolo de divisão por participante, definição das features e tratamento de pontos problemáticos. Nada disso foi implementado nesta etapa. As contagens das séries originais não foram associadas aos recortes parciais.
