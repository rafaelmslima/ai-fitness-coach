# Etapa 1 · dados para RF v2 e CNN v2

## Por que ampliar os dados

O MM-Fit tem dez pessoas, das quais cinco entraram no treino. No teste histórico de 82 janelas,
os F1 macro ficaram próximos. O RF obteve 0,96, a CNN 0,95 e o RF com janelas sobrepostas 0,96.
A Etapa 1 prepara mais pessoas e um teste maior para a comparação posterior.

## MM-Fit reservado

| Treino | Participante | Quadros | Vídeo (min) | Extração (min) |
|---|---:|---:|---:|---:|
| w13 | 4 | 75.398 | 41,89 | 62,64 |
| w18 | 7 | 123.089 | 68,38 | 109,70 |
| w20 | 9 | 96.097 | 53,39 | 85,76 |
| **Total** | **3** | **294.584** | **163,66** | **258,11** |

Os três caches foram conferidos contra o total de quadros e a duração nominal dos vídeos.
A área `data/processed/test_reserved/mmfit_full/` é de uso exclusivo da fase test da Etapa 2.

## Mendeley V2

As gravações usam smartphones em academia, com vistas frontal, lateral e diagonal.
Cada vídeo é de um exercício e recebe rótulo de forma. A rosca é alternada com halteres
e o agachamento usa o peso corporal. Os sete exercícios do Mendeley abrangem
agachamento, rosca, flexão, remada, desenvolvimento, tríceps e flexão lateral.
Polichinelo e rótulos de repetições vêm do MM-Fit para a Etapa 2.

Duddela Sai Prashanth, Priya Kamath, Rakshith Bhandary, S Ashlesh Pai, Pratham PN, Advith P e Abhishek
Mashetty (2026). *A Multi-View Raw Video Dataset of Seven Fitness Exercises with Good/Bad Form Labels*.
Mendeley Data V2, DOI 10.17632/kgbb3yn47p.2, CC BY 4.0. [Registro oficial](https://data.mendeley.com/datasets/kgbb3yn47p/2)

O layout por pessoa contém **1.042 vídeos**, **26 pessoas** e **2,526 GB** de MP4.
Cada recibo foi conferido com o membro, tamanho e CRC do ZIP, além do SHA-256 local do arquivo.

| Exercício | Frente boa | Frente ruim | Lado boa | Lado ruim | Diagonal boa | Diagonal ruim | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| abs | 25 | 25 | 25 | 25 | 25 | 25 | 150 |
| back | 24 | 24 | 24 | 24 | 24 | 24 | 144 |
| bicep_curl | 25 | 25 | 25 | 25 | 25 | 25 | 150 |
| push_up | 24 | 24 | 24 | 24 | 24 | 24 | 144 |
| shoulder | 25 | 25 | 25 | 25 | 25 | 25 | 150 |
| squat | 25 | 25 | 25 | 25 | 25 | 25 | 150 |
| tricep | 26 | 26 | 25 | 25 | 26 | 26 | 154 |

O catálogo tem 174 combinações de pessoa e exercício. Faltam vídeos em 8 combinações.

A divisão foi congelada antes da pose com os IDs ordenados e `numpy.random.default_rng(42)`.

| Grupo | Pessoas | Vídeos |
|---|---:|---:|
| Treino | 16 | 660 |
| Validação | 4 | 130 |
| Teste | 6 | 252 |

<details><summary>Contagem por pessoa</summary>

| ID | Grupo | Vídeos |
|---|---|---:|
| subject_001 | train | 42 |
| subject_002 | test | 42 |
| subject_003 | test | 42 |
| subject_004 | train | 42 |
| subject_005 | test | 42 |
| subject_006 | train | 42 |
| subject_007 | train | 42 |
| subject_008 | train | 42 |
| subject_009 | test | 42 |
| subject_010 | train | 42 |
| subject_011 | train | 42 |
| subject_012 | validation | 42 |
| subject_013 | validation | 42 |
| subject_014 | test | 42 |
| subject_015 | validation | 42 |
| subject_016 | train | 42 |
| subject_017 | train | 42 |
| subject_018 | train | 42 |
| subject_019 | train | 42 |
| subject_020 | train | 42 |
| subject_021 | train | 42 |
| subject_022 | train | 42 |
| subject_023 | train | 42 |
| subject_024 | test | 42 |
| subject_025 | validation | 4 |
| subject_026 | train | 30 |

</details>

## Extração e qualidade

PoseLandmarker Full float16 oficial em CPU, modo VIDEO, uma pose, lado maior de 960 px.
O rastreador mantém o estado de um quadro ao seguinte dentro de cada vídeo. A execução
começou com três extratores MM-Fit e até três Mendeley em BELOW_NORMAL, sob limite de seis.
As vagas do MM-Fit passam ao Mendeley conforme os caches fecham. Abaixo de 1 GiB de RAM
livre, as novas tarefas Mendeley aguardam conforme o limite reduzido.

A rotação de exibição consta em 0 MP4. O FPS médio por arquivo foi 15 FPS (1042).
O OpenCV aplica a rotação de exibição. Cada pose guarda o PTS original em milissegundos.
O relógio do detector começa no primeiro PTS e corrige colisões de arredondamento.
A Etapa 2 aplica a grade de 30 Hz do produto com quadros próximos, interpolação e lacunas.
O produto calcula o FPS efetivo pela mediana dos intervalos entre PTS, com mínimo de 15 FPS.

Foram extraídos **1.042 vídeos Mendeley** e **445.673 quadros**.
Os vídeos somam **495,2 min** e a extração somou **6,82 h** entre os processos.

| Indicador em treino e validação | Mediana por vídeo |
|---|---:|
| Quadros com pose | 100,0% |
| Visibilidade das 12 articulações | 98,2% |
| Corpo inteiro com tornozelos visíveis | 98,2% |

`quality.csv` sinaliza 309 de 790 vídeos com algum indicador abaixo de 80%.
A fração de corpo inteiro exige cabeça, braços, quadris, pernas e pés dentro do quadro,
com visibilidade de pelo menos 0,5 nos dois tornozelos. As linhas de teste ficam com status
reservado e campos de qualidade em branco.

## Conferência humana em cerca de dez minutos

Abra `data/processed/mendeley_v2/review/index.html`. A página reúne 132 cartões de
treino e validação, um por combinação disponível de pessoa e exercício, na vista frontal quando disponível.
Comece pelos cartões Atenção. Compare as três miniaturas e confira se o esqueleto acompanha
a pessoa e se pés e tornozelos aparecem. Anote ID, exercício, vista e instante para revisar
antes da Etapa 2. As pessoas de teste ficam na área reservada.
