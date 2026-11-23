# Contagem preliminar de repetições — Etapa 5.3 / RA-04

Foi implementado um contador determinístico para ciclos completos de agachamento, rosca bíceps e polichinelo. Ele reutiliza as **nove features por frame**, timestamps e máscaras existentes. Não treina nem chama o Random Forest, não executa MediaPipe novamente, não implementa atividade/repouso, técnica, API ou interface.

**Estado da entrega:** implementação preliminar com testes lógicos e diagnóstico em dados reais. Não há contagens humanas confirmadas dos recortes exatos: **MAE e percentual de contagem exata permanecem `null`**. Os totais das séries MM-Fit nunca foram usados como gabarito de um recorte parcial. A Issue RA-04 permanece aberta para revisão humana, eventual calibração e publicação/revisão do código.

## Interface e arquitetura

```python
from src.counting.counter import count_repetitions, temporal_feature_mask

count = count_repetitions(
    exercise="squats",                 # classe conhecida/identificada pelo chamador
    values=frame_features,             # float (N,9), na ordem original
    timestamps_msec=timestamps,         # tempos reais e crescentes
    valid=feature_valid,               # bool (N,9), sem preencher ausências
    feature_names=feature_names,       # nomes e ordem obrigatórios
    frame_index=absolute_frame_indices,
    temporal_valid=temporal_feature_mask(valid_temporal_pair_xy),  # bool (N,33) -> (N,9)
)
print(count.status, count.repetitions)
print(count.observed_complete_cycles, count.events)
```

O motor não recebe vídeo, CSV ou classificador. O exercício é fornecido pelo chamador: nesta avaliação isolada foi usado o rótulo aprovado, não a previsão do RF. A futura integração deverá verificar a classe e os avisos do vídeo antes de chamar o contador.

Responsabilidades, sem uma hierarquia excessiva:

| Arquivo | Responsabilidade |
| --- | --- |
| `src/counting/counter.py` | `CounterConfig`, máquina compartilhada `CycleMachine`, regras de cada exercício, qualidade e `CountResult`. |
| `src/counting/references.py` | Validação de referências humanas exatas e métricas quando existirem. |
| `src/counting/audit.py` | Reúso dos NPZ locais de treino/validação, congelamento dos parâmetros e gráficos. |
| `src/counting/review_report.py` | HTML de revisão, sem aprovações ou gabaritos automáticos. |
| `scripts/count_repetitions.py` | CLI para features existentes, auditoria e validação/avaliação de referências. |
| `tests/test_counting.py` | Lógica em sinais controlados, referência, qualidade e exclusão dos participantes de teste. |

O resultado tem `status="ok"` ou `"inconclusive"`, `repetitions` inteiro ou `None`, eventos com frames/tempos e diagnósticos. Não alteramos `AnalysisResult` nem os módulos de inferência, a fachada ou o frontend.

## Máquina de estados, ciclos e histerese

Uma **máquina de estados finitos** mantém a etapa atual do movimento e permite apenas transições definidas. A máquina começa sem referência de fase (`unarmed`) e exige uma posição base confirmada antes de armar:

```text
unarmed -> baseline -> outbound -> target -> returning -> baseline (+1)
```

Para o agachamento, a base é a posição superior e o alvo é a posição inferior. Para a rosca, são extensão e flexão. Para o polichinelo, são fechado e aberto. O retorno confirmado à base conclui um ciclo; permanecer parado em uma posição não gera novos eventos.

**Histerese** significa usar limites separados para as duas posições, com uma região de transição entre eles. O sinal não troca continuamente de fase ao oscilar em torno de um único número. Um movimento que sai da base e volta sem confirmar o alvo não conta. Um vídeo que começa no alvo precisa primeiro alcançar a base; o retorno inicial não é uma repetição inteira contida no recorte. O movimento final sem retorno também não conta.

**Suavização temporal** usa a mediana dos valores disponíveis em uma janela causal curta. Ela reduz picos isolados sem usar frames futuros. O sinal bruto é preservado. Suavizar não torna uma coordenada inválida válida nem preenche uma lacuna. Ruído pode cruzar limiares artificialmente; por isso a mediana é combinada com confirmação mínima de estado, duração de ciclo e intervalo mínimo entre eventos.

## Regras e parâmetros iniciais

As distribuições foram calculadas somente nos participantes **0, 1, 2, 5 e 8**. Os parâmetros foram registrados em `parameters_frozen.json` antes de executar a auditoria na validação, pessoas **3 e 6**. As features/poses dos participantes **4, 7 e 9 não foram carregadas nem usadas para selecionar limiares**. Há um teste que verifica essa exclusão ao carregar os arrays locais.

| Exercício | Posição base | Posição alvo | Features e unidade |
| --- | --- | --- | --- |
| Squats | Ambos os joelhos ≥160° | Ambos ≤110° | Ângulos dos joelhos, graus XY |
| Bicep curls bilateral | Ambos os cotovelos ≥150° | Ambos ≤60° | Ângulos dos cotovelos, graus XY |
| Bicep curls left/right | Cotovelo escolhido ≥150° | Mesmo cotovelo ≤60° | Um braço explicitamente escolhido |
| Jumping jacks | Ambos os ombros ≤40° e distância dos tornozelos ≤0,5 | Ambos os ombros ≥100° e tornozelos ≥0,9 | Graus XY e comprimentos de tronco de referência |

Os joelhos de treino tiveram medianas aproximadas de 153°/157° e quartis superiores próximos de 176°; a região inferior teve percentis 10 próximos de 87°/101°. A separação 110°/160° procura regiões inferiores/superiores distintas, com regra bilateral conservadora. Nos cotovelos, percentis 10 ficaram próximos de 19°/24° e medianas em 171°/166°; 60°/150° separam flexão e extensão projetadas sem depender de um extremo exato.

Nos polichinelos, quartis 25 dos ombros ficaram em aproximadamente 29°/27° e quartis 75 em 124°/120°. A abertura dos tornozelos teve quartis 25/75 em 0,26/1,12 troncos. Os limites 40°/100° e 0,5/0,9 foram escolhidos dentro dessas regiões separadas. Os percentis completos, contagens e hashes das fontes ficam no congelamento local.

Esses números **não são padrões clínicos, ângulos anatômicos verdadeiros ou uma avaliação de execução correta**. São regras exploratórias em projeções de câmera. Não houve ajuste para maximizar acerto contra um gabarito inexistente. A regra de exigir ambos os joelhos pode perder ciclos com projeções assimétricas; isso foi observado no diagnóstico e não foi escondido nem ajustado com o teste original.

| Proteção temporal | Valor inicial | Papel |
| --- | ---: | --- |
| Mediana causal | 0,067 s | Aproximadamente três amostras a 30 FPS, sem frames futuros. |
| Confirmação de estado | 0,06 s | Aproximadamente três observações consecutivas a 30 FPS. |
| Duração mínima do ciclo | 0,4 s | Rejeitar excursões muito rápidas nas regras iniciais. |
| Intervalo mínimo entre eventos | 0,4 s | Proteção contra duplicação. |
| Duração máxima de ciclo ativo | 8 s | Abandonar uma excursão prolongada sem retorno; não classifica repouso. |
| Maior intervalo temporal aceito | 0,2 s | Reset se faltar continuidade temporal. |
| Observação contínua mínima | 0,5 s | Evitar afirmar zero com dados quase inexistentes. |

Os parâmetros de tempo são **heurísticas iniciais de engenharia**, testadas logicamente, sem validação clínica ou calibração quantitativa em vídeo real. O timeout de oito segundos não foi validado em séries completas longas; ele deliberadamente limita este protótipo. O contador usa tempos reais, e não um número fixo de frames para decidir duração. A API de contagem aceita sequências temporais coerentes, mas o motor de vídeo RA-03 continua restrito a 30 FPS CFR.

## Modalidades e observabilidade

**Agachamento:** os dois ângulos precisam ser válidos e concordar na fase de base/alvo. O deslocamento vertical do quadril é mostrado como complemento no gráfico, mas não decide a contagem nesta versão. Ele é deslocamento entre frames, não altura absoluta: exigir esse campo desde o primeiro frame introduziria uma ausência artificial no início de cada clipe.

**Rosca:** o padrão é bilateral sincronizado, com uma máquina conjunta. Um ciclo dos dois braços conta uma vez. Se um cotovelo permanece estendido enquanto o outro confirma flexão, o resultado bilateral é inconclusivo, em vez de somar movimentos incompatíveis. Esse alerta usa projeções XY: pode refletir unilateralidade/alternância ou uma limitação da câmera/pose e não confirma automaticamente a modalidade real.

Os modos explícitos `left` e `right` contam somente o braço escolhido; não escolhem automaticamente um braço por produzir a contagem mais conveniente. Os dois resultados não devem ser somados para anunciar repetições bilaterais. **Contagem total automática de rosca alternada está fora do MVP deste protótipo**; `curl_mode="alternating"` é recusado. A seleção da modalidade exige informação do chamador/revisão e deverá ser definida antes de comparar contagens.

**Polichinelo:** exige os dois ângulos dos ombros e abertura dos tornozelos. O ângulo de ombro usa quadril/ombro/cotovelo, sem depender diretamente dos punhos. Portanto, mãos fora da imagem não invalidam automaticamente o contador quando os pontos realmente necessários continuam válidos. Braços abertos com pés fechados não completam o alvo. Não inventamos posição de mão ou pé ausente.

As features estáticas são aceitas somente quando seus pontos e a geometria são válidos. NaN, máscaras falsas, ângulos fora de [0,180] e distâncias negativas são rejeitados. A máscara temporal XY existente é convertida para as features pelos landmarks necessários; uma transição ruim interrompe o ciclo. Não relaxamos a política de poses.

## Lacunas, pausas e zero versus indisponível

Uma feature necessária inválida, uma transição XY rejeitada, um salto de índice ou um intervalo maior que 0,2 s reinicia a máquina e limpa a suavização. O próximo trecho precisa rearmar na base; **não contamos através dessa interrupção**. Mesmo uma lacuna curta não é interpolada para salvar um ciclo.

Se houver perda de observabilidade ou timeout, a contagem final do intervalo fica `None`, mas os eventos completos encontrados em partes observáveis permanecem em `observed_complete_cycles` e nos gráficos. Eles são eventos do algoritmo, **não gabarito nem um limite inferior comprovado da quantidade física real**: falsos positivos continuam possíveis sem referências.

Um sinal suficientemente observado e parado na base retorna **zero ciclos pelas regras**, distinguindo-o de uma sequência sem dados, curta demais ou sem base confirmada. Zero também pode ocorrer se o movimento não cumprir os limites do protótipo: não significa “nenhum exercício físico ocorreu” ou “a técnica está errada”. Uma pausa na base não repete contagem; uma pausa breve no alvo mantém o mesmo ciclo; uma excursão ativa prolongada além do timeout é abandonada. Isso não constitui reconhecimento validado de repouso e não implementa Activity Detector.

## Execução real disponível e referências pendentes

Foram reutilizados **57 recortes e 6.780 frames**, sendo 43 segmentos de treino e 14 de validação. Houve **zero chamadas a MediaPipe ou ao RF**. Os 25 segmentos dos participantes de teste original não foram processados nesta etapa. Os dados brutos, modelos, divisão e resultados anteriores foram preservados.

| Grupo | Resultado numérico pelas regras | Inconclusivo | Total |
| --- | ---: | ---: | ---: |
| Treino | 24 | 19 | 43 |
| Validação | 9 | 5 | 14 |
| Total | 33 | 24 | 57 |

Essas contagens descrevem disponibilidade do algoritmo, **não acurácia de contagem**. Não há referência humana suficiente para calcular erro. Exemplos de estimativas ainda sem gabarito:

| Recorte | Modo | Resultado preliminar |
| --- | --- | --- |
| w05-row001 / squats | Ambos os joelhos | 1 ciclo |
| w16-row001 / squats | Ambos os joelhos | 1 ciclo |
| w12-row001 / squats | Ambos os joelhos | 0 ciclos pelas regras |
| w05-row028 / jumping_jacks | Ombros + tornozelos | 3 ciclos |
| w16-row031 / jumping_jacks | Ombros + tornozelos | 3 ciclos |
| w17-row033 / jumping_jacks | Ombros + tornozelos | 3 ciclos |
| w05-row022, w16-row024, w12-row022 / bicep_curls | Bilateral | Inconclusivo por fases assimétricas |

No gráfico de w16-row001, uma primeira descida visível não manteve os dois joelhos abaixo do limiar inferior pelo tempo necessário; o segundo ciclo foi registrado. Isso evidencia uma possível subcontagem que precisa de referência humana e revisão da regra, e não uma justificativa para inventar que a contagem real é um. A observação anterior de “dois ciclos do quadril” era qualitativa e não foi promovida automaticamente a gabarito desta definição de ciclo.

Em demonstrações explícitas dos braços, w05-row022 e w16-row024 produziram um evento por braço; w12-row022 produziu dois à esquerda e um à direita. São saídas independentes e não contagens humanas confirmadas. A configuração não foi escolhida para minimizar erro conhecido nem para selecionar um braço depois de observar o teste.

## Materiais de revisão humana

Abra [review.html](../data/processed/counting/stage5_3/v1/review.html). Há **nove recortes**, três por exercício, com o overlay já existente, sem repetir extração. O gráfico fica recolhido para permitir contar no vídeo antes de ver a estimativa do algoritmo.

Cada gráfico mostra valores brutos e suavizados, limiares, estados, eventos de conclusão em verde, observações inválidas/resets em vermelho e contagem acumulada. Os frames absolutos e timestamps continuam disponíveis no NPZ; o eixo do gráfico usa segundos relativos ao início para facilitar leitura.

Solicitamos referência somente dos **ciclos completos inteiramente contidos no recorte**: base → alvo → base. Movimentos cortados no começo ou sem retorno no fim não entram. Na rosca bilateral, um ciclo conjunto é uma repetição. Se observar alternância/unilateralidade ou não conseguir decidir, registre isso e deixe a referência bilateral inconclusiva; não force um total. Nenhum usuário precisa rever todos os 82 segmentos para esta primeira rodada.

O arquivo `review_template.json` tem `reference_complete_cycles=null` e `status="pendente"`. Para registrar depois da revisão:

1. Copie o template para um **arquivo novo**, preservando a versão original.
2. Acrescente `template_sha256` com o SHA-256 do template original e preserve `config_sha256`, IDs, frames e hashes das features.
3. Use `referencia_confirmada` somente após decisão explícita, com contagem inteira não negativa, `decision_origin="explicit_human_review"`, revisor, justificativa e data do registro com fuso. Preserve `count_scope="complete_cycles_wholly_inside_exact_clip"`.
4. Referências pendentes/inconclusivas continuam com contagem `null`; não preencha com zero por conveniência.
5. Valide e, quando houver referências confirmadas, calcule as métricas:

```powershell
.\.venv\Scripts\python.exe scripts/count_repetitions.py validate-review --review CAMINHO_DA_REVISAO.json --template data/processed/counting/stage5_3/v1/review_template.json --counts data/processed/counting/stage5_3/v1/counts_development.json
```

O cálculo informa quantidade real confirmada, prevista, erro, erro absoluto, MAE e fração exata nas previsões conclusivas, reportando também as abstenções com referência. **Sem gabarito, as métricas ficam `null`.** O arquivo `review_pending_validation_probe.json` apenas exercita o validador com tudo pendente; não é uma decisão humana. A avaliação atual é isolada com exercício conhecido. Uma futura avaliação ponta a ponta deverá usar a classe prevista e reportar separadamente erros de classificação e de contagem.

## Arquivos e exemplos

Saídas novas: `data/processed/counting/stage5_3/v1/`.

- `parameters_frozen.json`: parâmetros, distribuições de treino, pessoas permitidas e hashes das fontes.
- `counts_development.json`: saídas por recorte de treino/validação; não usa a contagem original das séries.
- `audit_report.json`: cobertura operacional e métricas ausentes por falta de referência.
- `<id>/count.json`, `diagnostics.npz`, `diagnostic.png`: diagnóstico por amostra, preservando valores brutos/NaN, máscaras, frames, tempos e eventos.
- `curl_modes_explicit_examples.json`: exemplos independentes por braço, sem escolher modalidade automaticamente.
- `review.html`, `review_template.json`: revisão dos recortes exatos, inicialmente pendente.
- `output_manifest.json`, `verification.json`: integridade das saídas e preservação histórica no fechamento.

Exemplos executados:

```powershell
# Não execute de novo sobre uma pasta já concluída; use --output com pasta nova.
.\.venv\Scripts\python.exe scripts/count_repetitions.py audit

.\.venv\Scripts\python.exe scripts/count_repetitions.py features squats data/processed/supervised_preparation/stage4_3/v1/segments/w16-row001/features/frame_features.npz --masks data/processed/supervised_preparation/stage4_3/v1/segments/w16-row001/quality/masks.npz

.\.venv\Scripts\python.exe scripts/count_repetitions.py features bicep_curls data/processed/supervised_preparation/stage4_3_2/v1/segments/w12-row022/features/frame_features.npz --masks data/processed/supervised_preparation/stage4_3_2/v1/segments/w12-row022/quality/masks.npz --curl-mode left
```

A CLI também aceita `diagnostics.npz` da RA-03, reutilizando `frame_features`, `frame_features_valid` e `mask_valid_temporal_pair_xy`. Não reabre o vídeo. Cada chamada deve corresponder a **um intervalo ordenado de uma pessoa/um exercício**; não concatenar segmentos separados como se fossem uma série contínua. Sem máscara temporal fornecida, o resultado avisa que a análise dispõe apenas das máscaras por frame e verificações de tempo.

## Testes e integração futura

Passaram **381 testes em 9,56 segundos**, incluindo 33 novos testes de ciclos, incompletos, múltiplos, pausas, timeout, ruído, histerese, NaN, pontos necessários, links temporais, intervalos mínimos, duplicação bilateral, modos explícitos, esquema, timestamps e referências. Um teste carrega somente os arrays de treino/validação e verifica que nenhuma pessoa 4/7/9 entra. `pip check` não encontrou conflitos. Aprovação de sinais sintéticos demonstra a lógica da implementação, não sua precisão em vídeo real.

Não houve instalação, download, alteração de dependências ou retreinamento. O modelo RF e os resultados congelados foram preservados. Não criamos contagens reais fictícias ou reusamos totais das séries parciais.

Na futura RA-05, após `classify_video`, é possível passar `analysis.arrays["frame_features"]`, `frame_features_valid`, `timestamp_msec_raw`, `frame_index` e `mask_valid_temporal_pair_xy` ao contador, com o exercício conclusivo fornecido pelo motor. Isso evita repetir MediaPipe. Se o vídeo tiver classificação inconclusiva ou ações mistas, não forçar um contador. A modalidade de rosca deverá ser informação explícita, sem seleção para aumentar contagem.

Somente um resultado de contagem conclusivo deve preencher `AnalysisResult.repetitions`; em caso inconclusivo, mantenha `None` e os avisos. Não colocar `observed_complete_cycles` no campo final como se cobrisse todo o vídeo. Não converter pausa em repouso reconhecido nem usar contagem como nota de técnica. A fachada, FastAPI e o frontend não foram alterados nesta entrega.
