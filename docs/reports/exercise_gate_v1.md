# Medição do gate de exercício ao vivo

Experimento offline com o Random Forest, as features, o contador e o detector de repouso do produto.
Os participantes 4, 7 e 9 ficaram reservados. A calibração usou w05, w11, w14, w16 e w19.
O modelo logístico padronizado foi congelado antes de extrair w17 e w12.

- O limiar do gate é **0.512821**.
- O treino usou **4654** janelas.
- D reteve **60,0%** das séries reais na sessão contínua.
- D removeu **94,6%** das séries falsas de F0.

A sessão usa o motor real com poses de arquivo a 30 Hz e mantém o corte de série de 120 s.
Apenas o limite de sessão foi ampliado em memória para replay integral, e a prévia periódica foi desativada.
A candidata recebe o rótulo com maior interseção se cobrir pelo menos metade de seus quadros.
Cada série rotulada entra uma vez na retenção. A precisão divide as séries únicas com exercício certo
pela lista inteira, incluindo duplicatas, classes erradas e candidatas falsas. Para comparar contagem,
usa-se o trecho certo de maior interseção. Falsas são as candidatas associadas a outros exercícios ou intervalos.

O limiar foi escolhido por validação deixando um treino de fora. A retenção para escolher o limiar
é relativa às séries do produto alcançadas por F0 na calibração. A recomendação usa a retenção absoluta
sobre todos os rótulos do produto da medição. Os negativos de intervalo exigiram score de movimento
acima do limiar de repouso. Janelas de séries rotuladas entraram se elegíveis.

## Medição congelada — Sessão contínua

### Total (94.46 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 9/15 | 9 | 12 | 154 | 5,1% | 2/2 | 0,00 | 7 | 1963 |
| A | 2/15 | 2 | 2 | 16 | 10,0% | 2/2 | 0,00 | 0 | 258 |
| C | 7/15 | 7 | 7 | 126 | 5,0% | 1/1 | 0,00 | 6 | 1311 |
| D | 9/15 | 9 | 0 | 9 | 50,0% | 2/2 | 0,00 | 7 | 331 |
| C∧D | 7/15 | 7 | 0 | 4 | 63,6% | 1/1 | 0,00 | 6 | 199 |

### w17 (37.53 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 6/11 | 6 | 5 | 46 | 10,5% | 0/0 | n/d | 6 | 749 |
| A | 0/11 | 0 | 1 | 5 | 0,0% | 0/0 | n/d | 0 | 66 |
| C | 5/11 | 5 | 1 | 34 | 12,5% | 0/0 | n/d | 5 | 415 |
| D | 6/11 | 6 | 0 | 4 | 60,0% | 0/0 | n/d | 6 | 179 |
| C∧D | 5/11 | 5 | 0 | 1 | 83,3% | 0/0 | n/d | 5 | 95 |

### w12 (56.93 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 3/4 | 3 | 7 | 108 | 2,5% | 2/2 | 0,00 | 1 | 1214 |
| A | 2/4 | 2 | 1 | 11 | 14,3% | 2/2 | 0,00 | 0 | 192 |
| C | 2/4 | 2 | 6 | 92 | 2,0% | 1/1 | 0,00 | 1 | 896 |
| D | 3/4 | 3 | 0 | 5 | 37,5% | 2/2 | 0,00 | 1 | 152 |
| C∧D | 2/4 | 2 | 0 | 3 | 40,0% | 1/1 | 0,00 | 1 | 104 |

## Medição congelada — Segmentos integrais

### Total (94.46 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 14/15 | 14 | 17 | 201 | 6,0% | 4/5 | 2,00 | 9 | 1920 |
| A | 4/15 | 4 | 1 | 18 | 17,4% | 4/4 | 0,00 | 0 | 233 |
| C | 13/15 | 13 | 16 | 171 | 6,5% | 4/5 | 2,00 | 8 | 1598 |
| D | 14/15 | 14 | 0 | 9 | 60,9% | 4/5 | 2,00 | 9 | 278 |
| C∧D | 13/15 | 13 | 0 | 6 | 68,4% | 4/5 | 2,00 | 8 | 244 |

### w17 (37.53 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 10/11 | 10 | 10 | 74 | 10,6% | 0/1 | 10,00 | 9 | 762 |
| A | 0/11 | 0 | 1 | 6 | 0,0% | 0/0 | n/d | 0 | 62 |
| C | 9/11 | 9 | 9 | 60 | 11,5% | 0/1 | 10,00 | 8 | 665 |
| D | 10/11 | 10 | 0 | 4 | 71,4% | 0/1 | 10,00 | 9 | 134 |
| C∧D | 9/11 | 9 | 0 | 3 | 75,0% | 0/1 | 10,00 | 8 | 120 |

### w12 (56.93 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 4/4 | 4 | 7 | 127 | 2,9% | 4/4 | 0,00 | 0 | 1158 |
| A | 4/4 | 4 | 0 | 12 | 25,0% | 4/4 | 0,00 | 0 | 171 |
| C | 4/4 | 4 | 7 | 111 | 3,3% | 4/4 | 0,00 | 0 | 933 |
| D | 4/4 | 4 | 0 | 5 | 44,4% | 4/4 | 0,00 | 0 | 144 |
| C∧D | 4/4 | 4 | 0 | 3 | 57,1% | 4/4 | 0,00 | 0 | 124 |

## Calibração fora da dobra (referência) — Sessão contínua

### Total (174.20 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 9/44 | 9 | 24 | 172 | 4,4% | 5/5 | 0,00 | 4 | 4547 |
| A | 5/44 | 5 | 0 | 19 | 20,8% | 5/5 | 0,00 | 0 | 307 |
| C | 6/44 | 6 | 16 | 128 | 4,0% | 3/3 | 0,00 | 3 | 2877 |
| D | 9/44 | 9 | 0 | 11 | 45,0% | 5/5 | 0,00 | 4 | 696 |
| C∧D | 6/44 | 6 | 0 | 9 | 40,0% | 3/3 | 0,00 | 3 | 533 |

### w05 (34.06 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 1/9 | 1 | 4 | 28 | 3,0% | 0/0 | n/d | 1 | 1059 |
| A | 0/9 | 0 | 0 | 2 | 0,0% | 0/0 | n/d | 0 | 43 |
| C | 0/9 | 0 | 3 | 21 | 0,0% | 0/0 | n/d | 0 | 773 |
| D | 1/9 | 1 | 0 | 0 | 100,0% | 0/0 | n/d | 1 | 34 |
| C∧D | 0/9 | 0 | 0 | 0 | n/d | 0/0 | n/d | 0 | 0 |

### w11 (37.53 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 2/9 | 2 | 3 | 40 | 4,4% | 2/2 | 0,00 | 0 | 1058 |
| A | 2/9 | 2 | 0 | 5 | 28,6% | 2/2 | 0,00 | 0 | 109 |
| C | 0/9 | 0 | 3 | 33 | 0,0% | 0/0 | n/d | 0 | 742 |
| D | 2/9 | 2 | 0 | 4 | 33,3% | 2/2 | 0,00 | 0 | 231 |
| C∧D | 0/9 | 0 | 0 | 4 | 0,0% | 0/0 | n/d | 0 | 151 |

### w14 (28.06 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 0/9 | 0 | 1 | 30 | 0,0% | 0/0 | n/d | 0 | 747 |
| A | 0/9 | 0 | 0 | 6 | 0,0% | 0/0 | n/d | 0 | 56 |
| C | 0/9 | 0 | 1 | 20 | 0,0% | 0/0 | n/d | 0 | 304 |
| D | 0/9 | 0 | 0 | 3 | 0,0% | 0/0 | n/d | 0 | 114 |
| C∧D | 0/9 | 0 | 0 | 1 | 0,0% | 0/0 | n/d | 0 | 65 |

### w16 (45.36 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 5/10 | 5 | 10 | 44 | 8,5% | 2/2 | 0,00 | 3 | 1059 |
| A | 2/10 | 2 | 0 | 4 | 33,3% | 2/2 | 0,00 | 0 | 73 |
| C | 5/10 | 5 | 7 | 35 | 10,6% | 2/2 | 0,00 | 3 | 744 |
| D | 5/10 | 5 | 0 | 2 | 71,4% | 2/2 | 0,00 | 3 | 189 |
| C∧D | 5/10 | 5 | 0 | 2 | 71,4% | 2/2 | 0,00 | 3 | 189 |

### w19 (29.20 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 1/7 | 1 | 6 | 30 | 2,7% | 1/1 | 0,00 | 0 | 624 |
| A | 1/7 | 1 | 0 | 2 | 33,3% | 1/1 | 0,00 | 0 | 26 |
| C | 1/7 | 1 | 2 | 19 | 4,5% | 1/1 | 0,00 | 0 | 314 |
| D | 1/7 | 1 | 0 | 2 | 33,3% | 1/1 | 0,00 | 0 | 128 |
| C∧D | 1/7 | 1 | 0 | 2 | 33,3% | 1/1 | 0,00 | 0 | 128 |

## Calibração fora da dobra (referência) — Segmentos integrais

### Total (174.20 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 42/44 | 40 | 61 | 283 | 10,4% | 28/34 | 0,18 | 6 | 4461 |
| A | 34/44 | 34 | 2 | 26 | 54,8% | 28/34 | 0,18 | 0 | 770 |
| C | 42/44 | 40 | 43 | 225 | 12,9% | 28/34 | 0,18 | 6 | 3724 |
| D | 38/44 | 37 | 8 | 3 | 75,5% | 28/34 | 0,18 | 3 | 755 |
| C∧D | 38/44 | 37 | 5 | 3 | 80,4% | 28/34 | 0,18 | 3 | 709 |

### w05 (34.06 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 9/9 | 9 | 12 | 52 | 12,3% | 7/7 | 0,00 | 2 | 1025 |
| A | 7/9 | 7 | 1 | 4 | 58,3% | 7/7 | 0,00 | 0 | 149 |
| C | 9/9 | 9 | 10 | 39 | 15,5% | 7/7 | 0,00 | 2 | 884 |
| D | 7/9 | 7 | 3 | 0 | 70,0% | 7/7 | 0,00 | 0 | 154 |
| C∧D | 7/9 | 7 | 1 | 0 | 87,5% | 7/7 | 0,00 | 0 | 126 |

### w11 (37.53 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 9/9 | 9 | 11 | 69 | 10,1% | 9/9 | 0,00 | 0 | 1068 |
| A | 9/9 | 9 | 0 | 7 | 56,2% | 9/9 | 0,00 | 0 | 203 |
| C | 9/9 | 9 | 8 | 54 | 12,7% | 9/9 | 0,00 | 0 | 879 |
| D | 9/9 | 9 | 0 | 0 | 100,0% | 9/9 | 0,00 | 0 | 158 |
| C∧D | 9/9 | 9 | 0 | 0 | 100,0% | 9/9 | 0,00 | 0 | 158 |

### w14 (28.06 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 9/9 | 9 | 14 | 48 | 12,7% | 7/8 | 0,12 | 1 | 752 |
| A | 8/9 | 8 | 0 | 5 | 61,5% | 7/8 | 0,12 | 0 | 138 |
| C | 9/9 | 9 | 6 | 44 | 15,3% | 7/8 | 0,12 | 1 | 594 |
| D | 9/9 | 9 | 3 | 0 | 75,0% | 7/8 | 0,12 | 1 | 179 |
| C∧D | 9/9 | 9 | 2 | 0 | 81,8% | 7/8 | 0,12 | 1 | 161 |

### w16 (45.36 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 8/10 | 6 | 13 | 74 | 6,3% | 3/6 | 0,50 | 0 | 1021 |
| A | 6/10 | 6 | 1 | 8 | 40,0% | 3/6 | 0,50 | 0 | 208 |
| C | 8/10 | 6 | 9 | 59 | 7,9% | 3/6 | 0,50 | 0 | 843 |
| D | 7/10 | 6 | 0 | 3 | 60,0% | 3/6 | 0,50 | 0 | 147 |
| C∧D | 7/10 | 6 | 0 | 3 | 60,0% | 3/6 | 0,50 | 0 | 147 |

### w19 (29.20 min de vídeo)

| Filtro | Reais mantidas | Exercício certo | Outras | Intervalos | Precisão | Exatas / numéricas | Erro médio | n/d | Janelas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| F0 | 7/7 | 7 | 11 | 40 | 12,1% | 2/4 | 0,50 | 3 | 595 |
| A | 4/7 | 4 | 0 | 2 | 66,7% | 2/4 | 0,50 | 0 | 72 |
| C | 7/7 | 7 | 10 | 29 | 15,2% | 2/4 | 0,50 | 3 | 524 |
| D | 6/7 | 6 | 2 | 0 | 75,0% | 2/4 | 0,50 | 2 | 117 |
| C∧D | 6/7 | 6 | 2 | 0 | 75,0% | 2/4 | 0,50 | 2 | 117 |

## Leitura e limites

A extração processou 483.593 quadros em 2 h 44 min 36 s de tempo de parede entre as duas fases
e somou 386,1 minutos entre os processos. Da abertura do primeiro vídeo ao último cache,
incluindo a calibração entre as fases, passaram 2 h 58 min.

O ensaio anterior tinha até 12 séries e 12 intervalos limitados a 20 s por treino e cinco minutos
contínuos de w17. Naquela amostra segmentada, D reteve 9/9 séries e deixou 1 das 39 falsas de F0.
Nas sessões inteiras de w17 e w12, D reteve 9/15 séries
e deixou 9 das 166 falsas de F0. Esses resultados usam amostras e modos de replay diferentes.

Os intervalos misturam repouso, caminhada e manuseio de peso. Os outros sete exercícios representam
apenas uma aproximação de movimentos desconhecidos. O replay de pose de arquivo não mede falhas de rede.
As repetições do CSV descrevem séries inteiras. Um trecho parcial pode ter a classe certa com menos ciclos.

Na extração contínua, o início do vídeo usa o mesmo detector dos recortes prévios, com o estado do tracker
mantido pelo treino inteiro. A checagem de paridade usa XY visível em comum e exclui o primeiro segundo
de aquecimento de cada controle independente. As medianas e os P95 por treino estão no JSON.

D preservou as nove séries que F0 encontrou nas sessões contínuas, todas com o exercício correto.
F0 alcançou 9 de 15 séries rotuladas e definiu o teto de retenção para todos os filtros. Nos
segmentos integrais, F0 e D chegaram a 14 de 15. A diferença de cinco séries entre os dois
replays mostra a influência da segmentação contínua sobre a retenção.

Nos vídeos de calibração, F0 alcançou 9 de 44 séries rotuladas. Em `w14`, uma candidata
de agachamento cobriu os quadros 1492 a 2626, com 511 de 1135 quadros dentro da série
rotulada. Os 45,0% de sobreposição ficaram abaixo dos 50% exigidos. O recorte da sessão
contínua incluiu movimento anterior e posterior ao rótulo.

A recomendação é manter F0 no produto por ora. D removeu 94,6% das séries falsas e
alcançou 60,0% de retenção absoluta, abaixo dos 95% exigidos para integração.

Tabelas geradas de `data/processed/exercise_gate/results.json`.

## Testes

`python -m pytest tests -q -ra` no checkout isolado obteve 616 aprovados e seis casos pulados.
O módulo Streamlit, pulado nessa execução, passou seus cinco testes no ambiente de frontend.
Cinco casos científicos condicionados a artefatos locais ficaram pulados.
