# Segmentador exercício × repouso no Treino ao vivo

O detector atual mede movimento. Caminhar entre séries mantém a sessão em estado ativo
e pode juntar exercícios, deslocamento e manipulação de peso na mesma candidata.

```text
Tempo          ├──── série A ────┼─ caminhada ─┼──── série B ────┤
F0             ├────────────────── trecho ativo ────────────────┤
Meta de S      ├──── exercício ──┤   repouso   ├──── exercício ──┤
```

## Resultado principal · w17 e w12

| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 9/15 | 13/15 | 10 | 0 | 0 | 162 | 5,7% | -1,97 s |
| D | 9/15 | 11/15 | 9 | 0 | 0 | 7 | 50,0% | -1,87 s |
| S | 12/15 | 12/15 | 12 | 0 | 0 | 7 | 63,2% | 0,73 s |
| S+D | 12/15 | 12/15 | 12 | 0 | 0 | 5 | 70,6% | 0,73 s |
| Segmentos | 14/15 | 14/15 | 14 | 0 | 0 | 218 | 6,0% | 1,70 s |

O replay por segmentos anotados recuperou 14/15 no critério (i). Ele recebe os limites dos rótulos como ponto de partida e serve de referência de teto.

Os falsos e a precisão da tabela usam o critério (ii). Atraso mede a primeira confirmação
de estado ativo em relação ao início rotulado. Valores negativos indicam estado ativo antecipado,
inclusive quando a sessão já estava ativa por um trecho anterior. O atraso mede tempo de vídeo
e estado de exercício. A classificação do nome na tela e a latência de rede estão fora desse cálculo.

O critério (i) reproduziu os 9/15 de F0 e D e as 9 falsas de D da medição anterior.
Pelo critério (ii), F0 cobriu metade do rótulo em 13 séries e acertou a classe em 10.
S cobriu 12 e acertou todas elas. Aplicar D depois de S preservou essas 12 e reduziu as falsas de 7 para 5.

## Como funciona

S usa janelas causais de 1 s com passo de 0,5 s. Os 36 atributos e a elegibilidade vêm do
mesmo pós-pose do RF. Janela sem atributos válidos recebe probabilidade zero. Janela
com movimento abaixo de 0,01798 entra diretamente em repouso parado,
fecha o trecho no centro da primeira janela parada e zera a suavização.

A média exponencial usa α = 2/(N+1). O estado entra após uma sequência acima de τ_on,
e sai após uma sequência abaixo de τ_off. A borda retrospectiva fica no centro da primeira janela
da sequência. A confirmação só ocorre após receber a última janela. Os trechos seguem para
o RF e o contador do ao vivo, com mínimo de 2 s, classe obrigatória e corte em 120 s.

**Parâmetros congelados.** N = 3, τ_on = 0,80, τ_off = 0,30, T_on = 0,5 s e T_off = 1,0 s.
D usa a fração de classes positivas no trecho com τ = 0,512821.
Na grade discreta, 0,5 s corresponde a um passo de evidência e 1 s a dois passos consecutivos.

A calibração treinou cinco regressões logísticas padronizadas e balanceadas, cada uma em
quatro treinos. O quinto treino recebe probabilidades fora da dobra. Em w17 e w12, o
segmentador e D usaram o gate_v1 congelado.

A grade cruzou N de 1 ou 3, τ_on de 0,50, 0,65 ou 0,80, τ_off de 0,30 ou 0,45 e
T_on e T_off de 0,5 ou 1 s. Os 48 pontos foram comparados após a análise real dos trechos.
A utilidade foi corretas (ii) − 0,25 × falsas (ii) − 0,5 × juntadas. Empates preferiram
mais corretas, mais encontradas, menos falsas, menos juntadas e, por fim, a ordem da grade.
O melhor ponto obteve utilidade 18,00 com 25 corretas, 28 falsas e 0 juntadas na calibração.

## Como ler as métricas

(i) exige pelo menos metade da candidata dentro do rótulo. (ii) exige cobertura de pelo menos
metade do rótulo pela candidata. O casamento maximiza o número de pares com rótulos do produto
e depois a interseção total. Candidatas excedentes com vínculo ao produto são duplicadas.
As demais são falsas de outro exercício se atingirem o critério naquele rótulo, ou de intervalo
quando ficam sem vínculo. Precisão divide as classes corretas pela lista inteira.

Uma juntada cobre pelo menos metade de dois rótulos de qualquer exercício. Uma partida
é um rótulo do produto com pelo menos duas candidatas que satisfaçam (i). O erro de borda
é absoluto. Contagem usa os pares de exercício correto e MAE só nas contagens numéricas.

## Estados estimados no tempo de vídeo

| Parte | Treino | Exercício | Repouso parado | Repouso em movimento | Sem observação |
|---|---|---:|---:|---:|---:|
| Medição | Total | 4,9% | 37,2% | 56,9% | 1,0% |
| Medição | w17 | 6,4% | 24,1% | 69,5% | 0,0% |
| Medição | w12 | 4,0% | 45,8% | 48,6% | 1,6% |
| Calibração OOF | Total | 6,6% | 17,5% | 73,5% | 2,4% |
| Calibração OOF | w05 | 9,5% | 17,0% | 70,5% | 3,0% |
| Calibração OOF | w11 | 6,8% | 17,6% | 69,8% | 5,9% |
| Calibração OOF | w14 | 10,4% | 11,4% | 75,0% | 3,1% |
| Calibração OOF | w16 | 3,7% | 21,1% | 75,1% | 0,1% |
| Calibração OOF | w19 | 3,9% | 18,0% | 78,1% | 0,1% |

## Medição congelada

### Total

| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 9/15 | 13/15 | 10 | 0 | 0 | 162 | 5,7% | -1,97 s |
| D | 9/15 | 11/15 | 9 | 0 | 0 | 7 | 50,0% | -1,87 s |
| S | 12/15 | 12/15 | 12 | 0 | 0 | 7 | 63,2% | 0,73 s |
| S+D | 12/15 | 12/15 | 12 | 0 | 0 | 5 | 70,6% | 0,73 s |
| Segmentos | 14/15 | 14/15 | 14 | 0 | 0 | 218 | 6,0% | 1,70 s |

| Método | Critério | Corretas | Outros | Intervalo | Duplicadas | Precisão | Início abs. med./P90 (s) | Fim abs. med./P90 (s) | Atraso med./P90 (s) | Contagens exatas / numéricas | MAE | n/d |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | i | 9 | 12 | 154 | 0 | 5,1% | 2,23 / 6,77 | 4,97 / 9,89 | -1,03 / 0,67 | 2/2 | 0,00 | 7 |
| F0 | ii | 10 | 33 | 129 | 0 | 5,7% | 3,17 / 23,71 | 5,33 / 10,47 | -1,97 / 0,62 | 2/2 | 0,00 | 8 |
| D | i | 9 | 0 | 9 | 0 | 50,0% | 2,23 / 6,77 | 4,97 / 9,89 | -1,03 / 0,67 | 2/2 | 0,00 | 7 |
| D | ii | 9 | 0 | 7 | 0 | 50,0% | 3,07 / 13,27 | 5,33 / 10,67 | -1,87 / 0,67 | 2/2 | 0,00 | 7 |
| S | i | 12 | 0 | 7 | 0 | 63,2% | 0,92 / 3,22 | 2,07 / 2,93 | 0,73 / 1,50 | 1/7 | 2,29 | 5 |
| S | ii | 12 | 0 | 7 | 0 | 63,2% | 0,92 / 3,22 | 2,07 / 2,93 | 0,73 / 1,50 | 1/7 | 2,29 | 5 |
| S+D | i | 12 | 0 | 5 | 0 | 70,6% | 0,92 / 3,22 | 2,07 / 2,93 | 0,73 / 1,50 | 1/7 | 2,29 | 5 |
| S+D | ii | 12 | 0 | 5 | 0 | 70,6% | 0,92 / 3,22 | 2,07 / 2,93 | 0,73 / 1,50 | 1/7 | 2,29 | 5 |
| Segmentos | i | 14 | 17 | 201 | 0 | 6,0% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 4/5 | 2,00 | 9 |
| Segmentos | ii | 14 | 17 | 201 | 0 | 6,0% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 4/5 | 2,00 | 9 |

### w17

| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 6/11 | 9/11 | 7 | 0 | 0 | 48 | 12,3% | -1,97 s |
| D | 6/11 | 8/11 | 6 | 0 | 0 | 2 | 60,0% | -1,92 s |
| S | 8/11 | 8/11 | 8 | 0 | 0 | 2 | 80,0% | -0,68 s |
| S+D | 8/11 | 8/11 | 8 | 0 | 0 | 0 | 100,0% | -0,68 s |
| Segmentos | 10/11 | 10/11 | 10 | 0 | 0 | 84 | 10,6% | 1,70 s |

| Método | Critério | Corretas | Outros | Intervalo | Duplicadas | Precisão | Início abs. med./P90 (s) | Fim abs. med./P90 (s) | Atraso med./P90 (s) | Contagens exatas / numéricas | MAE | n/d |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | i | 6 | 5 | 46 | 0 | 10,5% | 2,65 / 6,12 | 2,05 / 7,97 | -1,45 / -0,15 | 0/0 | n/d | 6 |
| F0 | ii | 7 | 17 | 31 | 0 | 12,3% | 3,17 / 18,79 | 3,77 / 12,43 | -1,97 / -0,50 | 0/0 | n/d | 7 |
| D | i | 6 | 0 | 4 | 0 | 60,0% | 2,65 / 6,12 | 2,05 / 7,97 | -1,45 / -0,15 | 0/0 | n/d | 6 |
| D | ii | 6 | 0 | 2 | 0 | 60,0% | 3,12 / 13,90 | 5,00 / 13,79 | -1,92 / -0,38 | 0/0 | n/d | 6 |
| S | i | 8 | 0 | 2 | 0 | 80,0% | 1,52 / 3,29 | 2,23 / 3,06 | -0,68 / 0,85 | 0/3 | 4,00 | 5 |
| S | ii | 8 | 0 | 2 | 0 | 80,0% | 1,52 / 3,29 | 2,23 / 3,06 | -0,68 / 0,85 | 0/3 | 4,00 | 5 |
| S+D | i | 8 | 0 | 0 | 0 | 100,0% | 1,52 / 3,29 | 2,23 / 3,06 | -0,68 / 0,85 | 0/3 | 4,00 | 5 |
| S+D | ii | 8 | 0 | 0 | 0 | 100,0% | 1,52 / 3,29 | 2,23 / 3,06 | -0,68 / 0,85 | 0/3 | 4,00 | 5 |
| Segmentos | i | 10 | 10 | 74 | 0 | 10,6% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 0/1 | 10,00 | 9 |
| Segmentos | ii | 10 | 10 | 74 | 0 | 10,6% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 0/1 | 10,00 | 9 |

### w12

| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 3/4 | 4/4 | 3 | 0 | 0 | 114 | 2,5% | -2,17 s |
| D | 3/4 | 3/4 | 3 | 0 | 0 | 5 | 37,5% | 0,67 s |
| S | 4/4 | 4/4 | 4 | 0 | 0 | 5 | 44,4% | 1,38 s |
| S+D | 4/4 | 4/4 | 4 | 0 | 0 | 5 | 44,4% | 1,38 s |
| Segmentos | 4/4 | 4/4 | 4 | 0 | 0 | 134 | 2,9% | 1,70 s |

| Método | Critério | Corretas | Outros | Intervalo | Duplicadas | Precisão | Início abs. med./P90 (s) | Fim abs. med./P90 (s) | Atraso med./P90 (s) | Contagens exatas / numéricas | MAE | n/d |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | i | 3 | 7 | 108 | 0 | 2,5% | 0,53 / 5,07 | 5,33 / 9,60 | 0,67 / 0,69 | 2/2 | 0,00 | 1 |
| F0 | ii | 3 | 16 | 98 | 0 | 2,5% | 3,37 / 19,92 | 7,32 / 10,26 | -2,17 / 0,69 | 2/2 | 0,00 | 1 |
| D | i | 3 | 0 | 5 | 0 | 37,5% | 0,53 / 5,07 | 5,33 / 9,60 | 0,67 / 0,69 | 2/2 | 0,00 | 1 |
| D | ii | 3 | 0 | 5 | 0 | 37,5% | 0,53 / 5,07 | 5,33 / 9,60 | 0,67 / 0,69 | 2/2 | 0,00 | 1 |
| S | i | 4 | 0 | 5 | 0 | 44,4% | 0,92 / 1,88 | 1,55 / 1,98 | 1,38 / 2,35 | 1/4 | 1,00 | 0 |
| S | ii | 4 | 0 | 5 | 0 | 44,4% | 0,92 / 1,88 | 1,55 / 1,98 | 1,38 / 2,35 | 1/4 | 1,00 | 0 |
| S+D | i | 4 | 0 | 5 | 0 | 44,4% | 0,92 / 1,88 | 1,55 / 1,98 | 1,38 / 2,35 | 1/4 | 1,00 | 0 |
| S+D | ii | 4 | 0 | 5 | 0 | 44,4% | 0,92 / 1,88 | 1,55 / 1,98 | 1,38 / 2,35 | 1/4 | 1,00 | 0 |
| Segmentos | i | 4 | 7 | 127 | 0 | 2,9% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 4/4 | 0,00 | 0 |
| Segmentos | ii | 4 | 7 | 127 | 0 | 2,9% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 4/4 | 0,00 | 0 |


## Calibração fora da dobra

### Total

| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 9/44 | 31/44 | 21 | 25 | 0 | 174 | 10,2% | -7,97 s |
| D | 9/44 | 17/44 | 17 | 5 | 0 | 3 | 85,0% | -3,07 s |
| S | 32/44 | 25/44 | 25 | 0 | 4 | 28 | 47,2% | 1,63 s |
| S+D | 32/44 | 25/44 | 25 | 0 | 4 | 24 | 51,0% | 1,63 s |
| Segmentos | 42/44 | 42/44 | 40 | 0 | 0 | 344 | 10,4% | 1,70 s |

| Método | Critério | Corretas | Outros | Intervalo | Duplicadas | Precisão | Início abs. med./P90 (s) | Fim abs. med./P90 (s) | Atraso med./P90 (s) | Contagens exatas / numéricas | MAE | n/d |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | i | 9 | 24 | 172 | 0 | 4,4% | 2,73 / 7,96 | 9,23 / 15,81 | -1,53 / 0,20 | 5/5 | 0,00 | 4 |
| F0 | ii | 21 | 70 | 104 | 0 | 10,2% | 7,63 / 39,47 | 16,23 / 68,27 | -7,97 / -0,03 | 6/6 | 0,00 | 15 |
| D | i | 9 | 0 | 11 | 0 | 45,0% | 2,73 / 7,96 | 9,23 / 15,81 | -1,53 / 0,20 | 5/5 | 0,00 | 4 |
| D | ii | 17 | 2 | 1 | 0 | 85,0% | 4,27 / 14,33 | 14,43 / 44,59 | -3,07 / 0,33 | 6/6 | 0,00 | 11 |
| S | i | 32 | 6 | 11 | 4 | 60,4% | 1,75 / 5,22 | 1,47 / 4,90 | 1,67 / 5,69 | 1/27 | 2,11 | 5 |
| S | ii | 25 | 6 | 22 | 0 | 47,2% | 1,20 / 3,88 | 1,43 / 2,33 | 1,63 / 4,35 | 1/23 | 1,35 | 2 |
| S+D | i | 32 | 6 | 7 | 4 | 65,3% | 1,75 / 5,22 | 1,47 / 4,90 | 1,67 / 5,69 | 1/27 | 2,11 | 5 |
| S+D | ii | 25 | 6 | 18 | 0 | 51,0% | 1,20 / 3,88 | 1,43 / 2,33 | 1,63 / 4,35 | 1/23 | 1,35 | 2 |
| Segmentos | i | 40 | 61 | 283 | 0 | 10,4% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 28/34 | 0,18 | 6 |
| Segmentos | ii | 40 | 61 | 283 | 0 | 10,4% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 28/34 | 0,18 | 6 |

### w05

| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 1/9 | 5/9 | 3 | 4 | 0 | 28 | 9,1% | -38,27 s |
| D | 1/9 | 1/9 | 1 | 0 | 0 | 0 | 100,0% | -2,53 s |
| S | 5/9 | 4/9 | 4 | 0 | 0 | 15 | 21,1% | 1,95 s |
| S+D | 5/9 | 4/9 | 4 | 0 | 0 | 11 | 26,7% | 1,95 s |
| Segmentos | 9/9 | 9/9 | 9 | 0 | 0 | 64 | 12,3% | 1,70 s |

| Método | Critério | Corretas | Outros | Intervalo | Duplicadas | Precisão | Início abs. med./P90 (s) | Fim abs. med./P90 (s) | Atraso med./P90 (s) | Contagens exatas / numéricas | MAE | n/d |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | i | 1 | 4 | 28 | 0 | 3,0% | 3,73 / 3,73 | 14,43 / 14,43 | -2,53 / -2,53 | 0/0 | n/d | 1 |
| F0 | ii | 3 | 15 | 13 | 0 | 9,1% | 6,80 / 64,67 | 14,43 / 63,46 | -38,27 / -3,76 | 0/0 | n/d | 3 |
| D | i | 1 | 0 | 0 | 0 | 100,0% | 3,73 / 3,73 | 14,43 / 14,43 | -2,53 / -2,53 | 0/0 | n/d | 1 |
| D | ii | 1 | 0 | 0 | 0 | 100,0% | 3,73 / 3,73 | 14,43 / 14,43 | -2,53 / -2,53 | 0/0 | n/d | 1 |
| S | i | 5 | 3 | 11 | 0 | 26,3% | 1,80 / 3,97 | 1,47 / 3,79 | 1,63 / 4,25 | 0/4 | 1,75 | 1 |
| S | ii | 4 | 3 | 12 | 0 | 21,1% | 1,48 / 4,11 | 1,28 / 1,93 | 1,95 / 4,58 | 0/4 | 1,75 | 0 |
| S+D | i | 5 | 3 | 7 | 0 | 33,3% | 1,80 / 3,97 | 1,47 / 3,79 | 1,63 / 4,25 | 0/4 | 1,75 | 1 |
| S+D | ii | 4 | 3 | 8 | 0 | 26,7% | 1,48 / 4,11 | 1,28 / 1,93 | 1,95 / 4,58 | 0/4 | 1,75 | 0 |
| Segmentos | i | 9 | 12 | 52 | 0 | 12,3% | 0,50 / 0,74 | 0,00 / 0,00 | 1,70 / 1,94 | 7/7 | 0,00 | 2 |
| Segmentos | ii | 9 | 12 | 52 | 0 | 12,3% | 0,50 / 0,74 | 0,00 / 0,00 | 1,70 / 1,94 | 7/7 | 0,00 | 2 |

### w11

| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 2/9 | 7/9 | 6 | 6 | 0 | 38 | 13,3% | -7,97 s |
| D | 2/9 | 6/9 | 6 | 1 | 0 | 0 | 100,0% | -7,25 s |
| S | 8/9 | 7/9 | 7 | 0 | 1 | 2 | 77,8% | 1,57 s |
| S+D | 8/9 | 7/9 | 7 | 0 | 1 | 2 | 77,8% | 1,57 s |
| Segmentos | 9/9 | 9/9 | 9 | 0 | 0 | 80 | 10,1% | 1,70 s |

| Método | Critério | Corretas | Outros | Intervalo | Duplicadas | Precisão | Início abs. med./P90 (s) | Fim abs. med./P90 (s) | Atraso med./P90 (s) | Contagens exatas / numéricas | MAE | n/d |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | i | 2 | 3 | 40 | 0 | 4,4% | 8,45 / 9,10 | 14,17 / 15,82 | -7,25 / -6,60 | 2/2 | 0,00 | 0 |
| F0 | ii | 6 | 13 | 25 | 0 | 13,3% | 9,17 / 11,15 | 19,27 / 68,40 | -7,97 / -1,00 | 2/2 | 0,00 | 4 |
| D | i | 2 | 0 | 4 | 0 | 33,3% | 8,45 / 9,10 | 14,17 / 15,82 | -7,25 / -6,60 | 2/2 | 0,00 | 0 |
| D | ii | 6 | 0 | 0 | 0 | 100,0% | 8,45 / 11,45 | 17,75 / 34,73 | -7,25 / -0,48 | 2/2 | 0,00 | 4 |
| S | i | 8 | 0 | 0 | 1 | 88,9% | 1,40 / 3,07 | 1,35 / 5,82 | 1,87 / 3,53 | 0/7 | 1,86 | 1 |
| S | ii | 7 | 0 | 2 | 0 | 77,8% | 1,10 / 3,20 | 1,27 / 2,23 | 1,57 / 3,67 | 0/6 | 1,17 | 1 |
| S+D | i | 8 | 0 | 0 | 1 | 88,9% | 1,40 / 3,07 | 1,35 / 5,82 | 1,87 / 3,53 | 0/7 | 1,86 | 1 |
| S+D | ii | 7 | 0 | 2 | 0 | 77,8% | 1,10 / 3,20 | 1,27 / 2,23 | 1,57 / 3,67 | 0/6 | 1,17 | 1 |
| Segmentos | i | 9 | 11 | 69 | 0 | 10,1% | 0,50 / 0,58 | 0,00 / 0,00 | 1,70 / 1,78 | 9/9 | 0,00 | 0 |
| Segmentos | ii | 9 | 11 | 69 | 0 | 10,1% | 0,50 / 0,58 | 0,00 / 0,00 | 1,70 / 1,78 | 9/9 | 0,00 | 0 |

### w14

| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 0/9 | 6/9 | 2 | 9 | 0 | 25 | 6,5% | -49,65 s |
| D | 0/9 | 1/9 | 1 | 2 | 0 | 2 | 33,3% | -3,27 s |
| S | 9/9 | 6/9 | 6 | 0 | 2 | 8 | 42,9% | 1,92 s |
| S+D | 9/9 | 6/9 | 6 | 0 | 2 | 8 | 42,9% | 1,92 s |
| Segmentos | 9/9 | 9/9 | 9 | 0 | 0 | 62 | 12,7% | 1,70 s |

| Método | Critério | Corretas | Outros | Intervalo | Duplicadas | Precisão | Início abs. med./P90 (s) | Fim abs. med./P90 (s) | Atraso med./P90 (s) | Contagens exatas / numéricas | MAE | n/d |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | i | 0 | 1 | 30 | 0 | 0,0% | n/d / n/d | n/d / n/d | n/d / n/d | 0/0 | n/d | 0 |
| F0 | ii | 2 | 8 | 17 | 0 | 6,5% | 12,38 / 56,33 | 20,10 / 76,02 | -49,65 / -3,47 | 1/1 | 0,00 | 1 |
| D | i | 0 | 0 | 3 | 0 | 0,0% | n/d / n/d | n/d / n/d | n/d / n/d | 0/0 | n/d | 0 |
| D | ii | 1 | 2 | 0 | 0 | 33,3% | 4,47 / 4,47 | 16,33 / 16,33 | -3,27 / -3,27 | 1/1 | 0,00 | 0 |
| S | i | 9 | 3 | 0 | 2 | 64,3% | 2,17 / 9,10 | 1,73 / 2,95 | 2,63 / 9,57 | 1/8 | 2,50 | 1 |
| S | ii | 6 | 3 | 5 | 0 | 42,9% | 1,45 / 3,12 | 1,75 / 2,20 | 1,92 / 3,58 | 1/6 | 1,33 | 0 |
| S+D | i | 9 | 3 | 0 | 2 | 64,3% | 2,17 / 9,10 | 1,73 / 2,95 | 2,63 / 9,57 | 1/8 | 2,50 | 1 |
| S+D | ii | 6 | 3 | 5 | 0 | 42,9% | 1,45 / 3,12 | 1,75 / 2,20 | 1,92 / 3,58 | 1/6 | 1,33 | 0 |
| Segmentos | i | 9 | 14 | 48 | 0 | 12,7% | 0,50 / 0,63 | 0,00 / 0,00 | 1,70 / 1,83 | 7/8 | 0,12 | 1 |
| Segmentos | ii | 9 | 14 | 48 | 0 | 12,7% | 0,50 / 0,63 | 0,00 / 0,00 | 1,70 / 1,83 | 7/8 | 0,12 | 1 |

### w16

| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 5/10 | 8/10 | 6 | 2 | 0 | 51 | 10,2% | -3,37 s |
| D | 5/10 | 6/10 | 6 | 0 | 0 | 1 | 85,7% | -1,53 s |
| S | 6/10 | 4/10 | 4 | 0 | 1 | 3 | 57,1% | 1,12 s |
| S+D | 6/10 | 4/10 | 4 | 0 | 1 | 3 | 57,1% | 1,12 s |
| Segmentos | 8/10 | 8/10 | 6 | 0 | 0 | 87 | 6,3% | 1,70 s |

| Método | Critério | Corretas | Outros | Intervalo | Duplicadas | Precisão | Início abs. med./P90 (s) | Fim abs. med./P90 (s) | Atraso med./P90 (s) | Contagens exatas / numéricas | MAE | n/d |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | i | 5 | 10 | 44 | 0 | 8,5% | 2,73 / 4,93 | 8,63 / 13,11 | -1,53 / 0,41 | 2/2 | 0,00 | 3 |
| F0 | ii | 6 | 19 | 32 | 0 | 10,2% | 4,57 / 41,57 | 8,93 / 23,38 | -3,37 / 0,17 | 2/2 | 0,00 | 4 |
| D | i | 5 | 0 | 2 | 0 | 71,4% | 2,73 / 4,93 | 8,63 / 13,11 | -1,53 / 0,41 | 2/2 | 0,00 | 3 |
| D | ii | 6 | 0 | 1 | 0 | 85,7% | 2,73 / 11,38 | 8,93 / 14,48 | -1,53 / 0,33 | 2/2 | 0,00 | 4 |
| S | i | 6 | 0 | 0 | 1 | 85,7% | 1,15 / 11,55 | 1,42 / 10,68 | 1,12 / 12,02 | 0/5 | 2,80 | 1 |
| S | ii | 4 | 0 | 3 | 0 | 57,1% | 0,65 / 2,82 | 1,25 / 1,44 | 1,12 / 3,29 | 0/4 | 1,50 | 0 |
| S+D | i | 6 | 0 | 0 | 1 | 85,7% | 1,15 / 11,55 | 1,42 / 10,68 | 1,12 / 12,02 | 0/5 | 2,80 | 1 |
| S+D | ii | 4 | 0 | 3 | 0 | 57,1% | 0,65 / 2,82 | 1,25 / 1,44 | 1,12 / 3,29 | 0/4 | 1,50 | 0 |
| Segmentos | i | 6 | 13 | 74 | 0 | 6,3% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 3/6 | 0,50 | 0 |
| Segmentos | ii | 6 | 13 | 74 | 0 | 6,3% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 3/6 | 0,50 | 0 |

### w19

| Método | Reais (i) | Reais (ii) | Corretas (ii) | Juntadas | Partidas | Falsas (ii) | Precisão (ii) | Atraso med. (ii) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 1/7 | 5/7 | 4 | 4 | 0 | 32 | 10,8% | -23,43 s |
| D | 1/7 | 3/7 | 3 | 2 | 0 | 0 | 100,0% | -0,03 s |
| S | 4/7 | 4/7 | 4 | 0 | 0 | 0 | 100,0% | 1,67 s |
| S+D | 4/7 | 4/7 | 4 | 0 | 0 | 0 | 100,0% | 1,67 s |
| Segmentos | 7/7 | 7/7 | 7 | 0 | 0 | 51 | 12,1% | 1,70 s |

| Método | Critério | Corretas | Outros | Intervalo | Duplicadas | Precisão | Início abs. med./P90 (s) | Fim abs. med./P90 (s) | Atraso med./P90 (s) | Contagens exatas / numéricas | MAE | n/d |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | i | 1 | 6 | 30 | 0 | 2,7% | 1,13 / 1,13 | 1,30 / 1,30 | 0,07 / 0,07 | 1/1 | 0,00 | 0 |
| F0 | ii | 4 | 15 | 17 | 0 | 10,8% | 24,63 / 33,49 | 41,60 / 65,23 | -23,43 / 0,03 | 1/1 | 0,00 | 3 |
| D | i | 1 | 0 | 2 | 0 | 33,3% | 1,13 / 1,13 | 1,30 / 1,30 | 0,07 / 0,07 | 1/1 | 0,00 | 0 |
| D | ii | 3 | 0 | 0 | 0 | 100,0% | 1,23 / 30,67 | 41,60 / 56,85 | -0,03 / 0,05 | 1/1 | 0,00 | 2 |
| S | i | 4 | 0 | 0 | 0 | 100,0% | 1,85 / 2,52 | 0,92 / 7,64 | 1,67 / 2,60 | 0/3 | 1,00 | 1 |
| S | ii | 4 | 0 | 0 | 0 | 100,0% | 1,85 / 2,52 | 0,92 / 7,64 | 1,67 / 2,60 | 0/3 | 1,00 | 1 |
| S+D | i | 4 | 0 | 0 | 0 | 100,0% | 1,85 / 2,52 | 0,92 / 7,64 | 1,67 / 2,60 | 0/3 | 1,00 | 1 |
| S+D | ii | 4 | 0 | 0 | 0 | 100,0% | 1,85 / 2,52 | 0,92 / 7,64 | 1,67 / 2,60 | 0/3 | 1,00 | 1 |
| Segmentos | i | 7 | 11 | 40 | 0 | 12,1% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 2/4 | 0,50 | 3 |
| Segmentos | ii | 7 | 11 | 40 | 0 | 12,1% | 0,50 / 0,50 | 0,00 / 0,00 | 1,70 / 1,70 | 2/4 | 0,50 | 3 |

## Contagem e bordas na medição

Os grupos de comparação usam pares corretos pelo critério (ii). Bordas próximas
significam até 1 s de erro tanto no início quanto no fim. As amostras podem conter
exercícios diferentes. Leia a diferença de MAE como descritiva.

| Método | Bordas até 1 s | Exatas / numéricas | MAE | n/d |
|---|---|---:|---:|---:|
| F0 | sim | 0/0 | n/d | 0 |
| F0 | não | 2/2 | 0,00 | 8 |
| D | sim | 0/0 | n/d | 0 |
| D | não | 2/2 | 0,00 | 7 |
| S | sim | 0/0 | n/d | 1 |
| S | não | 1/7 | 2,29 | 4 |
| S+D | sim | 0/0 | n/d | 1 |
| S+D | não | 1/7 | 2,29 | 4 |
| Segmentos | sim | 4/5 | 2,00 | 9 |
| Segmentos | não | 0/0 | n/d | 0 |

S forneceu contagem numérica em 7 das 12 séries corretas. Uma foi exata, com MAE de 2,29
repetições no conjunto de sete. A única série de S com ambas as bordas a até 1 s ficou
sem contagem, o que deixou sem estimativa o efeito de um corte mais preciso sobre o contador.

## Decisão e limites

A medição sustenta recomendar S pelo critério congelado.
Pelo critério (ii), S teve 12 corretas, 7 falsas e 0 juntadas. F0 teve 10 corretas e 0 juntadas. D teve 9 corretas e 7 falsas.

A medição tem 15 séries reais. Uma série de diferença é inconclusiva. O MM-Fit traz rótulos
de exercício. Caminhar e pegar peso podem aparecer nos intervalos sem anotação própria.
O replay usa pose de arquivo e fica fora das condições de entrega pela rede do ao vivo.

Calibração em 349,8 s e medição em 295,4 s. Os parâmetros e a grade completa estão no JSON local.
Os tempos são da rodada final. Ela reutilizou os caches de pose e calculou atributos sem montar
o relatório descritivo a cada janela. Em 16 janelas de calibração, atributos e elegibilidade
coincidiram com o pipeline completo.

## Verificação

Suíte Python na worktree experimental. 630 passed, 6 skipped in 67.73s (0:01:07)

Testes Streamlit no ambiente de frontend. 5 passed in 5.52s
