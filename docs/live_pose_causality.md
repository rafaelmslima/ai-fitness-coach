# RA-13 — Auditoria de contexto temporal

## Pergunta e método

A máscara de saltos do pipeline usa estatísticas da sequência disponível. Este ensaio mediu quanto o contexto muda as mesmas quatro janelas de 30 frames em cada traço. Foram analisados os 120 frames por clipe de w12 (agachamento, validação), w16 (rosca bíceps, treino) e w05 (polichinelo, treino), em Python e Web. Em cada par, os PNGs, a resolução, os índices, os PTS e o SHA-256 do modelo Full float16 conferiram. Ambos os runtimes foram 1.2.3 em CPU. O experimento usa as mesmas máscaras, as mesmas 36 colunas e o mesmo Random Forest congelado. Compare com o [procedimento de referência](live_pose_parity.md).

Cada sequência de landmarks é estimada uma vez, em modo VIDEO, do começo ao fim de seu clipe. Somente depois é recalculado o tratamento temporal. Isso isola mudanças nas features. Reiniciar o rastreador MediaPipe a cada bloco pode alterar a pose e exige outro teste.

| Contexto | O que está disponível para calcular a janela |
| --- | --- |
| Offline | Todos os 120 frames, com uma única referência inicial do tronco. |
| Prefixo crescente | Do primeiro frame até o final da janela, em 30, 60, 90 ou 120 frames. O cálculo conserva a âncora inicial e usa apenas o prefixo disponível. |
| Blocos independentes de 30 | Recalcula a âncora e a máscara dentro de cada bloco. A janela só é calculada depois de fechar o bloco. |
| Blocos independentes de 60 | Mesmo procedimento, com duas janelas por bloco. A primeira janela espera fechar o bloco de 60. |

Diferenças numéricas acima de `1e-12`, mudança de ausência de valor e troca de motivos de exclusão são relatadas separadamente. O ensaio compara máscaras estáticas, máscaras temporais XY, contagem de amostras válidas, valores, elegibilidade e previsão. É uma auditoria da estabilidade da representação, com os critérios de paridade Web/Python originais preservados.

## Resultado

Cada comparação abaixo contém 24 observações de janela (12 posições em dois runtimes). As observações dos dois runtimes e as janelas da mesma pessoa são relacionadas.

| Contexto contra offline | Máscara estática mudou | Máscara temporal XY mudou | Cobertura mudou | Alguma das 36 colunas mudou | Elegibilidade mudou | Previsão mudou |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Prefixo crescente | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 |
| Blocos independentes de 30 | 0/24 | 18/24 | 18/24 | 18/24 | 0/24 | 0/24 |
| Blocos independentes de 60 | 0/24 | 6/24 | 6/24 | 12/24 | 0/24 | 0/24 |

O resultado foi consistente nos três clipes e nos dois runtimes. As janelas afetadas tiveram **12 colunas alteradas**, as quatro estatísticas de distância entre tornozelos, deslocamento do quadril e velocidade vertical do quadril. A reinicialização troca a escala do tronco e invalida a derivada do primeiro frame na fronteira do bloco. Em blocos de 60, a segunda janela do segundo bloco mudou valores com a nova escala, mesmo com contagens iguais. Por exemplo, no agachamento Web a escala passou de 208,278 px para 214,772 px no frame 60, e o efeito prosseguiu na janela iniciada no frame 90.

Os prefixos coincidiram com o offline **nestes três clipes**. O teste sintético já registrado em RA-13 mostra que adicionar frames futuros pode mudar a primeira janela pela mediana/MAD do bloco. Os dois achados são compatíveis. O resultado de uma janela pode depender do contexto mesmo com o mesmo modelo e a mesma classificação.

## Reprodução local

O script só admite referências de desenvolvimento vinculadas à divisão congelada, em pares CPU com modelo, RGB e PTS verificados. As saídas detalhadas, sem coordenadas corporais, foram mantidas na pasta local ignorada `.local/ra13` com o sufixo `-web-cpu-causality.json`. O comando usa os registros gerados na EN-01 e o bundle já provisionado.

```powershell
$web = "../en-01-ra-13/.local/en01"
python scripts/live_pose_causality.py .local/ra13/w12-python.json "$web/w12-cpu/web.json" --bundle models/stage5_1/rf_v1 --output .local/ra13/w12-web-cpu-causality.json
```

Repita para w16 e w05 com `--fixture docs/examples/live_pose_w16-row024_v1.json` ou `--fixture docs/examples/live_pose_w05-row028_v1.json`, respectivamente, e os arquivos pareados correspondentes.

## Decisão

O prefixo crescente merece avaliação em mais trechos de desenvolvimento, especialmente com perda e saltos de movimento, antes de uma regra incremental. Blocos independentes mudam a representação observada e exigem validação própria mesmo quando a classe se mantém. Atrasar a emissão até o fim do bloco torna explícito o contexto usado. A análise ainda depende de cadência e latência medidas em captura física para selecionar qualquer operação ao vivo.
