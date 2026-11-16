# MM-Fit w16 — atributos exploratórios, Etapa 3.3

Foram gerados **360×9 atributos por frame** e **12×36 agregados por janela**, com máscaras de validade e cobertura. Cada classe usa o mesmo esquema; nenhum classificador foi treinado. O [relatório HTML](../../data/processed/features/w16/v2/report.html) reúne tabelas e cinco figuras; o [guia](../features.md) documenta fórmulas, pontos, unidades e reprodução.

## Revisão e autorização

O [registro parcial](w16_quality_partial_review_v1.json) preserva o template original e passou no `validate-review` existente. Somente `row001/hip.png`, `row024/elbow.png` e `row031/wrist.png` foram examinados pelo usuário. A autorização para engenharia exploratória está explícita, com ressalvas em agachamento/polichinelo. Avaliação integral da política e dos sete outros gráficos continua pendente. Não foi declarada precisão numérica.

## Fontes, escala e normalização

As entradas são os NPZ/JSONL da `mediapipe_full_run03` e máscaras da qualidade `w16/v2`, vinculados por hashes e índices ao manifesto v2. Somente XY corrigido para pixels de **1280×720** entra nos atributos. Não usamos Z ou coordenadas mundiais nas fórmulas, nem alteramos máscaras existentes.

O participante **5**, sessão w16, foi confirmado no notebook oficial e registrado em [proveniência](../manifests/w16_participant_provenance.json). IDs e classe foram preservados somente como metadados/alvo, fora do vetor numérico de preditores.

Referência corporal fixa do primeiro tronco válido, sem médias/normalizações estatísticas globais:

| Segmento | Frame de referência | Comprimento médio de tronco projetado |
| --- | ---: | ---: |
| w16-row001 | 4045 | 227,124 pixels |
| w16-row024 | 61052 | 211,153 pixels |
| w16-row031 | 76604 | 244,220 pixels |

São referências geométricas locais, não comprimentos físicos nem calibração de câmera. A política de reinício da referência em uma futura inferência contínua precisará ser definida sem conhecer as classes.

## Comparação observada

Faixas de valores válidos desta pequena amostra; esquerda/direita seguem o MediaPipe. São ângulos projetados em imagem, sem validação biomecânica.

| Atributo | Agachamento | Rosca bíceps | Polichinelo |
| --- | --- | --- | --- |
| Joelho esquerdo, graus | 78,43–179,94 | 174,62–177,67 | 158,35–179,98 |
| Joelho direito, graus | 74,51–179,63 | 178,15–179,99 | 142,54–179,87 |
| Cotovelo esquerdo, graus | 59,51–166,71 | 2,94–179,71 | 135,48–179,82 |
| Cotovelo direito, graus | 65,47–176,57 | 11,84–173,01 | 143,12–179,76 |
| Ombro esquerdo, graus | 1,04–41,40 | 11,24–15,42 | 13,88–136,98 |
| Ombro direito, graus | 19,05–103,66 | 11,32–20,96 | 11,26–142,67 |
| Distância entre tornozelos / tronco | 0,501–0,539 | 0,463–0,479 | 0,160–1,237 |
| Deslocamento vertical do quadril / passo de frame / tronco | −0,069–0,069 | −0,012–0,015 | −0,122–0,140 |
| Velocidade vertical do quadril, troncos/s | −2,084–2,075 | −0,365–0,444 | −3,673–4,189 |

Nos gráficos, o agachamento mostra reduções e recuperações dos ângulos de joelho; a rosca mostra flexão/extensão alternada dos cotovelos, enquanto joelhos e ombros variam menos; o polichinelo mostra oscilação mais ampla da abertura das pernas e dos ombros. São descrições destes trechos, não prova de separabilidade geral das classes nem métricas de classificação.

Os braços também mudam durante o agachamento: não devemos supor que um atributo pertença exclusivamente a um exercício. Os lados podem diferir por projeção, postura e estimação. Valores de cotovelo próximos de zero na rosca merecem ser interpretados como geometria 2D, não como amplitude real confirmada. Não removemos esses valores automaticamente.

Figuras:

- [Ângulos dos joelhos](../../data/processed/features/w16/v2/knee_angles.png).
- [Ângulos dos cotovelos](../../data/processed/features/w16/v2/elbow_angles.png).
- [Ângulos dos ombros](../../data/processed/features/w16/v2/shoulder_angles.png).
- [Distância entre tornozelos](../../data/processed/features/w16/v2/ankle_distance.png).
- [Deslocamento e velocidade do quadril](../../data/processed/features/w16/v2/hip_motion.png), com a mesma escala vertical entre classes por coluna.

## Máscaras e janelas

Todos os ângulos de joelho/ombro e as distâncias entre tornozelos têm cobertura de 120/120 frames nos três trechos. Os ângulos de cotovelo têm 120/120 no agachamento e na rosca. No polichinelo são **83/120 (69,17%) à esquerda** e **92/120 (76,67%) à direita**, por dependerem dos punhos. Ângulo de ombro não depende do punho e permanece disponível.

Os atributos de movimento do quadril têm **119/120 (99,17%)** em cada trecho: o primeiro frame não tem antecessor. Deslocamento é a diferença entre frames consecutivos; não há soma acumulada através de lacunas. Positivo indica movimento para baixo na imagem.

Usamos janelas completas de **30 frames**, passo 30, cobertura mínima 80% por atributo e quatro agregados (mean/std/min/max). Foram quatro janelas por segmento, doze no total, sem sobra de frames. **Nove janelas têm todos os 36 agregados disponíveis; três janelas do polichinelo têm ausências**:

| Janela de polichinelo | Cobertura cotovelo esq./dir. | Agregados disponíveis |
| --- | --- | ---: |
| 76604–76633 | 66,67% / 76,67% | 28/36 |
| 76634–76663 | 70,00% / 83,33% | 32/36 |
| 76664–76693 | 60,00% / 66,67% | 28/36 |
| 76694–76723 | 80,00% / 80,00% | 36/36 |

Isso deixa **20 entradas NaN** na matriz de agregados, com máscara falsa, sem imputação. As quatro estatísticas de um atributo ficam ausentes quando ele não atinge a cobertura. A janela não é removida por inteiro. Na primeira janela de cada trecho, deslocamento/velocidade têm 29/30 observações e ainda atingem o critério.

## Saídas, preservação e próximos passos

Arquivos finais: [NPZ por frame](../../data/processed/features/w16/v2/frame_features.npz), [CSV por frame](../../data/processed/features/w16/v2/frame_features.csv), [NPZ por janela](../../data/processed/features/w16/v2/window_features.npz), [CSV por janela](../../data/processed/features/w16/v2/window_features.csv) e [metadados](../../data/processed/features/w16/v2/features_metadata.json). A execução preliminar v1 foi preservada; a final v2 mantém as mesmas fórmulas e melhora a comparação visual do quadril com escalas iguais.

Os hashes antes/depois dos **263 arquivos protegidos** coincidiram, incluindo vídeo/CSVs, poses, máscaras, template, manifestos, relatórios anteriores e saídas preliminares. Nenhum vídeo novo foi processado e nenhuma dependência nova foi instalada. A execução final mediu **6,64 s**, após validações iniciais das fontes; não é um benchmark de classificação.

Para a etapa futura, `X` poderá conter os 36 agregados, `y` a classe separada e os IDs poderão orientar agrupamento. Ainda falta decidir tratamento das ausências/atributos redundantes e coletar exemplos revisados de mais pessoas. São doze janelas correlacionadas de **um participante**, não doze exemplos independentes para avaliar generalização. Não houve divisão aleatória de janelas, scaler ajustado, imputação, treino ou métricas de classificação. Novas figuras de atributos continuam sem aprovação humana automática.

## Testes e verificação

**179 testes passaram em 7,54 s**, preservando os 138 anteriores e acrescentando 41 casos. Cobrem ângulos conhecidos de 0/90/180 graus, correção de proporção da imagem, vetores curtos, pontos ausentes, independência de atributos, normalização causal, deslocamento/velocidade com dt real, lacunas, janelas completas/sobrepostas, cobertura e NaN, vínculos de revisão, consistência de máscaras, tabelas e proteção contra sobrescrita. `pip check`: **No broken requirements found**.

A conferência separada dos resultados reais usa uma formulação de ângulo por `atan2` para comparar com `arccos`, verifica unidades/deslocamento/velocidade, agregados e cobertura das doze janelas, metadados, hashes e arquivos. Veja [validation_report.json](../../data/processed/features/w16/v2/validation_report.json). Não é validação numérica da precisão dos landmarks, mas da transformação dos dados recebidos segundo as fórmulas documentadas.
