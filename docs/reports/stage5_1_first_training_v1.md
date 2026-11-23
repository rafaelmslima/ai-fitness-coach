# Etapa 5.1 — primeiro treinamento supervisionado

O primeiro Random Forest foi treinado com **155 janelas de cinco participantes** e avaliado em pessoas separadas. Na validação, acertou 39/45 janelas (**86,67%**, macro-F1 **0,8767**). No teste reservado, acertou 79/82 (**96,34%**, macro-F1 **0,9596**). São resultados exploratórios em recortes curtos de três exercícios conhecidos, sem demonstração de precisão biomecânica ou desempenho em vídeos contínuos.

O [manifesto do experimento](../experiments/stage5_1_v1.json) foi criado **antes de ajustar os estimadores**. SHA-256: `40079661ac14ff48fca69a3aa8883e06d59f7618fc46042109d65517eb44a899`. Ele é uma versão de escrita única, conferida por hash em cada fase; as CLIs recusam sobrescrita. Não é uma promessa de impossibilidade física de editar o arquivo: uma edição invalida os recibos e exige outra rodada.

## Dados e divisão congelados

A fonte foi a versão mais recente de `stage4_3_2/human_overlay_review_v1/`, vinculada à revisão explícita dos 13 overlays novos. Foram conferidos recibos, hashes, ordem/dtype dos atributos, máscaras, identidades, limites e igualdade com a tabela consolidada. As **282 janelas escolhidas são float64, finitas, com 36 entradas válidas e sem rótulo incerto**. As 34 janelas incertas e 12 candidatas incompletas ficam fora do experimento; as quatro janelas novas com observabilidade insuficiente continuam excluídas.

Os 82 segmentos aprovados como vídeos originaram **75 segmentos com ao menos uma janela completa elegível**, distribuídos por dez sessões e dez participantes. Não foram incluídos nomes de exercício, participante, sessão, frames, timestamps ou cobertura em X. Esses campos continuam disponíveis como metadados.

Foi adotada expressamente a proposta da etapa anterior: pessoa **3 na validação** e pessoa **4 no teste**, mantendo os grupos das outras oito pessoas. Não há pessoa ou segmento compartilhado entre grupos. A decisão se baseou em diversidade e presença de classes, antes de observar resultados de classificação. Todas as classes estão presentes em cada grupo, embora nem toda pessoa tenha exemplos elegíveis de todas elas.

| Grupo | Pessoas | Squats | Bicep curls | Jumping jacks | Total de janelas | Segmentos |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Treino | 0, 1, 2, 5, 8 | 59 | 62 | 34 | 155 | 40 |
| Validação | 3, 6 | 28 | 9 | 8 | 45 | 13 |
| Teste | 4, 7, 9 | 36 | 36 | 10 | 82 | 22 |

| Grupo / classe | Janelas | Segmentos | Pessoas representadas |
| --- | ---: | ---: | --- |
| Treino / squats | 59 | 15 | 0, 1, 2, 5, 8 |
| Treino / bicep_curls | 62 | 16 | 0, 1, 2, 5, 8 |
| Treino / jumping_jacks | 34 | 9 | 0, 1, 2 |
| Validação / squats | 28 | 7 | 3, 6 |
| Validação / bicep_curls | 9 | 4 | 3, 6 |
| Validação / jumping_jacks | 8 | 2 | 6 |
| Teste / squats | 36 | 9 | 4, 7, 9 |
| Teste / bicep_curls | 36 | 9 | 4, 7, 9 |
| Teste / jumping_jacks | 10 | 4 | 4, 9 |

Há uma limitação de revisão preservada no manifesto: **205 janelas elegíveis ainda possuem o overlay individual como `pendente` no histórico**. Os clipes originais têm aprovação visual e as máscaras numéricas passaram, mas esta etapa não inventou aprovação desses esqueletos. As outras janelas têm 54 status `aprovado`, 15 `aprovado_com_ressalvas` e oito com revisão anterior preservada. O experimento usa as 282 candidatas completas solicitadas e registra essa limitação; seu sucesso não resolve a pendência histórica.

## O que representam X, y e as 36 colunas

**X** é a matriz numérica de entrada: uma linha por janela de 30 frames, com 36 colunas na ordem congelada. **y** é o exercício de cada janela. No treino, y permite comparar as decisões das árvores com a classe anotada. Na inferência, a função recebe somente X e os nomes ordenados das colunas; ela não recebe a classe verdadeira.

Cada atributo XY de base gera quatro colunas, nesta ordem: **média, desvio padrão populacional, mínimo e máximo**. Primeiro vêm joelho esquerdo/direito, cotovelo esquerdo/direito, ombro esquerdo/direito; depois distância dos tornozelos, deslocamento vertical do quadril e velocidade vertical do quadril. O [esquema salvo](../../models/stage5_1/rf_v1/feature_schema.json) lista exatamente os 36 nomes, índices implícitos na lista, unidades e tipo float64.

| Atributos de base | Unidades dos quatro agregados |
| --- | --- |
| Seis ângulos bilaterais | Graus projetados em XY |
| Distância entre tornozelos | Comprimentos do tronco de referência |
| Deslocamento vertical do quadril | Comprimentos de tronco por passo de frame |
| Velocidade vertical do quadril | Comprimentos de tronco por segundo |

As fórmulas, correção pela resolução, referência corporal causal, janelas de 30 frames/passo 30 e cobertura mínima de 80% permanecem as da engenharia de atributos. Não foram ajustados scaler, imputador, seletor de atributos ou normalizador estatístico. Todos os valores ausentes foram tratados pela exclusão já congelada das janelas incompletas, sem trocar NaN por zero.

## Baseline e configuração do Random Forest

O **DummyClassifier** usa `strategy="most_frequent"`: sempre prevê `bicep_curls`, a classe com mais janelas no treino, 62/155. Não usa a frequência da validação ou do teste para escolher a classe. O baseline mostra o resultado de uma regra trivial; o Random Forest precisa superá-lo para demonstrar utilidade neste experimento.

O **Random Forest** combina árvores de decisão. Cada árvore aprende divisões numéricas, como limiares em ângulos, usando amostras do treino e subconjuntos de atributos. A floresta combina suas estimativas para prever uma classe. Ela recebe as 36 estatísticas e não usa as identidades ou nomes dos exercícios como preditores.

Foi pré-definida **uma única configuração**, sem busca ou ajustes após observar qualquer resultado:

```python
RandomForestClassifier(
    n_estimators=200,
    max_depth=5,
    min_samples_split=6,
    min_samples_leaf=3,
    max_features="sqrt",
    class_weight="balanced",
    bootstrap=True,
    criterion="gini",
    random_state=42,
    n_jobs=1,
)
```

A profundidade e os mínimos de amostras limitam árvores excessivamente específicas; pesos balanceados compensam as diferenças de frequência no treino. `n_jobs=1` e a seed fixa simplificam a reprodução. O recibo do artefato contém também todos os parâmetros efetivos retornados pelo estimador. Esses valores são um ponto inicial documentado, não um ótimo comprovado.

**Overfitting** ocorre quando o modelo aprende detalhes particulares do treino e perde qualidade em pessoas novas. Separar participantes ajuda a revelar isso; limitar árvores também pode ajudar, mas não garante generalização. Não calculamos precisão no próprio treino para apresentá-la como evidência de generalização.

## Treino, validação e teste

O **treino** ajusta as árvores. A **validação** permite observar o comportamento em pessoas separadas e seria o local para comparar alternativas previamente definidas; nesta rodada só existia uma configuração. O **teste** é reservado para o resultado final após congelar o modelo.

Após avaliar a validação, foram salvos o modelo, o baseline, o recibo e `selected_configuration.json`. O modelo recarregado reproduziu as previsões de validação. Não houve reajuste com treino+validação. Só então foi criado `test_started.json` e avaliado o teste **uma vez por estimador**. Novas tentativas de executar essa fase são bloqueadas antes de carregar o teste.

Depois do teste, os relatórios e gráficos foram calculados a partir das previsões já salvas, sem chamar o modelo novamente no conjunto reservado. Não houve alteração de features, máscaras, critérios ou parâmetros em função do resultado do teste.

## Métricas

**Acurácia** é a fração total de acertos. **Precisão** de uma classe pergunta: entre as previsões dessa classe, quantas estavam corretas? **Recall** pergunta: entre os exemplos reais dessa classe, quantos foram reconhecidos? **F1** é a média harmônica de precisão e recall. **Macro-F1** calcula o F1 de cada classe e dá peso igual às três, evitando que a classe com mais janelas domine a média. Nenhuma dessas métricas mede execução biomecânica correta.

| Estimador | Grupo | Acertos | Acurácia | Macro-F1 |
| --- | --- | ---: | ---: | ---: |
| Dummy | Validação | 9/45 | 20,00% | 0,1111 |
| Random Forest | Validação | 39/45 | 86,67% | 0,8767 |
| Dummy | Teste | 36/82 | 43,90% | 0,2034 |
| Random Forest | Teste | 79/82 | 96,34% | 0,9596 |

| Modelo / grupo / classe | Precisão | Recall | F1 | Janelas |
| --- | ---: | ---: | ---: | ---: |
| Dummy / validação / squats | 0,0000 | 0,0000 | 0,0000 | 28 |
| Dummy / validação / bicep_curls | 0,2000 | 1,0000 | 0,3333 | 9 |
| Dummy / validação / jumping_jacks | 0,0000 | 0,0000 | 0,0000 | 8 |
| RF / validação / squats | 1,0000 | 0,7857 | 0,8800 | 28 |
| RF / validação / bicep_curls | 0,6000 | 1,0000 | 0,7500 | 9 |
| RF / validação / jumping_jacks | 1,0000 | 1,0000 | 1,0000 | 8 |
| Dummy / teste / squats | 0,0000 | 0,0000 | 0,0000 | 36 |
| Dummy / teste / bicep_curls | 0,4390 | 1,0000 | 0,6102 | 36 |
| Dummy / teste / jumping_jacks | 0,0000 | 0,0000 | 0,0000 | 10 |
| RF / teste / squats | 1,0000 | 0,9444 | 0,9714 | 36 |
| RF / teste / bicep_curls | 0,9231 | 1,0000 | 0,9600 | 36 |
| RF / teste / jumping_jacks | 1,0000 | 0,9000 | 0,9474 | 10 |

Quando nenhuma previsão é feita para uma classe, a precisão correspondente foi registrada como zero com `zero_division=0`; não é um valor omitido ou indefinido escondido.

## Matrizes de confusão

Ordem fixa em todas as matrizes: **squats, bicep_curls, jumping_jacks**. As linhas são a classe real; as colunas, a prevista. A diagonal contém acertos. A soma de cada linha é o número de exemplos reais daquela classe.

```text
Dummy — validação              Random Forest — validação
[[ 0, 28,  0],                 [[22,  6,  0],
 [ 0,  9,  0],                  [ 0,  9,  0],
 [ 0,  8,  0]]                  [ 0,  0,  8]]

Dummy — teste                  Random Forest — teste
[[ 0, 36,  0],                 [[34,  2,  0],
 [ 0, 36,  0],                  [ 0, 36,  0],
 [ 0, 10,  0]]                  [ 0,  1,  9]]
```

Na validação, os seis erros do RF foram agachamentos previstos como rosca. No teste, houve dois agachamentos e um polichinelo previstos como rosca. Isso explica o recall 1,0 da rosca junto com precisão menor que 1,0: o modelo reconheceu todas as roscas e também atribuiu essa classe a três exemplos de outros exercícios.

![Matrizes de confusão](../../data/processed/experiments/stage5_1/v1/confusion_matrices.png)

Os resultados por pessoa, derivados das previsões salvas, foram: pessoa 3, 16/16; pessoa 6, 23/29 na validação; pessoa 4, 30/30; pessoa 7, 22/24; pessoa 9, 27/28 no teste. O teste superar a validação não prova que o modelo melhora em qualquer pessoa: os grupos contêm pessoas e distribuições diferentes e pequenas.

## Artefatos e inferência

| Caminho | Finalidade |
| --- | --- |
| `docs/experiments/stage5_1_v1.json` | Protocolo, IDs das janelas, grupos, hashes, parâmetros e limitações congelados antes do ajuste. |
| `data/processed/experiments/stage5_1/v1/train.npz`, `validation.npz`, `test.npz` | Cópias congeladas das entradas/metadados, sem recálculo dos atributos. |
| `validation_metrics.json`, `test_metrics.json` | Métricas completas e matrizes na ordem de classes explícita. |
| `validation_predictions.csv`, `test_predictions.csv` | Previsões e identidades para rastrear cada resultado. |
| `selected_configuration.json`, `test_started.json` | Congelamento da configuração e bloqueio de uma segunda avaliação final. |
| `models/stage5_1/rf_v1/random_forest.joblib` | Modelo real treinado somente no treino. |
| `models/stage5_1/rf_v1/dummy.joblib` | Baseline real ajustado no mesmo treino. |
| `models/stage5_1/rf_v1/feature_schema.json` | Esquema separado das 36 colunas, unidades e validade. |
| `artifact_receipt.json`, `environment.json` | Hashes, classes, parâmetros e versões do bundle. |
| `data/processed/experiments/stage5_1/v1/verification.json` | Integridade final, preservação e resultados dos testes. |

Código novo: `src/models/first_experiment.py` implementa o protocolo; `src/models/inference.py` valida e carrega o bundle; `scripts/train_first_classifier.py` fornece as fases `freeze`, `train` e `test`; `tests/test_first_experiment.py` cobre as novas garantias. A interface e seu contrato público não foram alterados.

```python
from src.models.inference import load_classifier

predictor = load_classifier("models/stage5_1/rf_v1")
# X: matriz NumPy de floats finitos (N,36), N > 0.
# feature_names: nomes das 36 colunas na ordem do esquema salvo.
predictions = predictor.predict(X, feature_names=feature_names)
```

Essa função rejeita dimensão incorreta, nomes fora de ordem/duplicados, NaN, infinito, objetos, booleanos e inteiros. Floats são convertidos para float64. Ela não extrai poses nem agrega frames: espera atributos já calculados com o mesmo pipeline. Conferir os nomes fornecidos não permite detectar um chamador que troque os valores e minta sobre seus nomes; o produtor dos atributos também precisa respeitar o contrato. Carregamento valida hashes e a versão de scikit-learn. **Joblib deve carregar apenas arquivos locais confiáveis**, pois seu formato pode executar código durante desserialização; um hash guardado junto do bundle não autentica um fornecedor externo.

## Instalação offline, versões e comandos

scikit-learn, SciPy, joblib e suas dependências faltavam no ambiente, mas havia wheels no cache HTTP local do pip. Foram conferidos tags compatíveis com Python 3.14/Windows e hashes internos RECORD. As cópias foram instaladas com `--no-index`, sem rede. A proveniência, os SHA-256 das cópias e as versões efetivamente instaladas ficam no manifesto. Isso verifica integridade interna/cache local, não equivale a uma assinatura digital do publicador.

Versões testadas: Python **3.14.7**, NumPy **2.5.4**, scikit-learn **1.9.0**, SciPy **1.18.1**, joblib **1.6.0**, threadpoolctl **3.6.0**, narwhals **2.28.0**, cloudpickle **3.1.2**. `requirements.txt` recebeu somente as dependências diretas scikit-learn e joblib; as versões transitivas testadas também estão no artefato. Não houve download adicional, inclusive de pacotes.

```powershell
.\.venv\Scripts\python.exe -m pip --disable-pip-version-check install --no-index --find-links .local/stage5_1_offline_wheels scikit-learn==1.9.0 joblib==1.6.0
.\.venv\Scripts\python.exe scripts/train_first_classifier.py freeze
.\.venv\Scripts\python.exe scripts/train_first_classifier.py train
.\.venv\Scripts\python.exe scripts/train_first_classifier.py test
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --tb=short
.\.venv\Scripts\python.exe -m pip check
```

As três fases oficiais já foram executadas e não devem ser repetidas sobre v1. `freeze` recusa um destino existente; `train` recusa um modelo já treinado; `test` recusa um teste já iniciado. Para outra rodada, crie uma versão explícita e não reapresente este teste observado como uma avaliação nova e intocada. O cache offline é local e não acompanha o clone do repositório.

Passaram **319 testes em 28,24 segundos**, incluindo 20 testes novos de esquema, separação, ausência de classes, NaN, integridade, reprodução com seed, serialização, reprodução da validação real e bloqueio de uma segunda leitura do teste. A execução preliminar teve um teste de artefato ainda não disponível marcado como skip; na suíte final todos os 319 passaram, sem skips. Nenhum teste chama o modelo real no teste reservado novamente. `pip check` retornou `No broken requirements found.` Mensagens FFmpeg dos testes de mídia não causaram falhas; não são erros de treinamento.

## Limitações e próximos passos

As 282 janelas não representam 282 pessoas independentes. Elas vêm de segmentos curtos, com movimento, câmera, corpo e condições compartilhadas. O teste tem três participantes; polichinelos elegíveis vêm de apenas dois e de quatro segmentos. A validação tem polichinelos de uma única pessoa. Não calculamos intervalos de confiança como se cada janela fosse independente nem usamos o teste para selecionar configuração.

Continuam relevantes os recortes de mãos, a ressalva de rastreamento de w20-row027, os 205 overlays sem revisão individual registrada e o viés de excluir justamente frames/janelas de menor observabilidade. O classificador conhece apenas três exercícios: não foi ensinado a reconhecer repouso, transições ou exercícios desconhecidos, nem a contar repetições ou avaliar se a técnica está correta. A referência corporal reiniciada por trecho anotado também precisa de uma estratégia independente de rótulos na futura inferência contínua.

Os próximos passos são revisar essas limitações, testar o encadeamento de atributos e inferência sem interface, e planejar uma nova avaliação com diversidade adicional e dados verdadeiramente reservados. Ajustes motivados pelos resultados apresentados devem ser identificados como uma nova rodada exploratória. Nenhuma integração Streamlit, contagem ou mudança do modelo após observar o teste foi feita nesta etapa.
