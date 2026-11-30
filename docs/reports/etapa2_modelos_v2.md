# Etapa 2 · reconhecimento com mais pessoas

O teste histórico tinha 82 janelas. RF v1, CNN e RF com janelas sobrepostas tiveram F1 de
0,96, 0,95 e 0,96. Este ensaio compara o efeito de usar treinos inteiros e adicionar pessoas de outro dataset.

Manifesto congelado em `651781fbbac4e3ccf4866a07fe1a41da6795af63`. Os três testes foram abertos na mesma fase, uma vez.

## Dados e checagem

| Parte | Fonte | Agachamento | Rosca | Polichinelo | Total |
|---|---|---:|---:|---:|---:|
| Treino | mendeley | 2639 | 2388 | 0 | 5027 |
| Treino | mmfit | 480 | 550 | 136 | 1166 |
| Validação | mendeley | 585 | 401 | 0 | 986 |
| Validação | mmfit | 228 | 58 | 49 | 335 |
| T3 | mendeley | 513 | 356 | 0 | 869 |
| T2 | mmfit | 185 | 151 | 70 | 406 |
| T1 | mmfit_reviewed | 36 | 36 | 10 | 82 |

Em T1, o maior desvio na recomposição dos 36 atributos das 82 janelas foi **0** contra o cache da CNN v1.
A grade é a mesma do produto, com descarte de janelas inválidas. O MM-Fit já estava a 30 FPS.
Os vídeos do Mendeley a 15 FPS foram interpolados na grade de 30 Hz somente entre poses válidas.

| Parte | Fonte | Snap | Nearest | Interp | Empty |
|---|---|---:|---:|---:|---:|
| Treino | mmfit | 100,00% | 0,00% | 0,00% | 0,00% |
| Treino | mendeley | 49,94% | 0,00% | 50,03% | 0,03% |
| Validação | mmfit | 100,00% | 0,00% | 0,00% | 0,00% |
| Validação | mendeley | 49,94% | 0,00% | 50,03% | 0,03% |
| T2 e T3 | mmfit | 100,00% | 0,00% | 0,00% | 0,00% |
| T2 e T3 | mendeley | 49,95% | 0,00% | 50,05% | 0,00% |

T2 teve 0 séries sem janela válida. T3 teve 34 vídeos nessa condição.
As métricas por série/vídeo usam as unidades com pelo menos uma janela válida.
Cada unidade recebe a classe com mais votos. Empates usam a maior probabilidade média entre as empatadas.

**Cobertura em T3.** O motor emitiu decisão para 38 de 72 vídeos, ou 52,8%.
As seis pessoas contribuíram com pelo menos um vídeo. Os 34 vídeos sem decisão registraram
atributos incompletos. O desempenho lateral ficou sem estimativa.

| Recorte | Vídeos com decisão / total |
|---|---:|
| Frente | 22 / 24 |
| Diagonal | 16 / 24 |
| Lado | 0 / 24 |
| Forma boa | 19 / 36 |
| Forma ruim | 19 / 36 |

## Modelos

RF v1 é o artefato congelado do produto. Os dois RF v2 usam 200 árvores, profundidade máxima 5 e pesos balanceados.
As duas CNNs usam a receita CNN-A, 150 épocas e cinco sementes. Os modelos com sufixo MMFit usaram
só o MM-Fit. Cada variante da CNN calculou sua própria normalização a partir do treino.

## Resultado principal

Cada célula mostra F1 macro / acerto. Para CNN, a tabela usa a média das probabilidades das cinco sementes.
Em T3, F1 macro usa agachamento e rosca. Polichinelo previsto continua sendo erro.

| Modelo | Validação | T1 janela | T2 janela | T2 série | T3 janela | T3 vídeo |
|---|---:|---:|---:|---:|---:|---:|
| RF v1 | 0,902 / 0,936 | 0,960 / 0,963 | 0,880 / 0,914 | 0,925 / 0,926 | 0,962 / 0,957 | 1,000 / 1,000 |
| RF v2-MMFit | 0,909 / 0,963 | 0,978 / 0,988 | 0,920 / 0,936 | 1,000 / 1,000 | 0,970 / 0,959 | 1,000 / 1,000 |
| RF v2 | 0,938 / 0,968 | 0,978 / 0,988 | 0,886 / 0,921 | 0,963 / 0,963 | 0,981 / 0,979 | 1,000 / 1,000 |
| CNN v2-MMFit | 0,663 / 0,799 | 0,942 / 0,963 | 0,863 / 0,894 | 0,963 / 0,963 | 0,942 / 0,929 | 0,967 / 0,947 |
| CNN v2 | 0,925 / 0,977 | 0,978 / 0,988 | 0,909 / 0,931 | 1,000 / 1,000 | 0,976 / 0,976 | 1,000 / 1,000 |

### CNN — média ± desvio padrão das sementes

| Modelo | Parte | F1 macro | Acerto |
|---|---|---:|---:|
| CNN v2-MMFit | Validação | 0,655 ± 0,070 | 0,778 ± 0,075 |
| CNN v2-MMFit | T1 janela | 0,932 ± 0,013 | 0,956 ± 0,010 |
| CNN v2-MMFit | T2 janela | 0,862 ± 0,020 | 0,892 ± 0,017 |
| CNN v2-MMFit | T2 série | 0,970 ± 0,015 | 0,970 ± 0,015 |
| CNN v2-MMFit | T3 janela | 0,921 ± 0,032 | 0,903 ± 0,041 |
| CNN v2-MMFit | T3 vídeo | 0,967 ± 0,036 | 0,953 ± 0,048 |
| CNN v2 | Validação | 0,910 ± 0,020 | 0,971 ± 0,006 |
| CNN v2 | T1 janela | 0,978 ± 0,000 | 0,988 ± 0,000 |
| CNN v2 | T2 janela | 0,904 ± 0,004 | 0,929 ± 0,003 |
| CNN v2 | T2 série | 1,000 ± 0,000 | 1,000 ± 0,000 |
| CNN v2 | T3 janela | 0,967 ± 0,016 | 0,967 ± 0,015 |
| CNN v2 | T3 vídeo | 0,995 ± 0,011 | 0,995 ± 0,011 |

## T3 por vista, forma e falsos polichinelos

| Modelo | Recorte | Janelas F1 / acerto | Vídeos F1 / acerto | Falsos JJ janela / vídeo |
|---|---|---:|---:|---:|
| RF v1 | Total | 0,962 / 0,957 | 1,000 / 1,000 | 8 / 0 |
| RF v1 | front | 0,958 / 0,952 | 1,000 / 1,000 | 8 / 0 |
| RF v1 | side | n/d / n/d | n/d / n/d | 0 / 0 |
| RF v1 | diagonal | 0,968 / 0,974 | 1,000 / 1,000 | 0 / 0 |
| RF v1 | good | 0,986 / 0,987 | 1,000 / 1,000 | 0 / 0 |
| RF v1 | bad | 0,935 / 0,926 | 1,000 / 1,000 | 8 / 0 |
| RF v2-MMFit | Total | 0,970 / 0,959 | 1,000 / 1,000 | 24 / 0 |
| RF v2-MMFit | front | 0,970 / 0,955 | 1,000 / 1,000 | 21 / 0 |
| RF v2-MMFit | side | n/d / n/d | n/d / n/d | 0 / 0 |
| RF v2-MMFit | diagonal | 0,969 / 0,969 | 1,000 / 1,000 | 3 / 0 |
| RF v2-MMFit | good | 0,983 / 0,978 | 1,000 / 1,000 | 8 / 0 |
| RF v2-MMFit | bad | 0,956 / 0,938 | 1,000 / 1,000 | 16 / 0 |
| RF v2 | Total | 0,981 / 0,979 | 1,000 / 1,000 | 5 / 0 |
| RF v2 | front | 0,980 / 0,977 | 1,000 / 1,000 | 5 / 0 |
| RF v2 | side | n/d / n/d | n/d / n/d | 0 / 0 |
| RF v2 | diagonal | 0,984 / 0,987 | 1,000 / 1,000 | 0 / 0 |
| RF v2 | good | 0,986 / 0,984 | 1,000 / 1,000 | 3 / 0 |
| RF v2 | bad | 0,976 / 0,974 | 1,000 / 1,000 | 2 / 0 |
| CNN v2-MMFit | Total | 0,942 / 0,929 | 0,967 / 0,947 | 35 / 2 |
| CNN v2-MMFit | front | 0,962 / 0,956 | 1,000 / 1,000 | 8 / 0 |
| CNN v2-MMFit | side | n/d / n/d | n/d / n/d | 0 / 0 |
| CNN v2-MMFit | diagonal | 0,832 / 0,851 | 0,900 / 0,875 | 27 / 2 |
| CNN v2-MMFit | good | 0,968 / 0,960 | 0,962 / 0,947 | 13 / 1 |
| CNN v2-MMFit | bad | 0,916 / 0,895 | 0,971 / 0,947 | 22 / 1 |
| CNN v2 | Total | 0,976 / 0,976 | 1,000 / 1,000 | 1 / 0 |
| CNN v2 | front | 0,980 / 0,980 | 1,000 / 1,000 | 0 / 0 |
| CNN v2 | side | n/d / n/d | n/d / n/d | 0 / 0 |
| CNN v2 | diagonal | 0,959 / 0,965 | 1,000 / 1,000 | 1 / 0 |
| CNN v2 | good | 0,995 / 0,996 | 1,000 / 1,000 | 0 / 0 |
| CNN v2 | bad | 0,955 / 0,955 | 1,000 / 1,000 | 1 / 0 |

## Matrizes de confusão

Linhas são os rótulos e colunas são as previsões. Ordem agachamento, rosca e polichinelo.

| Parte | Modelo | Agachamento | Rosca | Polichinelo |
|---|---|---|---|---|
| Validação | RF v1 | 742 / 71 / 0 | 0 / 459 / 0 | 10 / 4 / 35 |
| Validação | RF v2-MMFit | 775 / 27 / 11 | 1 / 458 / 0 | 6 / 4 / 39 |
| Validação | RF v2 | 782 / 31 / 0 | 0 / 459 / 0 | 9 / 2 / 38 |
| Validação | CNN v2-MMFit | 605 / 142 / 66 | 0 / 420 / 39 | 15 / 4 / 30 |
| Validação | CNN v2 | 797 / 15 / 1 | 0 / 458 / 1 | 9 / 5 / 35 |
| T1 janela | RF v1 | 34 / 2 / 0 | 0 / 36 / 0 | 0 / 1 / 9 |
| T1 janela | RF v2-MMFit | 36 / 0 / 0 | 0 / 36 / 0 | 0 / 1 / 9 |
| T1 janela | RF v2 | 36 / 0 / 0 | 0 / 36 / 0 | 0 / 1 / 9 |
| T1 janela | CNN v2-MMFit | 35 / 0 / 1 | 0 / 34 / 2 | 0 / 0 / 10 |
| T1 janela | CNN v2 | 36 / 0 / 0 | 0 / 36 / 0 | 0 / 1 / 9 |
| T2 janela | RF v1 | 182 / 3 / 0 | 6 / 145 / 0 | 4 / 22 / 44 |
| T2 janela | RF v2-MMFit | 182 / 3 / 0 | 6 / 144 / 1 | 4 / 12 / 54 |
| T2 janela | RF v2 | 185 / 0 / 0 | 6 / 145 / 0 | 9 / 17 / 44 |
| T2 janela | CNN v2-MMFit | 179 / 0 / 6 | 3 / 127 / 21 | 0 / 13 / 57 |
| T2 janela | CNN v2 | 185 / 0 / 0 | 7 / 140 / 4 | 1 / 16 / 53 |
| T2 série | RF v1 | 9 / 0 / 0 | 0 / 9 / 0 | 0 / 2 / 7 |
| T2 série | RF v2-MMFit | 9 / 0 / 0 | 0 / 9 / 0 | 0 / 0 / 9 |
| T2 série | RF v2 | 9 / 0 / 0 | 0 / 9 / 0 | 1 / 0 / 8 |
| T2 série | CNN v2-MMFit | 9 / 0 / 0 | 0 / 8 / 1 | 0 / 0 / 9 |
| T2 série | CNN v2 | 9 / 0 / 0 | 0 / 9 / 0 | 0 / 0 / 9 |
| T3 janela | RF v1 | 476 / 29 / 8 | 0 / 356 / 0 | 0 / 0 / 0 |
| T3 janela | RF v2-MMFit | 493 / 11 / 9 | 1 / 340 / 15 | 0 / 0 / 0 |
| T3 janela | RF v2 | 502 / 9 / 2 | 4 / 349 / 3 | 0 / 0 / 0 |
| T3 janela | CNN v2-MMFit | 486 / 27 / 0 | 0 / 321 / 35 | 0 / 0 / 0 |
| T3 janela | CNN v2 | 496 / 17 / 0 | 3 / 352 / 1 | 0 / 0 / 0 |
| T3 vídeo | RF v1 | 22 / 0 / 0 | 0 / 16 / 0 | 0 / 0 / 0 |
| T3 vídeo | RF v2-MMFit | 22 / 0 / 0 | 0 / 16 / 0 | 0 / 0 / 0 |
| T3 vídeo | RF v2 | 22 / 0 / 0 | 0 / 16 / 0 | 0 / 0 / 0 |
| T3 vídeo | CNN v2-MMFit | 22 / 0 / 0 | 0 / 14 / 2 | 0 / 0 / 0 |
| T3 vídeo | CNN v2 | 22 / 0 / 0 | 0 / 16 / 0 | 0 / 0 / 0 |

## Comparações pareadas

Bootstrap hierárquico com 10.000 sorteios e semente 0, por pessoa e por série ou vídeo.
McNemar exato bilateral compara desacordos no acerto das mesmas unidades.

| Parte | Comparação | Δ F1 | IC95% | Cruza zero | McNemar p |
|---|---|---:|---:|---|---:|
| T1 janela | RF v2 − RF v1 | 0,018 | n/d | n/d | 0.5 |
| T1 janela | CNN v2 − RF v2 | 0,000 | n/d | n/d | 1 |
| T1 janela | RF v2 − RF v2-MMFit | 0,000 | n/d | n/d | 1 |
| T2 janela | RF v2 − RF v1 | 0,006 | [-0,002, 0,027] | sim | 0.25 |
| T2 janela | CNN v2 − RF v2 | 0,022 | [-0,023, 0,082] | sim | 0.424 |
| T2 janela | RF v2 − RF v2-MMFit | -0,033 | [-0,110, 0,004] | sim | 0.18 |
| T2 série | RF v2 − RF v1 | 0,038 | [-0,091, 0,246] | sim | 1 |
| T2 série | CNN v2 − RF v2 | 0,037 | [0,000, 0,162] | sim | 1 |
| T2 série | RF v2 − RF v2-MMFit | -0,037 | [-0,162, 0,000] | sim | 1 |
| T3 janela | RF v2 − RF v1 | 0,020 | [-0,012, 0,074] | sim | 0.00188 |
| T3 janela | CNN v2 − RF v2 | -0,006 | [-0,032, 0,026] | sim | 0.701 |
| T3 janela | RF v2 − RF v2-MMFit | 0,011 | [-0,004, 0,041] | sim | 0.000277 |
| T3 vídeo | RF v2 − RF v1 | 0,000 | [0,000, 0,000] | sim | 1 |
| T3 vídeo | CNN v2 − RF v2 | 0,000 | [0,000, 0,000] | sim | 1 |
| T3 vídeo | RF v2 − RF v2-MMFit | 0,000 | [0,000, 0,000] | sim | 1 |

## Tempos e reprodutibilidade

| Fase | Montagem (s) | Processos |
|---|---:|---:|
| Treino | 20,1 | 12 |
| Validação | 12,8 | 12 |
| T2 e T3 | 16,0 | 12 |

| Modelo | Treino (s) | Predição validação (s) | Predição testes (s) |
|---|---:|---:|---:|
| RF v1 | n/d | 0,16 | 0,18 |
| RF v2-MMFit | 0,57 | 0,15 | 0,19 |
| RF v2 | 0,62 | 0,14 | 0,15 |
| CNN v2-MMFit | 191,06 | 0,48 | 0,51 |
| CNN v2 | 998,24 | 0,47 | 0,47 |

Os tempos das CNNs somam as cinco sementes. Houve até 5 treinos paralelos.
A repetição isolada da semente 0 deu exatamente os mesmos tensores em cada uma das duas variantes.
As árvores dos RF v2 bateram com n_jobs=1. O maior delta de probabilidade foi 2.22e-16, com
0 diferenças de classe dentro da tolerância de empate numérico. Nesses empates vale a decisão serial.

## Respostas para a apresentação

1. RF v2 e CNN v2 empataram em T3 por vídeo, com F1 de 1,000.
2. Adicionar Mendeley elevou o F1 por janela em T3 nos dois modelos. Por vídeo, o RF ficou em 1,000 e a CNN subiu de 0,967 para 1,000.
3. O RF v1 acertou os 38 vídeos externos com decisão e obteve F1 0,960 em T1 por janela. A capacidade de reconhecer o exercício em vista lateral ficou sem estimativa.

**Decisão.** Recomendo manter o RF v1 pelo critério congelado. Δ RF v2 − RF v1 em T3 vídeo 0,000, T1 0,018, T2 janela 0,006 e T2 série 0,038.
O protocolo exige ganho em T3 por vídeo e perda máxima de 0,02 em T1 e nas duas leituras de T2.

Em T3 por janela, o RF v2 ganhou 0,020 em F1. O IC95% hierárquico de −0,012 a 0,074
cruza zero. McNemar por janela deu p = 0,0019, um resultado que trata janelas como pares
e deve ser lido junto com o intervalo que leva em conta pessoa e vídeo.

T3 tem seis pessoas. Os vídeos têm um rótulo por arquivo, agachamento sem peso e rosca alternada
com halter. O Mendeley foi gravado a 15 FPS, interpolado para 30 Hz e contém agachamento e rosca
como alvos da Etapa 2. Polichinelo vem do MM-Fit.

Números derivados de `data/processed/experiments/etapa2/v2/results.json`.

## Verificação

Suíte Python na worktree experimental com 599 aprovados e 9 pulados em 59,08 s.
Os seis testes CNN passaram no ambiente CPU de Torch, incluindo os três pulados na
suíte principal. Os cinco testes Streamlit passaram no ambiente de frontend.
Cinco casos dependentes de artefatos científicos locais ficaram pulados.
