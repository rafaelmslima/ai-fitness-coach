# Etapa 5.3.1 — uma rodada de refinamento, com v1 preservada

As nove referências fornecidas pelo usuário foram registradas no [manifesto humano v1](manifests/counting_human_reference_v1.json), com confirmação explícita de ciclos completos e rosca alternada nos três exemplos. Em w16-row031, são **quatro polichinelos no total**. Nas roscas, são **1+1, 1+1 e 2+2 por braço**, consolidando 2, 2 e 4 movimentos alternados; o início de outro movimento esquerdo em w05-row022 não foi incluído.

O [recibo de origem](reports/stage5_3_1_reference_receipt_v1.json) vincula o manifesto ao texto original, às respostas de confirmação, aos frames e aos hashes dos nove recortes. O instante de registro não representa um horário de visualização inventado: `actual_viewing_time` continua `null`.

## Escopo, congelamento e limites

Foi pré-declarado **um único candidato**, sem grid search ou sucessivas tentativas para obter nove resultados iguais. A análise e escolha das regras usaram sinais e distribuições de treino, pessoas **0, 1, 2, 5 e 8**. As seis referências de treino pertencem a w05/pessoa 2 e w16/pessoa 5. As três de comparação são w12/pessoa 3 e w17/pessoa 6.

Os resultados de validação já tinham sido vistos no feedback; **não constituem teste cego**. A política foi congelada antes de calcular previsões da v2. O programa registra o término da análise de treino antes de carregar a comparação na validação. As features/poses dos participantes **4, 7 e 9 não foram carregadas para este refinamento**. Leitura de hashes históricos para preservação não é uso desses arrays para selecionar regras.

`data/processed/counting/stage5_3_1/v2/policy_frozen.json` contém o candidato, justificativas, IDs permitidos e hashes do código, referências e v1. A rotina recusa uma nova comparação no mesmo destino já concluído. Não houve modificação de parâmetros depois de observar os resultados da validação nesta etapa.

A v2 está disponível para **integração técnica preliminar** com RA-05, mas não obteve aceite de precisão para produto: ainda há cinco contagens divergentes entre as nove referências. Nenhuma métrica abaixo é uma avaliação externa independente.

## Comparação com as referências

`—` significa inconclusivo, nunca zero. O erro absoluto só existe quando há saída numérica.

| Recorte | Grupo | Humano | v1 | Erro v1 | v2 | Erro v2 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| w05-row001 — squat | Treino | 3 | 1 | 2 | 2 | 1 |
| w05-row022 — curl alternada | Treino | 2 | — | — | 2 | 0 |
| w05-row028 — jack | Treino | 5 | 3 | 2 | 4 | 1 |
| w16-row001 — squat | Treino | 2 | 1 | 1 | 2 | 0 |
| w16-row024 — curl alternada | Treino | 2 | — | — | 2 | 0 |
| w16-row031 — jack | Treino | 4 | 3 | 1 | 3 | 1 |
| w12-row001 — squat | Validação observada | 2 | 0 | 2 | 2 | 0 |
| w12-row022 — curl alternada | Validação observada | 4 | — | — | 3 | 1 |
| w17-row033 — jack | Validação observada | 4 | 3 | 1 | 3 | 1 |

| Grupo / versão | Saídas numéricas | Inconclusivos | Cobertura numérica | MAE nas numéricas | Exatas nas numéricas |
| --- | ---: | ---: | ---: | ---: | ---: |
| Treino v1 | 4/6 | 2 | 66,67% | 1,50 | 0% |
| Treino v2 | 6/6 | 0 | 100% | 0,50 | 50% |
| Validação observada v1 | 2/3 | 1 | 66,67% | 1,50 | 0% |
| Validação observada v2 | 3/3 | 0 | 100% | 0,67 | 33,33% |
| Nove, descritivo v1 | 6/9 | 3 | 66,67% | 1,50 | 0% |
| Nove, descritivo v2 | 9/9 | 0 | 100% | 0,56 | 44,44% |

A v1 não tratava rosca alternada, portanto suas três abstenções não viram erros numéricos de zero. O MAE condicionado a saídas numéricas usa denominadores diferentes entre versões. Para comparação nos **mesmos seis recortes numéricos em ambas**, o MAE passa de **1,50 para 0,67**, e contagens exatas de 0/6 para 2/6. A cobertura e o percentual exato sobre todas as referências também ficam explícitos no JSON, evitando esconder abstenções.

As 57 sequências disponíveis de treino/validação foram reutilizadas após o congelamento. Sem referência humana para as demais, sua disponibilidade é apenas operacional: v1 teve 33 resultados numéricos/24 inconclusivos; v2 teve 44/13. Separadamente, treino passa de 24/43 para 38/43 saídas numéricas, enquanto **a validação inteira passa de 9/14 para 6/14**. A amplitude mínima e a necessidade de fases observáveis tornam alguns casos mais conservadores. Essa redução de cobertura fora dos nove rotulados é uma limitação real, não deve ser ocultada pelo ganho nos exemplos revisados.

## Causas investigadas individualmente

Nos nove recortes, as features necessárias da v2 estavam válidas e não houve reset por lacuna. Portanto, **mascaramento não explica essas diferenças específicas**; ele continua importante nos outros exemplos. As máscaras originais não foram alteradas.

| Recorte | Evidência e limitação |
| --- | --- |
| w05-row001 | A v1 demorava a armar a base porque o recorte começa abaixo do ângulo superior absoluto. A v2 reconhece dois ciclos pela fase relativa. O final do sinal está em nova flexão, sem retorno observado: humano 3 versus v2 2 permanece registrado. |
| w16-row001 | Há forte assimetria projetada: um joelho flexiona menos que o outro e o extremo inferior é breve. A regra absoluta bilateral e o dwell da v1 perdiam uma excursão. A normalização por lado e a confirmação curta recuperam dois eventos. |
| w12-row001 | A amplitude é observável, mas não cruzava simultaneamente o alvo absoluto da v1. A v2 adapta a escala do trecho e encontra dois ciclos. A regra não foi alterada após essa comparação na validação. |
| w05-row028 | A exigência simultânea de ombros baixos e tornozelos fechados perdia fases curtas/defasadas. A ativação combinada recupera quatro eventos; o sinal final ainda está em retorno, preservando erro de um contra a referência cinco. |
| w16-row031 | O sinal final é fase aberta e não confirma o fechamento subsequente. São três eventos completos pela FSM contra referência quatro. Não inventamos um fechamento fora do vídeo. |
| w17-row033 | A série de atributos começa na fase aberta; o retorno inicial não tem base anterior observada. A FSM arma no primeiro fechamento e conclui três ciclos posteriores; a referência quatro é preservada. |
| w05-row022 / w16-row024 | Os braços têm flexões em momentos diferentes: a máquina bilateral única não poderia concluir o alvo conjunto. A v2 registra uma extensão→flexão→extensão por braço e dois eventos alternados no total. |
| w12-row022 | A v2 registra esquerda 2 e direita 1. O ângulo direito começa já flexionado, e seu retorno inicial não tem extensão anterior observada dentro do recorte. A referência humana 2+2 permanece intacta, com erro total de um. |

Essas descrições são interpretações dos **sinais estimados**, não prova de que a referência humana esteja errada ou de que a pose seja numericamente verdadeira. Existem divergências entre fase nas bordas, landmarks e totais relatados. Caso sejam investigadas depois, o material adequado é a anotação dos instantes de início/extremo/retorno nos vídeos exatos, sem alterar o gabarito nem alargar o recorte silenciosamente. A rodada atual termina com essas diferenças expostas.

## Algoritmo refinado e amplitude adaptativa

A máquina `CycleMachine` da v1 é reutilizada, sem modificar seu código. Mantemos base → saída → alvo → retorno → base, com duração mínima, intervalo entre eventos e timeout. A v1 inteira permanece disponível em `counter.py` e nas saídas `stage5_3/v1/`.

A v2 divide a sequência em trechos contínuos observáveis. Em cada trecho, suaviza com mediana causal curta e calcula os percentis **10 e 90 por canal**, usando somente valores válidos. Normaliza a ativação derivada entre esses extremos, preservando integralmente os valores brutos. A amplitude precisa superar um mínimo físico de imagem antes da normalização: 25° para joelhos, 35° para cotovelos e ombros, e 0,35 comprimentos de tronco para tornozelos. Assim, ruído pequeno não é amplificado arbitrariamente para [0,1].

Cada lado tem sua própria escala, reduzindo a dependência de simetria anatômica/projeção. A média das ativações dos dois joelhos define a fase do agachamento. Nos polichinelos, ambos os ombros e a abertura dos tornozelos precisam apresentar amplitude suficiente; a ativação combinada é invertida para que a base fechada seja alta. Um movimento só dos braços, sem amplitude das pernas, não vira polichinelo.

Histerese relativa: base ≥0,7 e alvo ≤0,3. Mediana causal: 0,034 s; confirmação mínima: 0,02 s, aproximadamente duas observações a 30 FPS. Ciclo e intervalo mínimo: 0,35 s. Permanecem gap máximo de 0,2 s, timeout ativo de 8 s e observação contínua mínima de 0,5 s. São heurísticas preliminares pré-declaradas, não limiares clínicos ou universais.

Picos e vales da ativação são registrados como **candidatos diagnósticos**. Não substituem a FSM nem contam extremos isolados. Não são criados picos virtuais antes do início ou depois do fim, e a FSM não completa ciclos só para reproduzir a referência. Um sinal parado suficientemente observável na posição base pode retornar zero ciclos pelas regras; sinal sem amplitude suficiente fora dessa base ou com falha de observação permanece inconclusivo.

**Limitação temporal importante:** a mediana é causal, mas os quantis usam o trecho contínuo completo. Portanto, a v2 é um contador **batch para vídeo já recebido**, não um contador de streaming estritamente causal. Essa adaptação usa somente o sinal de entrada, não os totais humanos, participantes ou estatísticas do teste. Não altera as features usadas pelo Random Forest: é uma representação interna do contador.

## Duas máquinas para rosca e consolidação

Cada braço tem sua própria escala, máscara e FSM. O resultado preserva `per_arm.left` e `per_arm.right`, com contagens, eventos e causas de abstenção. No modo automático:

1. Eventos de braços opostos com alvos separados por até 0,2 s e intervalos ativos sobrepostos são pareados um a um.
2. Se todos são pareados, a modalidade é bilateral e cada par conta **uma** repetição, não duas.
3. Se não há pares e os eventos dos braços se alternam, a modalidade é alternada e cada ciclo de braço conta um movimento.
4. Se apenas um braço tem ciclos completos e o outro permanece suficientemente observado, a modalidade pode ser unilateral.
5. Combinações de pares e eventos soltos: se os soltos forem no máximo um terço dos pares (`max_unpaired_per_pair`, padrão 1/3), a modalidade é `bilateral_partial` e só os pares contam. Cada evento solto gera o aviso `[UNPAIRED_NOT_COUNTED]` com o braço, o intervalo no vídeo e o braço que não completou o movimento. Com mais soltos, ou com `curl_mode='alternating'`, o total continua `None`.
6. Pareamento ambíguo ou braço inconclusivo produzem total `None`, preservando os detalhes por braço.

A regra 5 foi adotada em 28/11/2026 a partir de um vídeo próprio de celular: três roscas com os dois braços sincronizados e uma quarta só com o braço esquerdo, no fim. Antes o total era `None`, descartando as três repetições confirmadas; agora é 3, com o aviso indicando o movimento não contado. Os pares são um mínimo seguro: se a quarta repetição foi real e o braço direito não foi detectado, a contagem fica uma abaixo, e o aviso explica a diferença. Essa mudança ainda não foi reavaliada nas nove referências humanas; o caso 1 par + 1 solto continua abstendo.

Há também modos explícitos `left`, `right`, `bilateral` e `alternating`. Um modo exigido incompatível com os eventos não é renomeado silenciosamente. A tolerância de sincronização é uma heurística de desenvolvimento: a lógica bilateral foi testada com sinais controlados, mas não possui avaliação quantitativa independente em vídeos próprios.

Nos três recortes humanos, a modalidade inferida foi alternada. Resultados por braço:

| Recorte | Humano E/D | v2 E/D | Total humano/v2 |
| --- | --- | --- | --- |
| w05-row022 | 1 / 1 | 1 / 1 | 2 / 2 |
| w16-row024 | 1 / 1 | 1 / 1 | 2 / 2 |
| w12-row022 | 2 / 2 | 2 / 1 | 4 / 3 |

## Qualidade e preservação

NaN e máscaras falsas continuam invalidando o canal; não existe preenchimento com zero. Lacunas de frame/tempo e pares XY rejeitados quebram os trechos e reiniciam a FSM. Nunca se compartilha um extremo através de uma lacuna. Eventos observados em partes válidas ficam no diagnóstico, sem substituir um total inconclusivo por uma contagem supostamente completa.

Os gráficos têm sinais brutos, ativação adaptativa, histerese, estados/eventos por braço, contagem acumulada, referência humana e regiões de reset. Estão na [comparação HTML](../data/processed/counting/stage5_3_1/v2/review.html). As fontes de vídeo sobreposto foram apenas referenciadas; não houve nova execução de MediaPipe ou edição dos originais.

Arquivos novos principais:

- `src/counting/counter_v2.py`: configuração e contador refinado, API compatível em espírito com a v1, acrescida de modalidade e resultados por braço.
- `src/counting/refinement.py`: carregamento separado por grupo, métricas com cobertura e execução de um candidato.
- `src/counting/refinement_report.py`: comparação HTML e materiais de diagnóstico.
- `scripts/refine_counter.py`: executa a comparação pré-declarada uma vez; recusa sobrescrever rodada concluída.
- `tests/test_counting_v2.py`: lógica adaptativa, simetria, alternância, pareamento, lacunas, bordas e denominadores das métricas.
- `docs/manifests/counting_human_reference_v1.json` e recibo em `docs/reports/`: referências confirmadas e proveniência.
- `data/processed/counting/stage5_3_1/v2/`: política, resultados de treino/validação, comparação, diagnóstico individual, gráficos e integridade.

As implementações e resultados da v1, o RF, seu esquema, o experimento congelado e as máscaras anteriores não foram alterados. Não houve download, instalação, retreinamento, Activity Detector, frontend ou FastAPI.

## Integração explícita com RA-05

```python
from src.counting.counter import temporal_feature_mask
from src.counting.counter_v2 import count_repetitions_v2, AdaptiveConfig
from src.features.extraction import FEATURE_NAMES

# analysis é a saída de classify_video; só prosseguir com classe conclusiva.
a = analysis.arrays
count = count_repetitions_v2(
    analysis.result.exercise,
    a["frame_features"], a["timestamp_msec_raw"], a["frame_features_valid"],
    feature_names=FEATURE_NAMES,
    frame_index=a["frame_index"],
    temporal_valid=temporal_feature_mask(a["mask_valid_temporal_pair_xy"]),
    config=AdaptiveConfig(curl_mode="auto"),
)
# Em futura integração, preencher repetitions apenas quando count.status == "ok".
```

Essa chamada não repete a pose e não usa os 36 agregados como sinal temporal. A escolha da v2 deve ser explícita: o contador e a CLI v1 não foram substituídos silenciosamente. O resultado continua preliminar mesmo quando numérico. RA-05 deverá preservar avisos, `None` para inconclusivos e a separação entre classe prevista, modalidade e contagem. Não há reconhecimento validado de repouso nem avaliação de técnica.

## Testes e conclusão da rodada

Passaram **406 testes em 14,99 segundos**, incluindo 25 novos, e `pip check` sem conflitos. Os testes cobrem ciclos, repetição determinística, amplitude/projeção assimétrica, ruído pequeno, picos isolados, dois braços simultâneos/alternados, modalidades mistas, lacunas, máscaras, bordas, ordem das features, métricas condicionadas e carregamento somente do treino durante desenvolvimento.

A v2 melhora os exemplos fornecidos e permite prosseguir com integração técnica controlada. **44,44% de contagens exatas nos nove exemplos não é aceite de precisão para produto.** Permanecem cinco divergências e cobertura reduzida em parte da validação sem referências. A avaliação final com vídeos próprios ainda será realizada pelo fluxo React/FastAPI, como planejado. Esta etapa encerra a rodada de refinamento, sem iniciar outra sequência de ajustes ou reapresentar estes nove recortes como avaliação externa independente.
# Tolerância a observações inválidas isoladas

A máquina de estados aguarda até dois quadros inválidos consecutivos
entre observações válidas de um mesmo trecho. A pausa dura até cerca de
67 ms a 30 Hz. O contador omite esses quadros da suavização, dos quantis
e das transições. O relógio conserva os timestamps observados. Lacunas
maiores, bordas sem observação em ambos os lados e quebras reais de
tempo ou de sequência continuam interrompendo o trecho.
`max_invalid_run_frames=0` restaura o comportamento original.

| Controle | Antes | Com a regra |
|---|---:|---:|
| Nove referências humanas | 9/9 contagens numéricas, MAE 0,556 | Mesmas nove contagens e MAE |
| 57 recortes RA-17 em `strict` | 44/57 contagens numéricas | 44/57, nenhuma contagem mudou |
| Controle Android em `grid30` | Rosca, contagem indisponível, um reset | Rosca, três repetições bilaterais, uma pausa e zero resets |

O comparativo RA-17 conferiu os hashes dos MP4 `ref30` e passou as mesmas
features e máscaras aos dois contadores. Os participantes 4, 7 e 9
ficaram fora. O modo de tolerância zero reproduziu contagens, eventos,
modalidades e avisos do contador anterior nos recortes com classe.
O controle Android já foi observado e permanece separado da avaliação
externa cega. [Diagnóstico da gravação](reports/mvp_1_0_phone_smoke_v1.md)
