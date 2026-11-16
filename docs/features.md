# Engenharia exploratória de atributos XY — Etapa 3.3

O objetivo desta etapa é transformar as poses já extraídas em descrições numéricas de movimento. Não há classificador, contagem de repetições ou inferência em vídeo novo. Usamos somente os três interiores aprovados de w16, totalizando 360 frames. [Resultados observados](reports/w16_features_analysis_v1.md) e [relatório com gráficos](../data/processed/features/w16/v2/report.html).

## Revisão humana registrada sem ampliar o escopo

O [novo registro parcial](reports/w16_quality_partial_review_v1.json) foi criado a partir do template de qualidade preservado. Ele mantém `status=pendente` nos três segmentos para a avaliação integral dos gráficos/política, e registra separadamente:

- `w16-row001/hip.png`: avaliação favorável com ressalvas; ciclos de descida/subida e consistência bilateral relatados pelo usuário; ressalva anterior da ponta do pé.
- `w16-row024/elbow.png`: favorável; posições relativamente estáveis e scores altos, sem alertas XY relevantes nos cotovelos; ângulos ainda precisavam ser calculados.
- `w16-row031/wrist.png`: favorável com ressalvas; oscilações e períodos mascarados coerentes segundo o usuário; alertas Z preservados como ressalva.

Os **sete outros gráficos continuam não revisados individualmente**, listados no JSON. `exploratory_authorization.authorized=true` registra a autorização humana explícita para esta exploração, sem aprovar integralmente a política nem certificar precisão numérica. O horário registrado foi consultado durante o atendimento; o horário de visualização não foi informado e permanece `null`. A descrição de ciclos não vira anotação de número de repetições.

O arquivo passou no comando existente:

```powershell
.\.venv\Scripts\python.exe scripts/analyze_pose_quality.py validate-review --review docs/reports/w16_quality_partial_review_v1.json --report data/processed/pose_quality/w16/v2/quality_report.json
```

## O que é uma feature

Um **landmark** descreve a posição estimada de um ponto corporal, como o joelho esquerdo. Uma **feature** é uma informação derivada desses pontos: por exemplo, o ângulo entre quadril, joelho e tornozelo. Em vez de fornecer somente posições dependentes da câmera, começamos a descrever relações geométricas e suas mudanças no tempo.

Um frame isolado não revela a direção nem a velocidade de um movimento. A sequência e sua agregação temporal ajudam a representar flexão/extensão, variação de abertura das pernas e movimento vertical. Isso ainda é exploração descritiva: não demonstra que um classificador reconhecerá os exercícios.

## Geometria e resolução

Nos landmarks normalizados, uma unidade X corresponde a 1280 pixels e uma unidade Y a 720 pixels. Antes dos cálculos, usamos:

```text
px = x * largura
py = y * altura
```

Assim, diferenças horizontais e verticais passam a ter a mesma unidade de imagem. Calcular diretamente no quadrado normalizado distorceria os ângulos de um vídeo retangular. Pixels tampouco são centímetros: não há calibração física da câmera.

Para um ângulo A–B–C, com vértice B:

```text
u = A - B
v = C - B
ângulo = arccos((u · v) / (||u|| * ||v||)) * 180 / pi
```

O resultado vai de 0 a 180 graus. Exigimos vetores de pelo menos **1 pixel** e coordenadas finitas; caso contrário, o resultado fica ausente. O cosseno é limitado numericamente a [-1,1] somente para impedir erros de arredondamento em `arccos`; nenhum landmark é limitado ou corrigido.

São **ângulos projetados em XY**, não medidas clínicas da articulação real. Perspectiva, oclusão, sobreposição e imprecisão dos pontos continuam presentes. Valores muito pequenos no cotovelo podem resultar de sobreposição dos vetores na imagem; não são prova de amplitude anatômica equivalente. Não suavizamos curvas ou removemos extremos automaticamente.

## Esquema comum: nove atributos

Os mesmos nomes, ordem e fórmulas são usados nas três classes. Esquerda/direita seguem os nomes do MediaPipe, não o lado da tela.

| Ordem / nome | Pontos necessários (IDs MediaPipe) | Unidade / interpretação |
| --- | --- | --- |
| 0 `left_knee_angle_deg` | Quadril 23, **joelho 25**, tornozelo 27 | Graus, vértice no joelho. |
| 1 `right_knee_angle_deg` | Quadril 24, **joelho 26**, tornozelo 28 | Graus. |
| 2 `left_elbow_angle_deg` | Ombro 11, **cotovelo 13**, punho 15 | Graus, vértice no cotovelo. |
| 3 `right_elbow_angle_deg` | Ombro 12, **cotovelo 14**, punho 16 | Graus. |
| 4 `left_shoulder_angle_deg` | Quadril 23, **ombro 11**, cotovelo 13 | Graus entre tronco e braço. |
| 5 `right_shoulder_angle_deg` | Quadril 24, **ombro 12**, cotovelo 14 | Graus. |
| 6 `ankle_distance_body` | Tornozelos 27 e 28, mais referência corporal descrita abaixo | Distância euclidiana XY / comprimento de tronco de referência. |
| 7 `hip_vertical_displacement_body` | Quadris 23 e 24, no frame anterior e atual, mais referência corporal | Deslocamento vertical **entre frames consecutivos**, não acumulado desde o início. Positivo para baixo. |
| 8 `hip_vertical_velocity_body_per_s` | Mesmos pontos do deslocamento e timestamps | Deslocamento / `dt` em segundos. |

Não usamos ponta do pé, face ou dedos. O punho é necessário somente para o ângulo de cotovelo; seu desaparecimento não invalida o ângulo do ombro, que usa quadril/ombro/cotovelo. **Nenhum Z ou `world_landmarks` entra nas fórmulas.** A leitura desses campos pelo inspetor anterior serve apenas para conferir a integridade NPZ/JSONL. As máscaras estáticas herdadas mantêm os critérios conservadores da Etapa 3.2; não as relaxamos silenciosamente.

## Referência corporal causal, sem ajuste estatístico

Distâncias e movimentos são divididos por uma referência fixa de tronco do próprio segmento:

```text
escala = (distância(ombro_esq, quadril_esq) + distância(ombro_dir, quadril_dir)) / 2
```

A referência usa os pontos **11,12,23,24 no primeiro frame em que todos são válidos**, com vetores de pelo menos 1 pixel e média de pelo menos **20 pixels**. Fica constante pelo resto do segmento, evitando que o divisor oscile junto com o exercício. Frames anteriores à referência não são preenchidos retroativamente. Sem referência válida, os três atributos normalizados ficam ausentes; ângulos independentes ainda podem ser calculados.

Isso não é um scaler estatístico ajustado entre classes, participantes ou dados de avaliação. Não há média/desvio global, padronização ou escolha da referência pelo nome do exercício. A referência é causal: só usa uma observação disponível naquele momento. ID/frame, timestamp, valor em pixels e método ficam registrados nos metadados.

Limites: o tronco projetado depende de postura, câmera e perspectiva; um primeiro frame geometricamente válido não garante uma referência corporal ideal. A câmera/pessoa não deveria mudar muito de escala durante o trecho. Na futura inferência, será necessário definir como iniciar/reiniciar a referência **sem conhecer a classe nem suas fronteiras anotadas**. Não confundir normalização geométrica exploratória com calibração em metros ou solução definitiva de invariância.

## Máscaras por atributo e derivadas

Cada atributo recebe um valor float e um booleano de validade. Todos os pontos necessários precisam passar na máscara estática herdada, além dos critérios geométricos. Se não passam, o valor é **NaN**, nunca um zero inventado. Um zero pode ser uma medida legítima, como distância nula entre projeções ou nenhum deslocamento, quando a máscara é verdadeira.

O quadril é o ponto médio XY de 23/24. Para deslocamento, usamos `Y_atual - Y_anterior`, dividido pela referência. Para velocidade, dividimos pelo `dt` real. Os dois quadris precisam ser válidos nos dois frames e passar em `valid_temporal_pair_xy` no frame atual; índices precisam ser consecutivos e timestamps crescentes. A referência deve estar disponível nos dois frames. O primeiro frame não tem deslocamento/velocidade anterior: fica NaN. Após lacuna, não conectamos os pontos através do intervalo ausente.

Nesta amostra os tempos usados são os PTS preservados do OpenCV. Guardamos também os timestamps inteiros enviados ao MediaPipe. Um alerta somente Z não exclui uma derivada XY. Não recalculamos/alteramos as máscaras da qualidade.

Em vídeo de 30 FPS constante, deslocamento por frame e velocidade são quase proporcionais e redundantes. Mantivemos ambos para tornar unidade/tempo explícitos nesta exploração; seleção de atributos poderá eliminar redundância posteriormente. Derivadas também amplificam ruído dos landmarks, por isso não interpretamos todo pico como movimento real ou erro confirmado.

## Janelas e agregação

Uma janela é um bloco ordenado de frames de **um mesmo segmento**. Padrões: tamanho **30 frames**, passo **30**, cobertura mínima **80% por atributo**. Em 30 FPS isso corresponde a um segundo nominal; o intervalo entre o primeiro e o último timestamp tem 29 períodos. São quatro janelas por segmento, doze no total. Não atravessamos lacunas de índice, segmentos ou classes.

Para cada um dos nove atributos calculamos **média, desvio padrão populacional (`ddof=0`), mínimo e máximo** somente entre valores válidos da janela. `coverage = valid_count / window_frames`. Se a cobertura for menor que 80%, os quatro agregados daquele atributo ficam NaN e sua máscara falsa; outros atributos da janela continuam disponíveis. Há 36 colunas numéricas, em ordem atributo → média/std/mínimo/máximo.

Usamos apenas janelas completas. Frames finais insuficientes para uma nova janela são listados em `uncovered_frames`, sem desaparecer das saídas por frame. O passo pode ser configurado para sobreposição, registrada em `overlapping`; **janelas sobrepostas não são exemplos independentes**. Mesmo as janelas sem sobreposição desta amostra pertencem à mesma pessoa e a apenas três séries de origem.

A cobertura de punhos ausentes depende da fase do polichinelo: médias dos ângulos de cotovelo podem ficar enviesadas por faltar justamente a fase de braços levantados. 80% é uma escolha experimental documentada, não um limiar de precisão validado. Não interpolamos, imputamos ou descartamos silenciosamente a janela inteira.

## Saídas e futuro X/y

Pasta final: `data/processed/features/w16/v2/`. A primeira execução `v1` foi preservada; `v2` usa escalas verticais iguais entre classes no gráfico de movimento do quadril, facilitando a comparação de amplitudes.

| Arquivo | Conteúdo |
| --- | --- |
| `frame_features.npz` / `.csv` | `values` (360,9), `valid` (360,9), ordem dos atributos e identificação/tempos por frame. |
| `window_features.npz` / `.csv` | `values` (12,36), `valid` (12,36), `coverage`/`valid_count` (12,9), frames/tempos inicial-final e identificação por janela. |
| `features_metadata.json` | Esquema completo, dependências, unidade, parâmetros, referências corporais, cobertura/faixas, revisão parcial e hashes antes/depois. |
| `report.html` e cinco PNG | Comparação dos nove atributos nas três classes. |
| `started.json`, `output_manifest.json` | Registro de início e hashes/tamanhos das saídas principais. |
| `validation_report.json` | Conferência independente de fórmulas, arquivos, preservação e resultado dos testes. |

NPZ: carregar com `allow_pickle=False`. Todos os arrays numéricos de atributos são float64; ausências são NaN. Máscaras são booleanas. No CSV, o texto `NaN` e as colunas `__valid` 0/1 representam a mesma distinção; cobertura e contagem vêm em colunas separadas nas janelas.

Metadados preservados: `participant_id=5`, `session=w16`, `segment_id`, `exercise`, `source_csv_record`, índices e timestamps. O participante foi confirmado no mapeamento do [notebook oficial no commit documentado](https://github.com/KDMStromback/mm-fit/blob/e4b6b7e1fff68e3d93130ed087d23593c9016c94/EDA.ipynb); o [recibo local](manifests/w16_participant_provenance.json) registra URL, commit e SHA-256 do notebook consultado. Nenhuma célula foi executada.

Exemplo de leitura **para uma etapa futura**, sem treino nesta entrega:

```python
import numpy as np

with np.load("data/processed/features/w16/v2/window_features.npz", allow_pickle=False) as data:
    X = data["values"]                 # somente 36 agregados numéricos
    valid = data["valid"]              # quais entradas estão disponíveis
    y = data["exercise"]               # alvo separado, não concatenar a X
    groups = data["participant_id"]    # agrupamento, não concatenar a X
```

`X` ainda contém ausências: precisamos decidir futuramente quais atributos/janelas usar ou uma estratégia de imputação ajustada **somente no treino**. Não troque NaN por zero automaticamente. `exercise`, IDs, timestamps, cobertura e contagens não foram concatenados ao vetor de 36 preditores. Não foi criado splitter nem imputador; um único participante não permite avaliar generalização entre pessoas. As janelas continuam parciais e não herdam contagens de repetições do CSV.

## Código e reprodução

| Arquivo novo | Função |
| --- | --- |
| `src/features/geometry.py` | Conversão XY→pixels e ângulo com proteção para vetores curtos. |
| `src/features/extraction.py` | Nove atributos, normalização causal, máscaras e janelas completas. |
| `src/features/pipeline.py` | Valida fontes/mascaras/revisão, salva tabelas/NPZ, gráficos e hashes. |
| `scripts/build_features.py` | Interface de linha de comando, sem baixar dados ou treinar. |
| `tests/test_features.py` | Geometrias conhecidas, aspecto da imagem, máscaras, causalidade, ausência, janelas e preservação. |

Reutilizamos NumPy e Matplotlib já instalados, sem novas dependências. Saídas precisam ficar em pasta **nova** dentro de `data/processed/features`. Antes dos cálculos, validamos manifesto, anotações/hash do vídeo original, NPZ/JSONL, hash/índices/tipos/consistência das máscaras e a autorização parcial vinculada ao relatório exato. A conferência de metadados do vídeo não extrai novos frames.

```powershell
.\.venv\Scripts\python.exe scripts/build_features.py --output data/processed/features/w16/nova_execucao
# Outro tamanho de janela, com sobreposição explícita:
.\.venv\Scripts\python.exe scripts/build_features.py --window-frames 60 --stride-frames 30 --min-coverage 0.8 --output data/processed/features/w16/outra_execucao
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --tb=short
.\.venv\Scripts\python.exe -m pip check
```

Não foram alterados valores brutos, máscaras, manifestos v1/v2, template ou relatórios anteriores. A revisão integral dos gráficos/política anteriores permanece pendente, e os novos gráficos de atributos também não receberam aprovação humana automática.
