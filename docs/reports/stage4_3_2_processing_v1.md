# Etapa 4.3.2 — novos participantes e consolidação exploratória

Foram processados exclusivamente **13 trechos novos**, com **1.560 frames**, preservando e reutilizando os resultados dos **69 trechos anteriores**. A consolidação reúne **82 segmentos, dez participantes, 9.862 frames e 328 janelas**. Não houve download de dados, instalação de dependências, treinamento, imputação, contador ou alteração da interface.

Há uma correção factual no contexto da solicitação: os manifestos v2 e as decisões humanas contêm **quatro segmentos de w12/pessoa 3 e nove de w13/pessoa 4**, e não seis e sete. Os IDs, classes e intervalos aprovados foram mantidos exatamente. São seis agachamentos, quatro roscas e três polichinelos novos. Todos os recortes têm 120 frames e continuam parciais, sem herdar o número de repetições da série original.

## Resultados e comparação

| Medida | Antes, após revisão anterior | Depois |
| --- | ---: | ---: |
| Participantes com clipes aprovados | 8 | 10 |
| Segmentos | 69 | 82 |
| Frames | 8.302 | 9.862 |
| Janelas de 30 frames | 276 | 328 |
| Candidatas com 36 atributos válidos | 236 | 282 |
| Candidatas com algum atributo ausente | 10 | 12 |
| Janelas com rótulo a revisar | 30 | 34 |
| Janelas sem qualquer atributo elegível | 0 | 0 |

As três categorias centrais de elegibilidade são disjuntas: **282 completas + 12 incompletas + 34 incertas = 328**. “Completas” significa que os 36 agregados são finitos e elegíveis, com cobertura mínima de 80% por atributo. “Incompletas” significa que há pelo menos um agregado ausente, sem alerta de rótulo. “Incertas” têm um alerta de movimento/rotulagem e ficam fora dos subconjuntos candidatos, mesmo quando todos os atributos são calculáveis.

Considerando apenas a geometria, independentemente dos rótulos, há **302 janelas numericamente completas e 26 incompletas**. Dentre as 34 incertas, 20 são completas e 14 incompletas. Isso explica por que as duas formas de contar não devem ser somadas entre si.

Dos 52 exemplos novos, 46 são candidatas completas, dois são candidatas incompletas e quatro ficam para revisão. A aprovação dos vídeos originais **não aprova automaticamente os novos esqueletos**: todas as 52 janelas novas preservam `pose_visual_review_status=pending_human` e estão também no arquivo `new_overlay_pending.npz`. Os 282 exemplos são candidatos computacionais, não uma declaração de que o primeiro treinamento já está liberado.

## Poses, parâmetros e qualidade

Houve detecção de pose em **1.560/1.560 frames novos (100%)**. Isso informa a presença de uma estimativa corporal, sem medir a exatidão das articulações. Foram usados o mesmo bundle **Pose Landmarker Full float16**, SHA-256 `4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad`, modo `VIDEO`, CPU, uma pose, limiares de detecção/presença/tracking de 0,5, sem máscaras de segmentação e reinício do tracker por trecho.

O BGR do OpenCV foi convertido para RGB pela função original. Todos os 1.560 timestamps enviados ao modelo vieram de `opencv_pos_msec`, sem fallback nesta execução. Índices absolutos, PTS bruto e timestamp inteiro enviado ao modelo permanecem nas saídas. A estratégia herdada de fallback por índice/FPS e proteção monotônica continua implementada, sem ser acionada.

A política estática e temporal é exatamente a anterior: scores mínimos 0,5; exclusão de coordenadas não finitas ou fora da imagem; alertas por velocidade com mediana/MAD, multiplicador 6, piso XY de uma diagonal/s, piso Z de duas unidades normalizadas/s e mínimo de 20 amostras. Alertas são candidatos de revisão, não erros confirmados. Z continua fora dos nove atributos XY e não foi usado para relaxar ou alterar as máscaras.

A inferência dos trechos novos somou **30,01 segundos**; o processamento somado por segmento, incluindo leitura, previews e derivados, foi **98,21 segundos**. Esses tempos não incluem todas as conferências externas de hashes e não são um benchmark de tempo real.

Versões observadas: Python **3.14.7**, MediaPipe **1.2.3**, NumPy **2.5.4**, opencv-contrib-python **5.0.0.93** e Matplotlib **3.11.2**. Nenhuma dependência foi instalada ou alterada.

## Punhos nos polichinelos de w13

| Segmento | Punho esquerdo fora da imagem | Punho direito fora da imagem | Alertas XY dos punhos | Baixa visibilidade/presença dos punhos |
| --- | ---: | ---: | ---: | ---: |
| w13-row028 | 27/120 | 18/120 | 0 | 0 |
| w13-row029 | 18/120 | 15/120 | 0 | 0 |
| w13-row030 | 27/120 | 15/120 | 0 | 0 |

Os números contam **coordenadas estimadas fora dos limites XY**, não medições de erro contra uma posição verdadeira. Os scores dos punhos permanecem acima dos limiares mesmo nesses casos: um score alto pode coexistir com estimativa fora da imagem. A máscara espacial bloqueia os atributos dependentes desses pontos. Não limitamos as coordenadas à borda nem inventamos sua posição.

Há um alerta Z no punho esquerdo de row028, preservado como alerta, sem entrada de Z nas features. Existem alertas XY em outros pontos desses vídeos: três observações em row028 e duas em row029, nenhuma em row030. A ausência de alerta nos punhos não comprova rastreamento correto. Nenhum erro real de tracking foi confirmado automaticamente.

O assistente examinou somente as folhas temporais dos três polichinelos: elas mostram fases distintas de abertura/fechamento e cortes superiores em algumas amostras. Essa inspeção limitada é evidência auxiliar, não aprovação humana, e não certifica a continuidade de todos os frames.

As quatro janelas novas incertas foram sinalizadas por `insufficient_motion_observability`, pois a política de movimento exige seis pontos válidos e pelo menos um punho em quantidade suficiente de pares temporais. Não houve novo alerta de movimento baixo nem relato humano de pausa nesses recortes. Portanto, **não são quatro pausas confirmadas**:

- w13-row028: 69431–69460 e 69521–69550;
- w13-row029: 71375–71404;
- w13-row030: 72887–72916.

A janela 71375–71404 tem os 36 agregados válidos, mas falha na observabilidade temporal; isso demonstra que cobertura geométrica e confiança do rótulo são eixos diferentes. Não descartamos nenhum segmento inteiro por esses problemas.

## Cobertura dos nove atributos

| Atributo por frame | Frames novos válidos | Consolidado válido |
| --- | ---: | ---: |
| Ângulo do joelho esquerdo | 99,94% | 99,98% |
| Ângulo do joelho direito | 100,00% | 100,00% |
| Ângulo do cotovelo esquerdo | 95,32% | 97,55% |
| Ângulo do cotovelo direito | 96,60% | 96,25% |
| Ângulo do ombro esquerdo | 99,94% | 99,63% |
| Ângulo do ombro direito | 100,00% | 97,91% |
| Distância entre tornozelos / referência corporal | 100,00% | 99,99% |
| Deslocamento vertical do quadril / referência corporal | 99,17% | 99,17% |
| Velocidade vertical do quadril | 99,17% | 99,17% |

As fórmulas continuam as de [features.md](../features.md): XY corrigido por 1280×720 pixels, ângulos bilaterais, referência fixa de tronco no primeiro frame válido e derivadas somente entre frames consecutivos com timestamps e máscaras temporais válidos. O primeiro frame de cada trecho não tem deslocamento anterior e permanece NaN. Os valores antigos não foram recalculados.

Cada janela contém 30 frames, passo 30. Para cada atributo, calculamos média, desvio padrão populacional, mínimo e máximo entre valores válidos. São 36 colunas preditivas; cobertura menor que 24/30 deixa os quatro agregados daquele atributo como NaN. Os 22 frames finais já não agregados de w18-row028 continuam registrados, sem preenchimento artificial.

## Distribuição e proposta de grupos

A versão nova documenta a proposta **pessoa 3 na validação e pessoa 4 no teste**. As oito pessoas anteriores mantêm os mesmos grupos. Os arquivos antigos e a divisão histórica não foram modificados; a proposta está explícita nesta versão, sem ativação em um treinamento ou alteração global silenciosa.

Na tabela, cada célula usa **total de janelas / candidatas completas**. As classes e os IDs permanecem em metadados separados de X.

| Pessoa | Grupo proposto | Agachamento | Rosca | Polichinelo |
| --- | --- | ---: | ---: | ---: |
| 0 | treino | 12/12 | 12/11 | 12/12 |
| 1 | treino | 12/11 | 12/12 | 12/12 |
| 2 | treino | 12/12 | 12/12 | 10/10 |
| 3 | validação | 12/12 | 4/4 | 0/0 |
| 4 | teste | 12/12 | 12/12 | 12/6 |
| 5 | treino | 12/12 | 12/12 | 12/0 |
| 6 | validação | 16/16 | 12/5 | 12/8 |
| 7 | teste | 12/12 | 12/12 | 6/0 |
| 8 | treino | 12/12 | 16/15 | 0/0 |
| 9 | teste | 12/12 | 12/12 | 12/4 |

| Grupo | Pessoas | Candidatas completas: agachamento / rosca / polichinelo | Total completo | Candidatas incompletas | Incertas |
| --- | --- | --- | ---: | ---: | ---: |
| Treino | 0, 1, 2, 5, 8 | 59 / 62 / 34 | 155 | 3 | 12 |
| Validação proposta | 3, 6 | 28 / 9 / 8 | 45 | 7 | 4 |
| Teste proposto | 4, 7, 9 | 36 / 36 / 10 | 82 | 2 | 18 |

O teste passa de **quatro para dez candidatas completas de polichinelo**: seis novas de w13/pessoa 4 e quatro antigas de w20/pessoa 9. As seis novas aguardam revisão dos overlays; as quatro antigas mantêm a ressalva humana de possível instabilidade do esqueleto. Há outras duas janelas novas candidatas incompletas e quatro novas incertas de polichinelo, preservadas separadamente. Isso amplia a diversidade potencial, sem eliminar a necessidade da auditoria.

A proposta melhora a validação em duas classes e acrescenta uma pessoa com polichinelo no teste. A pessoa 3 não tem polichinelo e a validação continua dependendo da pessoa 6 nessa classe. Dez janelas tampouco significam dez observações independentes: pertencem a duas pessoas e poucos trechos. A divisão foi avaliada por cobertura/diversidade, sem métricas de classificador. Foi conferido que cada pessoa aparece em um único grupo.

## Arquivos e reprodução

Tudo novo fica em `data/processed/supervised_preparation/stage4_3_2/v1/`:

- `segments/<id>/pose/`: NPZ, JSONL bruto, metadados, overlay WebM e imagens; somente 13 segmentos novos.
- `segments/<id>/quality/`: máscaras, estatísticas e revisão temporal pelo algoritmo anterior.
- `segments/<id>/features/`: nove atributos por frame e 36 por janela, com NaN e máscaras.
- `dataset/`: tabelas consolidadas NPZ/CSV, inventários por pessoa/classe, subconjuntos candidatos completos/incompletos e janelas incertas. `X` tem apenas as 36 estatísticas; `y`, IDs, grupos e timestamps são arrays separados.
- `dataset/new_overlay_pending.npz`: as 52 janelas novas, explicitamente pendentes de revisão dos esqueletos.
- `started.json`, `processing_summary.json`: fontes, hashes, ambiente, políticas, tempos e preservação histórica.
- `dataset_report.json`: contagens, cobertura, distribuição e comparação antes/depois.
- `new_pose_audit.json`, `plots/`: indicadores dos punhos, gráficos temporais, cobertura e comparação dos grupos.
- `review.html`, `review_template.json`: auditoria humana dirigida e registro opcional, inicialmente pendente.
- `output_manifest.json`, `validation.json`: integridade dos derivados e resultados das verificações.

Os dados anteriores são referenciados pelo inventário de segmentos e por hashes; os arrays consolidados copiam os valores existentes, sem rodar MediaPipe, recalcular máscaras ou atributos para os 69 trechos. A revisão humana posterior da Etapa 4.3 é reaplicada como metadado: as 30 janelas antigas incertas não voltam a ser candidatas por engano. As aprovações e pendências anteriores dos overlays são preservadas.

Código novo: `src/data/incremental_processing.py` organiza a validação, o processamento e o reúso; `scripts/process_new_participants.py` fornece a CLI; `src/reporting/incremental_report.py` produz a auditoria e os gráficos; `tests/test_incremental_processing.py` verifica identidade/limites, preservação dos grupos, elegibilidade mais recente e distinção entre enquadramento, scores e candidatos de salto. Nenhuma função de treinamento foi adicionada.

```powershell
.\.venv\Scripts\python.exe scripts/process_new_participants.py --phase segments
.\.venv\Scripts\python.exe scripts/process_new_participants.py --phase consolidate
.\.venv\Scripts\python.exe scripts/process_new_participants.py --phase report
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --tb=short
.\.venv\Scripts\python.exe -m pip check
```

Para nova execução completa, use `--output` com uma pasta nova. `--resume --phase segments` permite retomar uma etapa de extração interrompida quando há recibos íntegros; pastas parciais sem recibo são preservadas e exigem investigação. A consolidação e o relatório recusam sobrescrita. Não execute novamente no mesmo destino já concluído.

## Verificações e pendências

A suíte completa passou: **299 testes em 7,27 segundos**, incluindo **11 testes novos**. `pip check`: `No broken requirements found.` As fontes novas tiveram MD5/SHA-256 e anotações conferidos, os resultados antigos foram comparados com seus recibos e 2.157 arquivos históricos foram protegidos por hash. O fechamento independente verifica novamente NPZ/JSONL, índices, timestamps, máscaras, reúso dos valores antigos, grupos e integridade dos derivados. Seu resultado efetivo fica em `validation.json`.

A [auditoria dirigida](../../data/processed/supervised_preparation/stage4_3_2/v1/review.html) destaca **w13-row028/029/030**, **w12-row022** e **w12-row001**. Os dois últimos foram escolhidos como amostras adicionais pelos indicadores automáticos entre os demais trechos, sem confirmação de erro. As outras oito prévias novas ficam em seções recolhidas. Não é solicitado rever os 82 segmentos e nenhum status é promovido automaticamente.

Antes do primeiro treinamento: registrar a revisão dirigida dos overlays novos; decidir o tratamento das janelas com observabilidade insuficiente e das pausas antigas sem inventar fronteiras; confirmar a proposta de grupos; escolher o subconjunto e a estratégia para ausências. Qualquer imputador ou normalização estatística futura deve ser ajustado apenas no treino. Não foi escolhido hiperparâmetro ou feature com base no teste.
