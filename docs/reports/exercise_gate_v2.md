# Gate v2 · filtro de exercício do Treino ao vivo

Na webcam do PC, a probabilidade do gate v1 oscilou durante um agachamento.
Na observação que motivou este ensaio, cerca de um quarto das janelas superou 0,5.
O gate v2 testa se mais pessoas, câmeras e vistas tornam essa decisão mais estável.

## Dados e receita

O treino usou cinco pessoas do MM-Fit e 16 do Mendeley. As positivas são agachamento,
rosca e polichinelo no MM-Fit e agachamento e rosca no Mendeley. As negativas incluem
os demais exercícios e os intervalos com movimento do MM-Fit.

| Parte | Fonte | Positivas | Negativas | Total |
|---|---|---:|---:|---:|
| Treino | mmfit | 675 | 3979 | 4654 |
| Treino | mendeley | 5027 | 9050 | 14077 |
| Validação | Mendeley | 986 | 1901 | 2887 |
| Teste | Mendeley | 869 | 1562 | 2431 |
| Validação | MM-Fit contínuo F0 | 181 | 1782 | 1963 |

A contagem MM-Fit de validação usa janelas elegíveis das candidatas F0. Uma janela recebe o
rótulo do produto quando pelo menos metade dela coincide com uma série desse exercício.
As tabelas do replay usam séries como unidade de avaliação.

O StandardScaler e a regressão logística receberam peso n/(2 × n_fonte) por janela.
Esse peso dá a cada fonte metade da massa antes do balanceamento de classes na regressão.
Para o filtro final, τ de v2 = 0,512821. A escolha usou cinco dobras, cada uma com
quatro treinos do MM-Fit e todo o Mendeley de treino. A retenção mínima de 95% usa as
séries já alcançadas pelo replay F0 da calibração, segundo o critério (i).

### Paridade com a Etapa 2

| Parte | Janelas em comum | Atributos | Diferença máxima |
|---|---:|---:|---:|
| Treino | 5027 | 36 | 0 |
| Validação | 986 | 36 | 0 |
| Teste | 869 | 36 | 0 |

As janelas comuns são de agachamento e rosca, os exercícios Mendeley usados na Etapa 2.
O Mendeley é de 15 FPS. A mesma grade do produto interpola poses para 30 Hz.
O recorte remove 0,5 s de cada borda. O passo é de 0,5 s no treino e na validação
e de 1 s no teste, sem sobreposição, como na Etapa 2.

## Resultado principal · Mendeley

| Parte / gate | Pos. / neg. | AUC | Acerto a 0,5 | VN / FP / FN / VP | Mediana p+ | P10 p+ | p+ < 0,30 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Validação v1 | 986 / 1901 | 0,914 | 85,7% | 1741 / 160 / 254 / 732 | 0,804 | 0,147 | 16,4% |
| Validação v2 | 986 / 1901 | 0,983 | 94,3% | 1823 / 78 / 88 / 898 | 0,945 | 0,517 | 4,0% |
| Teste v1 | 869 / 1562 | 0,881 | 80,3% | 1237 / 325 / 153 / 716 | 0,908 | 0,267 | 10,9% |
| Teste v2 | 869 / 1562 | 0,929 | 86,5% | 1355 / 207 / 121 / 748 | 0,968 | 0,381 | 7,2% |

## Por vista e exercício

Cada exercício isolado tem um único rótulo binário. Nesses recortes a AUC aparece como n/d.

### Validação · Vista

| Recorte / gate | Pos. / neg. | AUC | Acerto | VN / FP / FN / VP | Mediana p+ | P10 p+ | p+ < 0,30 |
|---|---:|---:|---:|---:|---:|---:|---:|
| front v1 | 678 / 1231 | 0,937 | 87,2% | 1124 / 107 / 138 / 540 | 0,804 | 0,318 | 8,8% |
| side v1 | 0 / 0 | n/d | n/d | 0 / 0 / 0 / 0 | n/d | n/d | n/d |
| diagonal v1 | 308 / 670 | 0,892 | 82,7% | 617 / 53 / 116 / 192 | 0,806 | 0,022 | 33,1% |
| front v2 | 678 / 1231 | 0,984 | 94,5% | 1201 / 30 / 75 / 603 | 0,911 | 0,460 | 5,0% |
| side v2 | 0 / 0 | n/d | n/d | 0 / 0 / 0 / 0 | n/d | n/d | n/d |
| diagonal v2 | 308 / 670 | 0,985 | 93,8% | 622 / 48 / 13 / 295 | 0,985 | 0,709 | 1,6% |

### Validação · Exercício

| Recorte / gate | Pos. / neg. | AUC | Acerto | VN / FP / FN / VP | Mediana p+ | P10 p+ | p+ < 0,30 |
|---|---:|---:|---:|---:|---:|---:|---:|
| abs v1 | 0 / 365 | n/d | 83,3% | 304 / 61 / 0 / 0 | n/d | n/d | n/d |
| back v1 | 0 / 472 | n/d | 80,3% | 379 / 93 / 0 / 0 | n/d | n/d | n/d |
| bicep_curl v1 | 401 / 0 | n/d | 76,8% | 0 / 0 / 93 / 308 | 0,705 | 0,329 | 8,0% |
| push_up v1 | 0 / 0 | n/d | n/d | 0 / 0 / 0 / 0 | n/d | n/d | n/d |
| shoulder v1 | 0 / 579 | n/d | 99,0% | 573 / 6 / 0 / 0 | n/d | n/d | n/d |
| squat v1 | 585 / 0 | n/d | 72,5% | 0 / 0 / 161 / 424 | 0,962 | 0,056 | 22,2% |
| tricep v1 | 0 / 485 | n/d | 100,0% | 485 / 0 / 0 / 0 | n/d | n/d | n/d |
| abs v2 | 0 / 365 | n/d | 91,2% | 333 / 32 / 0 / 0 | n/d | n/d | n/d |
| back v2 | 0 / 472 | n/d | 91,9% | 434 / 38 / 0 / 0 | n/d | n/d | n/d |
| bicep_curl v2 | 401 / 0 | n/d | 81,5% | 0 / 0 / 74 / 327 | 0,761 | 0,320 | 8,0% |
| push_up v2 | 0 / 0 | n/d | n/d | 0 / 0 / 0 / 0 | n/d | n/d | n/d |
| shoulder v2 | 0 / 579 | n/d | 98,6% | 571 / 8 / 0 / 0 | n/d | n/d | n/d |
| squat v2 | 585 / 0 | n/d | 97,6% | 0 / 0 / 14 / 571 | 0,998 | 0,850 | 1,2% |
| tricep v2 | 0 / 485 | n/d | 100,0% | 485 / 0 / 0 / 0 | n/d | n/d | n/d |

### Teste · Vista

| Recorte / gate | Pos. / neg. | AUC | Acerto | VN / FP / FN / VP | Mediana p+ | P10 p+ | p+ < 0,30 |
|---|---:|---:|---:|---:|---:|---:|---:|
| front v1 | 641 / 1120 | 0,887 | 81,3% | 891 / 229 / 101 / 540 | 0,901 | 0,357 | 9,0% |
| side v1 | 0 / 0 | n/d | n/d | 0 / 0 / 0 / 0 | n/d | n/d | n/d |
| diagonal v1 | 228 / 442 | 0,865 | 77,9% | 346 / 96 / 52 / 176 | 0,919 | 0,160 | 16,2% |
| front v2 | 641 / 1120 | 0,923 | 86,7% | 968 / 152 / 83 / 558 | 0,963 | 0,369 | 7,5% |
| side v2 | 0 / 0 | n/d | n/d | 0 / 0 / 0 / 0 | n/d | n/d | n/d |
| diagonal v2 | 228 / 442 | 0,942 | 86,1% | 387 / 55 / 38 / 190 | 0,985 | 0,417 | 6,6% |

### Teste · Exercício

| Recorte / gate | Pos. / neg. | AUC | Acerto | VN / FP / FN / VP | Mediana p+ | P10 p+ | p+ < 0,30 |
|---|---:|---:|---:|---:|---:|---:|---:|
| abs v1 | 0 / 429 | n/d | 67,6% | 290 / 139 / 0 / 0 | n/d | n/d | n/d |
| back v1 | 0 / 435 | n/d | 60,5% | 263 / 172 / 0 / 0 | n/d | n/d | n/d |
| bicep_curl v1 | 356 / 0 | n/d | 78,1% | 0 / 0 / 78 / 278 | 0,768 | 0,262 | 11,2% |
| push_up v1 | 0 / 0 | n/d | n/d | 0 / 0 / 0 / 0 | n/d | n/d | n/d |
| shoulder v1 | 0 / 524 | n/d | 97,5% | 511 / 13 / 0 / 0 | n/d | n/d | n/d |
| squat v1 | 513 / 0 | n/d | 85,4% | 0 / 0 / 75 / 438 | 0,996 | 0,272 | 10,7% |
| tricep v1 | 0 / 174 | n/d | 99,4% | 173 / 1 / 0 / 0 | n/d | n/d | n/d |
| abs v2 | 0 / 429 | n/d | 85,8% | 368 / 61 / 0 / 0 | n/d | n/d | n/d |
| back v2 | 0 / 435 | n/d | 68,0% | 296 / 139 / 0 / 0 | n/d | n/d | n/d |
| bicep_curl v2 | 356 / 0 | n/d | 76,7% | 0 / 0 / 83 / 273 | 0,816 | 0,295 | 10,7% |
| push_up v2 | 0 / 0 | n/d | n/d | 0 / 0 / 0 / 0 | n/d | n/d | n/d |
| shoulder v2 | 0 / 524 | n/d | 98,9% | 518 / 6 / 0 / 0 | n/d | n/d | n/d |
| squat v2 | 513 / 0 | n/d | 92,6% | 0 / 0 / 38 / 475 | 1,000 | 0,686 | 4,9% |
| tricep v2 | 0 / 174 | n/d | 99,4% | 173 / 1 / 0 / 0 | n/d | n/d | n/d |

## Filtro D por vídeo inteiro

D aplica τ à fração de janelas classificadas como positivas. Um vídeo
sem janela válida fica barrado. As contagens dessa situação aparecem separadas.

| Parte / gate | τ | Positivos aceitos / total | Positivos sem janela | Negativos barrados / total | Negativos sem janela |
|---|---:|---:|---:|---:|---:|
| Validação v1 | 0,512821 | 20/36 | 14 | 91/94 | 43 |
| Validação v2 | 0,512821 | 22/36 | 14 | 91/94 | 43 |
| Teste v1 | 0,512821 | 34/72 | 34 | 165/180 | 104 |
| Teste v2 | 0,512821 | 36/72 | 34 | 171/180 | 104 |

Entre vídeos com pelo menos uma janela válida no teste, v2 aceitou 36/38 positivos e
barrou 67/76 negativos. V1 aceitou 34/38 e barrou 61/76.

## Sessões contínuas MM-Fit

Os dois gates foram medidos na LiveSession de 5e93c14. Ela usa margem para formar a
janela e mantém a evidência anterior quando uma janela é inválida. A comparação histórica
vem do ensaio offline do segmentador v1 e usa a política anterior de janelas.
O atraso é assinado em tempo de vídeo até confirmar o estado exercício.

O critério (i) exige metade da candidata dentro do rótulo. O (ii) exige metade do
rótulo coberta. Os dois fazem casamento um a um. Juntadas cobrem metade de dois rótulos.

### w17 + w12

| Gate | Método | Corretas (i) | Corretas (ii) | Falsas (i)/(ii) | Juntadas | Atraso med./P90 (ii, s) |
|---|---|---:|---:|---:|---:|---:|
| v1 | F0 | 9/15 | 10/15 | 166 / 162 | 0 | -1,97 / 0,62 |
| v1 | D | 9/15 | 9/15 | 9 / 7 | 0 | -1,87 / 0,67 |
| v1 | S | 15/15 | 15/15 | 10 / 10 | 0 | 0,80 / 3,73 |
| v1 | S+D | 15/15 | 15/15 | 6 / 6 | 0 | 0,80 / 3,73 |
| v2 | F0 | 9/15 | 10/15 | 166 / 162 | 0 | -1,97 / 0,62 |
| v2 | D | 9/15 | 9/15 | 10 / 9 | 0 | -1,45 / 0,67 |
| v2 | S | 15/15 | 15/15 | 9 / 9 | 0 | 0,80 / 3,23 |
| v2 | S+D | 15/15 | 15/15 | 7 / 7 | 0 | 0,80 / 3,23 |
| v1 histórico | F0 | 9/15 | 10/15 | 166 / 162 | 0 | -1,97 / 0,62 |
| v1 histórico | D | 9/15 | 9/15 | 9 / 7 | 0 | -1,87 / 0,67 |
| v1 histórico | S | 12/15 | 12/15 | 7 / 7 | 0 | 0,73 / 1,50 |
| v1 histórico | S+D | 12/15 | 12/15 | 5 / 5 | 0 | 0,73 / 1,50 |

### w17

| Gate | Método | Corretas (i) | Corretas (ii) | Falsas (i)/(ii) | Juntadas | Atraso med./P90 (ii, s) |
|---|---|---:|---:|---:|---:|---:|
| v1 | F0 | 6/11 | 7/11 | 51 / 48 | 0 | -1,97 / -0,50 |
| v1 | D | 6/11 | 6/11 | 4 / 2 | 0 | -1,92 / -0,38 |
| v1 | S | 11/11 | 11/11 | 3 / 3 | 0 | 0,73 / 4,67 |
| v1 | S+D | 11/11 | 11/11 | 1 / 1 | 0 | 0,73 / 4,67 |
| v2 | F0 | 6/11 | 7/11 | 51 / 48 | 0 | -1,97 / -0,50 |
| v2 | D | 6/11 | 6/11 | 3 / 2 | 0 | -1,87 / -0,27 |
| v2 | S | 11/11 | 11/11 | 3 / 3 | 0 | 0,73 / 4,17 |
| v2 | S+D | 11/11 | 11/11 | 1 / 1 | 0 | 0,73 / 4,17 |

### w12

| Gate | Método | Corretas (i) | Corretas (ii) | Falsas (i)/(ii) | Juntadas | Atraso med./P90 (ii, s) |
|---|---|---:|---:|---:|---:|---:|
| v1 | F0 | 3/4 | 3/4 | 115 / 114 | 0 | -2,17 / 0,69 |
| v1 | D | 3/4 | 3/4 | 5 / 5 | 0 | 0,67 / 0,69 |
| v1 | S | 4/4 | 4/4 | 7 / 7 | 0 | 1,27 / 2,04 |
| v1 | S+D | 4/4 | 4/4 | 5 / 5 | 0 | 1,27 / 2,04 |
| v2 | F0 | 3/4 | 3/4 | 115 / 114 | 0 | -2,17 / 0,69 |
| v2 | D | 3/4 | 3/4 | 7 / 7 | 0 | 0,67 / 0,69 |
| v2 | S | 4/4 | 4/4 | 6 / 6 | 0 | 1,27 / 1,69 |
| v2 | S+D | 4/4 | 4/4 | 6 / 6 | 0 | 1,27 / 1,69 |

## Incerteza no Mendeley de teste

Bootstrap pareado por pessoa com 10000 sorteios válidos de 10000 e semente 0.

| Diferença v2 − v1 | Estimativa | IC95% | Cruza zero |
|---|---:|---:|---|
| AUC | 0,048 | [0,020, 0,092] | não |
| Fração p+ < 0,30 | -0,037 | [-0,079, -0,007] | não |

## Decisão e limites

**Recomendo testar o gate v2 na webcam do Rafael.** Os quatro limites do protocolo foram atendidos.
S+D com v2 teve 15 corretas e 7 falsas pelo critério (ii).
O corte de aceitação exigia pelo menos 12 corretas e até 10 falsas no MM-Fit, além de queda
na fração p+ < 0,30 e AUC preservada no teste do Mendeley.

Na sessão atual, os dois gates empataram em 15/15 séries corretas. S+D com v1 teve seis falsas,
e S+D com v2 teve sete. O ensaio histórico de 12/15 usava a política anterior de janelas.

O Mendeley tem seis pessoas no teste. Dos 84 vídeos de cada vista, 66 frontais, 48 diagonais
e zero laterais tiveram janela válida. A vista lateral ficou sem estimativa de desempenho.
O conjunto avalia outros exercícios como negativos. Caminhar e pegar peso ficam fora dos
rótulos do Mendeley. O passo final é uma medição com a webcam do Rafael.

Congelamento em 728,3 s, validação em 367,9 s e teste em 36,3 s.
O log de validação mostrou tempos inválidos por treino por reutilizar a variável do cronômetro.
Os tempos de parede de cada fase foram medidos separadamente e são os registrados acima.
Manifesto local `7d13729ebb15b34130e41a9b5f7d5f85ae8f7f6c`. Números derivados de `data/processed/exercise_gate/gate_v2/results.json`.

Emenda de avaliação `2329ab425ffa1838e893b0aed0e145cc89d564d4` registrada antes de abrir o teste.
A primeira validação parou em uma vista vazia ao montar a matriz de confusão.
A correção representa recortes vazios com contagens zero e taxas n/d.

## Resultado na webcam do PC (30/11, depois do congelamento)

O gate v2 com o segmentador (S+D) piorou o ao vivo em relação à regra de movimento:

- **Rosca:** a série abriu cerca de 1,5 s depois do início do movimento (a média suavizada só
  passou de 0,80 no terceiro passo) e foram contadas 9 repetições.
- **Agachamento:** as janelas de 1 s ficaram inválidas por vários segundos seguidos (pontos do
  corpo faltando na webcam). Janela inválida não muda a média, que ficou perto de 0, e a série
  não abriu. A regra de movimento abre a série pelo movimento e não depende da janela válida.

Decisão: o ao vivo continua com a regra de movimento como padrão. O gate v2 fica disponível com
`LIVE_GATE=1 LIVE_SEGMENTER=1 LIVE_GATE_MODEL=models/exercise_gate_v2/gate_v2.joblib`.
O ganho medido no Mendeley não se transferiu para a webcam. Um próximo gate precisa de
gravações de webcam e de uma forma de decidir com janelas parcialmente válidas.

## Verificação

Suíte Python na worktree experimental com 691 aprovados e 9 pulados em 87,44 s.
Os 6 testes CNN passaram no ambiente CPU de Torch e os 5 Streamlit passaram no
ambiente de frontend. Cinco casos dependentes de artefatos científicos locais ficaram pulados.
