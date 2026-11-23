# RA-13 — Ensaio de paridade Web/Python

## O que foi verificado

Foram usados três clipes locais de desenvolvimento já autorizados, com recortes confirmados e grupo verificado no manifesto congelado. Nenhum clipe do grupo `test` foi usado. O exportador fez controle de SHA-256 do MP4 e do Pose Landmarker na entrada e na saída. Foram usadas as versões locais de Python 3.14, MediaPipe 1.2.3 em CPU, OpenCV 5.0.0.93 e scikit-learn 1.9.0. O [recibo congelado da RA-03](reports/stage5_2_ra03_verification_v1.json) contém os hashes esperados do Pose Landmarker, RF, esquema e divisão do experimento.

| Classe / recorte | Participante e grupo | Frames absolutos | Poses / frames | Janelas elegíveis no replay Python | Classe prevista |
| --- | --- | --- | ---: | ---: | --- |
| Agachamento / w12-row001 | 3, validação | 6026–6145 | 120/120 | 4/4 | `squats` (4) |
| Rosca bíceps / w16-row024 | 5, treino | 61052–61171 | 120/120 | 4/4 | `bicep_curls` (4) |
| Polichinelo / w05-row028 | 2, treino | 56703–56822 | 120/120 | 4/4 | `jumping_jacks` (4) |

Cada exportação Python foi comparada com ela mesma após serialização JSON. Isso testa formato, relógio, máscaras, formação da matriz e chamadas ao mesmo RF. Nas 12 janelas pareadas, o erro nas 36 colunas foi zero e as classes coincidiram nas 12. Os 360 PNGs decodificaram para os mesmos bytes RGB enviados à extração Python. As prévias w16 e w05 são derivados de revisão, e o clipe w12 foi recodificado no ensaio da RA-03. A identidade do experimento é a do arquivo derivado descrito nos [recibos de desenvolvimento](examples), com seus próprios pixels e SHA-256.

- **Presença ausente.** Em uma cópia diagnóstica de w12, o teste retirou `presence` e conservou `pose` nos 120 frames. As quatro janelas perderam elegibilidade e ficaram sem classe. Esse controle simula um campo ausente para testar a política, sem representar uma medição do SDK Web.
- **Causalidade.** Os três clipes reais mantiveram as janelas quando comparados com prefixos terminando nos frames 29, 59, 89 e 119. Um contraexemplo sintético em teste mostrou que transições posteriores podem alterar a cobertura e os valores da primeira janela pela regra de mediana/MAD do bloco. A garantia de equivalência incremental exige evidência adicional.
- **Tempo de bancada Python.** A exportação com decodificação, pose, hash e gravação de 120 PNGs mediu 10,647 s (w12, 1280×720), 6,604 s (w16, 640×360) e 6,869 s (w05, 640×408). Esses tempos incluem disco e as duas últimas medições rodaram simultaneamente. São dados de preparação das referências, sem meta de FPS, latência ou memória em dispositivo.

A [EN-01](https://github.com/rafaelmslima/ai-fitness-coach/issues/28) estava aberta e sem exportação disponível para este ensaio. A comparação real Web/Python, o timing da captura, a memória e a execução no celular permanecem pendentes. A documentação oficial prevê `presence` opcional. A versão do pacote, os bytes do WASM e as propriedades realmente retornadas ainda precisam ser registrados no protótipo. [Interface Web de landmarks](https://developers.google.com/edge/api/mediapipe/js/tasks-vision.normalizedlandmark)

## Reproduzir e entregar dados da EN-01

Use um ambiente que reúna `requirements.txt` e `requirements-api-dev.txt`. A ferramenta reutiliza NumPy, OpenCV, MediaPipe, scikit-learn e o validador JSON Schema já disponível na cadeia de dependências de desenvolvimento da API. O pacote do modelo já provisionado deve ser local e confiável. O comparador verifica os três hashes necessários antes de carregar Joblib.

Exemplo em PowerShell, na raiz desta worktree. Em `$clip`, informe a cópia local da referência w12 que consta no recibo. `--output` e `--frames-dir` precisam apontar para nomes novos.

```powershell
New-Item -ItemType Directory -Path .local/ra13 -Force | Out-Null
$clip = "<caminho local para w12_reviewed_squat.mp4>"
$pose = "models/pretrained/pose_landmarker_full_float16_official.task"
$bundle = "models/stage5_1/rf_v1"
python scripts/live_pose_parity.py export-python $clip --pose-model $pose --frames-dir .local/ra13/w12-rgb --output .local/ra13/w12-python.json
python scripts/live_pose_parity.py compare .local/ra13/w12-python.json .local/ra13/w12-python.json --bundle $bundle --output .local/ra13/w12-control.json
python scripts/live_pose_parity.py compare .local/ra13/w12-python.json .local/ra13/w12-web.json --bundle $bundle --output .local/ra13/w12-parity.json
```

Para os outros clipes use `--fixture docs/examples/live_pose_w16-row024_v1.json` ou `--fixture docs/examples/live_pose_w05-row028_v1.json` **nos dois comandos**. Para novos casos, registre fonte, autorização, SHA, classe, participante, grupo e intervalo; a ferramenta valida vínculo com uma janela congelada de desenvolvimento. O registro humano e a custódia local da fonte complementam essas verificações.

1. **Ensaio controlado.** Use o mesmo arquivo Full float16 verificado pelo hash e o Pose Landmarker Web em modo `VIDEO`, `numPoses=1`, CPU, limiares de detecção/presença/tracking de 0,5 e sem máscaras de segmentação. Inicie o rastreador uma vez por clipe. Fixe a versão do pacote e as do WASM/carregador. Passe à detecção os PNGs originais na ordem registrada, na resolução fornecida, com os tempos descritos no [protocolo](live_pose_protocol_v1.md). Hash do RGB se calcula a partir dos pixels efetivamente usados, descartando alfa se a leitura for RGBA. Copiar o hash ilustrativo do outro registro eliminaria a verificação de identidade.
2. **Exportação.** Exporte `header.runtime.kind = "web"` com a versão efetiva do SDK, delegate e navegador/SO/classe de dispositivo. Registre `undefined` de uma propriedade como `null`, incluindo `presence`. Compare se o hash de entrada, os índices, os PTS e os PNGs efetivos são idênticos antes de interpretar medidas. Mantenha os arquivos locais. Os códigos de saída da CLI são 0 para triagem aprovada daquele par, 1 para erro de entrada/execução e 2 para par registrado sem aprovação.
3. **Ensaio no dispositivo.** Para desktop e pelo menos um celular alvo, registre tempo medido de execução, frames apresentados, tratados e perdidos, FPS efetivo, deriva máxima e distribuição de Δt. Meça mediana e P95 de latência da pose e do processamento fim a fim quando houver transporte, registrando onde cada relógio é lido. Meça pico de memória com ferramenta e escopo declarados (processo/aba e heap WASM quando disponível), incluindo dispositivo, SO, navegador, origem do relógio, resolução, delegate, condição de energia e se o run começou frio. Se uma medida não estiver disponível, registre a lacuna. A cadência exigida pelo modelo vem do RA-03. Metas de recursos e tempos de resposta serão acordadas após esses dados.
4. **Cenários adicionais.** Observe rotação, permissão negada, aba inativa, perda de frames e interrupção. Rode o comparador em vários clipes para cada classe e registre mudanças por prefixo e exclusões antes de discutir uso ao vivo. Resultados de CPU e GPU são linhas de avaliação separadas. O comparador v1 usa CPU nos dois lados.

## Critérios pré-declarados de triagem

A ferramenta compara pares por frame. Um ponto ausente em um runtime não vira erro zero. O relatório fornece a contagem de pares comparáveis, MAE (média dos erros absolutos), P95 (valor que cobre 95% dos erros absolutos observados), coberturas e razões de exclusão. As tolerâncias abaixo são de engenharia para o experimento. Elas não medem precisão biomecânica nem foram ajustadas usando o teste original.

| Medida | Critério inicial por par |
| --- | --- |
| Identidade, configuração e relógio | Mesmo clipe, dimensões, bytes do modelo, CPU, índices e hash RGB por frame. PTS correspondente com tolerância de serialização de 0,000001 ms e cadência v1 em ambos. |
| Pose, máscaras e scores | Concordância ≥95% na detecção e nas máscaras estática e temporal XY de cada uma das 12 articulações principais. Presença e visibilidade que a referência fornece precisam estar disponíveis na candidata. |
| Coordenadas das articulações principais | P95 da distância XY, em pixels divididos pela diagonal, ≤2% da diagonal em cada articulação. |
| Nove atributos por frame | P95 ≤5° para ângulos, ≤0,10 tronco para distância, ≤0,025 tronco por transição para deslocamento e ≤0,75 tronco/s para velocidade. Cobertura com diferença ≤5 pontos percentuais e concordância de máscara ≥95% por feature. |
| 36 colunas e elegibilidade | Sobreposição de janelas elegíveis (interseção ÷ união) ≥90%. Para cada uma das 36 colunas, aplicar o limite de P95 da respectiva feature nas janelas elegíveis em ambos. |
| Predições do RF | Acordo ≥95% nas janelas elegíveis em ambos. Uma janela ausente segue contabilizada na elegibilidade. |
| Estabilidade por prefixo | Nenhuma mudança nas razões de exclusão, nas contagens válidas ou nos valores (tolerância numérica de 10⁻¹²) ao recalcular com o prefixo disponível no fechamento de cada janela. |

Para recomendar o RF ao vivo, o conjunto real precisa passar essas verificações nas três classes, com no mínimo **10 janelas elegíveis pareadas e dois participantes de desenvolvimento por classe**, distribuídas entre vários clipes. Janelas do mesmo trecho são observações correlacionadas. Examine casos divergentes individualmente, incluindo perda, ausência de pose, baixa cobertura e movimento rápido. Comprove que o modo incremental conserva a representação ou documente a diferença e valide uma regra separadamente. A triagem de um clipe, inclusive um replay Python, não concede aceite de paridade. Hardware e estabilidade de captura também são critérios de liberação.

## Decisão para RA-14

A RA-14 pode preparar testes, estados de sessão e execução em sombra após revisão do contrato por Rafael e Emanuel. O RF permanece congelado e em uso no upload. Para liberar classificação ao vivo, faltam exportações reais do EN-01 com scores por ponto, comprovação de relógio e cobertura, ensaio por prefixo em mais cenários e medições em dispositivos alvo. Se o navegador omitir `presence`, se a captura não sustentar a cadência ou se o recálculo causal divergir, mantenha o caminho de upload e trate a adaptação como outra investigação. A RA-13 não mede acurácia externa, pesos de classe, detecção de repouso nem contagem de repetições ao vivo.


## Verificações da entrega

Com as fixtures locais provisionadas e a referência w12 configurada para a regressão FastAPI, a suíte registrou 515 testes aprovados. Foram executados pytest, `pip check` e a auditoria de publicação do repositório. Os resultados detalhados e PNGs dos ensaios ficam na pasta local ignorada pelo Git.
