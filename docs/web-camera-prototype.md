# EN-01 — Protótipo de câmera Web

## Iniciar

Use o ambiente com Streamlit 1.67 e rode `python -m streamlit run app/camera_permission.py`. Abra em HTTPS ou em localhost. Selecione o arquivo local `pose_landmarker_full_float16_official.task` já provisionado para o Python. Os bytes são lidos no navegador, verificados com SHA-256 e passados a `modelAssetBuffer`. O modelo esperado tem SHA-256 `4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad`.

O código fixa `@mediapipe/tasks-vision@1.2.3` no bundle e no diretório WASM. Ao iniciar, o Streamlit carrega esses artefatos da distribuição jsDelivr fixada. A bancada offline usa uma cópia local do mesmo pacote. A exportação diagnóstica registra o nome e o SHA-256 dos bytes carregados do bundle, do loader e do WASM selecionados pelo runtime. O modelo, os PNGs, os frames e os landmarks ficam no navegador. [Distribuição npm 1.2.3](https://registry.npmjs.org/@mediapipe%2Ftasks-vision/1.2.3) · [Código do carregador na tag v1.2.3](https://github.com/google-ai-edge/mediapipe/blob/v1.2.3/mediapipe/tasks/web/core/task_runner.ts)

A configuração é `VIDEO`, `numPoses=1`, mínimos de detecção, presença e rastreamento iguais a 0,5 e máscaras de segmentação desativadas. Use **CPU** para o ensaio pareado. GPU exige seleção explícita e produz relatório separado. O protótipo mostra uma prévia e salva a extração de pose para análise. A inferência de exercício e a contagem de repetições continuam fora deste protótipo.

## Câmera e diagnóstico

- **Relógio da fonte.** Cada callback de `requestVideoFrameCallback` registra `metadata.mediaTime` e `metadata.presentedFrames` no diagnóstico. A amostra usa tempo de mídia relativo ao primeiro frame e o índice derivado do contador da fonte. O relógio `performance.now()` mede a latência do processamento. O timestamp entregue ao MediaPipe é inteiro, com o mesmo arredondamento de empate para par do Python.
- **Perda.** Um salto no contador encerra o bloco e registra quantos frames foram pulados. O prefixo exportado termina no último frame aceito. Uma falha de inferência num frame com índice e PTS conhecidos gera `frame_lost` e encerra o bloco. A ausência de detecção em inferência concluída gera `no_pose`. Repetições, regressões e colisões após arredondamento encerram o bloco. O fallback para `requestAnimationFrame` mostra a prévia e registra callbacks sem produzir amostras científicas.
- **Cadência.** O relatório contém frames apresentados observáveis, processados, perdidos ou sem observabilidade e a distribuição de Δt. Exibe FPS da fonte calculado no trecho aceito, frequência de processamento por tempo de parede, mediana/P95 de `detectForVideo` e diferença máxima para a referência de 30 FPS. A sinalização de compatibilidade temporal usa a deriva por frame (até 0,5 ms), a quantidade mínima de 30 amostras e as informações de perdas/ordem. Cadência compatível informa somente o relógio do bloco.
- **Recursos.** Encerrar, trocar a fonte, mudar de orientação, perder visibilidade da aba ou sair da página libera tracks, callbacks, URLs temporárias e Pose Landmarker. Cada início cria rastreador, índices, PTS e buffer novos. O máximo é 900 amostras ou 30 s, com limite também no tempo de abertura da câmera. O replay valida dimensões e decodifica um PNG de cada vez. Só fica em memória o último resultado do protótipo até iniciar outra sessão ou sair da página.
- **Dois arquivos locais.** **Salvar live-pose/1** escreve somente `header` e `samples` conforme a RA-13, incluindo 33 linhas `[x,y,z,visibility,presence]` em frames com pose. Posições e scores indisponíveis viram `null`. **Salvar diagnóstico** inclui métricas, origem do relógio, versão, hashes e totais dos scores por execução, frame e articulação. Os denominadores são os pontos de poses detectadas. Ele distingue existência da propriedade e os estados ausente, `undefined`, `null`, não finito, numérico válido, numérico fora de [0,1] e não numérico. Os logs de câmera podem revelar dados de movimento mesmo sem vídeo. Mantenha os arquivos locais.

## Ensaio offline e comparação

Use os PNGs e as referências Python de agachamento w12, rosca bíceps w16 e polichinelo w05 produzidos pela RA-13. Selecione um JSON de referência e o conjunto completo dos seus PNGs nomeados `0000.png`, `0001.png` etc. O navegador valida ordem, resolução e prazo do bloco, decodifica sem redimensionar, calcula o SHA-256 de RGB do mesmo canvas usado pela inferência e recusa o replay se um pixel, timestamp ou origem divergir. Os tempos do replay são os PTS da referência. A latência de inferência medida no replay é de bancada. FPS, perdas e causalidade de uma captura física exigem observação própria.

Na worktree da EN-01, usando Node 24 e Chromium já instalado, rode o replay com o pacote oficial extraído sob uma pasta local ignorada. Confirme o digest SHA-512 da distribuição npm antes de extrair. Para obter o resultado CPU e, separadamente, uma observação GPU, execute cada ensaio com uma saída nova. O script cria um perfil de navegador isolado e limita a origem HTTP ao loopback. Depois compare na worktree da RA-13 com o classificador local e o recibo correspondente.

```powershell
# Worktree EN-01. Ajuste os caminhos conforme o provisionamento local.
$chrome = "C:/Program Files/Google/Chrome/Application/chrome.exe"
$ra13 = "../ra-13-live-protocol"
$model = "$ra13/models/pretrained/pose_landmarker_full_float16_official.task"
$refs = "$ra13/.local/ra13"
$sdk = ".local/en01/sdk/package"
New-Item -ItemType Directory -Path .local/en01 -Force | Out-Null
node scripts/en01_browser.mjs smoke $chrome $model .local/en01/smoke
node scripts/en01_browser.mjs replay $chrome $model .local/en01/w12-cpu $sdk "$refs/w12-python.json" "$refs/w12-rgb" CPU
node scripts/en01_browser.mjs replay $chrome $model .local/en01/w16-cpu $sdk "$refs/w16-row024-python.json" "$refs/w16-row024-rgb" CPU
node scripts/en01_browser.mjs replay $chrome $model .local/en01/w05-cpu $sdk "$refs/w05-row028-python.json" "$refs/w05-row028-rgb" CPU
node scripts/en01_browser.mjs replay $chrome $model .local/en01/w12-gpu $sdk "$refs/w12-python.json" "$refs/w12-rgb" GPU
```

```powershell
# Worktree RA-13, com requirements.txt e requirements-api-dev.txt provisionados.
$refs = ".local/ra13"
$web = "../en-01-ra-13/.local/en01"
$bundle = "models/stage5_1/rf_v1"
python scripts/live_pose_parity.py compare "$refs/w12-python.json" "$web/w12-cpu/web.json" --bundle $bundle --output "$web/w12-parity.json"
python scripts/live_pose_parity.py compare "$refs/w16-row024-python.json" "$web/w16-cpu/web.json" --bundle $bundle --fixture docs/examples/live_pose_w16-row024_v1.json --output "$web/w16-parity.json"
python scripts/live_pose_parity.py compare "$refs/w05-row028-python.json" "$web/w05-cpu/web.json" --bundle $bundle --fixture docs/examples/live_pose_w05-row028_v1.json --output "$web/w05-parity.json"
```

O SHA-512 publicado para o arquivo `tasks-vision-1.2.3.tgz` é `sha512-sxJyfhbN+EamexhaaCmUlw7v8vWWMum7VDsORe6d4c8Dk/xlI4qiIgoSw9cE9hpvYhVRRVLIA8y605FbqWkNeQ==`. `diagnostics.json` registra desempenho e scores para cada execução. Os registros científicos permanecem em `web.json`. O comparador usa CPU nos dois lados e devolve 0 para triagem aprovada no par, 2 para par sem aprovação e 1 para erro de entrada ou execução. Consulte o [schema do PR #40](https://github.com/rafaelmslima/ai-fitness-coach/blob/f324a02/docs/contracts/live_pose_v1.schema.json) e os [critérios da RA-13](https://github.com/rafaelmslima/ai-fitness-coach/blob/f324a02/docs/live_pose_parity.md).

## Evidências EN-01 para RA-13/RA-14

| Ensaio | Ambiente | Modelo / delegate | Evidência |
| --- | --- | --- | --- |
| Exportação original de Emanuel | Firefox 160, Linux declarado no UA, câmera 640×480 | Lite / GPU, SDK e WASM exatos desconhecidos | 144 poses exportadas com 33 landmarks por pose. `presence` e `visibility` numéricos no intervalo [0,1] em 4.752/4.752 pontos cada, 144/144 para cada índice. Mediana/P95 de inferência 24,00/26,85 ms entre poses gravadas. O FPS registrado foi 8,97, calculado pelo protótipo a partir do tempo de parede. |
| Controle de navegador | Chromium headless 157.0.8103.79 no Windows, câmera e SDK sintéticos | Modelo Full verificado, inferência substituída no controle | Passaram cenários de falha/permissão, cleanup, sessões novas, relógio duplicado, fallback, replay RGB exato e rejeição de RGB divergente. Sem resultado científico do SDK real. |
| Replay pareado Full | 360 PNGs disponíveis, três clipes autorizados de desenvolvimento | 1.2.3 fixado, CPU como referência e GPU separado | Pendente de provisionar o pacote SDK/WASM no ambiente local. Portanto, ainda não há divergência Web/Python medida para poses, nove features, 36 features, elegibilidade ou RF. |

O código oficial da tag Web 1.2.3 atribui `presence` quando a mensagem do landmark informa a propriedade. A tag Web 0.10.35 omitira `presence` na conversão. O relatório runtime mede as propriedades expostas ao JavaScript, inclusive a distinção entre ausente e presente com valor inválido. Não permite observar como o SDK tratou campos internos do protobuf. A amostra original confirma presença disponível em uma execução Lite/GPU. A cobertura do Full em CPU e a diferença entre CPU e GPU seguem sem medição pareada. [Conversor oficial v1.2.3](https://github.com/google-ai-edge/mediapipe/blob/v1.2.3/mediapipe/tasks/web/components/processors/landmark_result.ts) · [Conversor oficial v0.10.35](https://github.com/google-ai-edge/mediapipe/blob/v0.10.35/mediapipe/tasks/web/components/processors/landmark_result.ts)

O anexo original inclui apenas frames em que a pose foi detectada. O relógio gravado vinha de `performance.now()`. A estimativa original de zero perdas não comprova continuidade da fonte. O registro original não segue o envelope `header/samples` da RA-13. Cadência CFR, memória, câmera válida de 30 FPS e testes de dispositivo móvel ainda precisam de verificação com o código corrigido.

**Privacidade.** A inspeção autenticada do anexo do PR #41 confirmou 144 frames com landmarks corporais normalizados e mundiais e metadados de navegador. Trate o arquivo como sensível. Recomenda-se remover o link do PR, verificar as opções de revogação ou remoção do arquivo no GitHub e confirmar a inacessibilidade do URL após a ação. Apagar o link pode deixar o arquivo hospedado. O conteúdo foi analisado em memória e só as contagens agregadas entraram neste relatório.

**Testes executados.** `node --test tests/test_camera_protocol.mjs`, `node scripts/en01_browser.mjs smoke`, `python -m pytest -q -p no:cacheprovider` na composição local EN-01 + PR #40, `npm test` no frontend e `python -m pip check`. O teste de integração usa a versão oficial do schema via `RA13_LIVE_SCHEMA` quando a RA-13 está em uma worktree separada. Na validação local, pytest passou com 518 testes, Node com 10 e React com 18. O controle sintético passou no Chromium e pip check não apontou dependências quebradas. Os arquivos dos PRs permanecem separados.

**Conclusão técnica: inconclusivo para paridade e classificação ao vivo.** Emanuel deve medir os dispositivos e coletar o diagnóstico de fonte do código corrigido. Rafael deve rodar o replay Full, aplicar os critérios congelados, aumentar a diversidade de clipes e avaliar estabilidade das features por prefixo. Mesmo que os três pares iniciais passem, a quantidade de participantes/janelas ainda fica abaixo do critério de liberação. A RA-14 pode prosseguir em execução em sombra após revisão conjunta do contrato. A classificação ao vivo aguarda essas evidências.
