# MM-Fit: exploração e inspeção local

Consultas às fontes oficiais em **14 e 15/11/2026**. Há **21 CSVs reais e o vídeo oficial w16**, com integridade verificada. Após a revisão do usuário, o [manifesto v2](manifests/w16_selection_v2.json) contém **três interiores aprovados e sete entradas pendentes**. A aprovação se limita aos três clipes parciais; não calibra globalmente as fronteiras do CSV nem valida contagens de repetições. O v1 foi preservado. O ZIP completo, outros vídeos e arrays não foram baixados.

## Fontes e evidências

| Fonte oficial | Evidência utilizada |
| --- | --- |
| [Site MM-Fit](https://mmfit.github.io/) | Modalidades, equipamentos, exercícios, referência científica e links de distribuição. |
| [Repositório oficial](https://github.com/KDMStromback/mm-fit) | Código de exemplo; não é o próprio conjunto de dados. |
| [EDA.ipynb](https://github.com/KDMStromback/mm-fit/blob/e4b6b7e1fff68e3d93130ed087d23593c9016c94/EDA.ipynb) | Organização, dimensões declaradas, nomes de arquivos, sessões, participantes e divisões sugeridas. |
| [utils/utils.py](https://github.com/KDMStromback/mm-fit/blob/e4b6b7e1fff68e3d93130ed087d23593c9016c94/utils/utils.py) | Leitura das quatro colunas dos rótulos e seleção por frame. |
| [utils/dataset.py](https://github.com/KDMStromback/mm-fit/blob/e4b6b7e1fff68e3d93130ed087d23593c9016c94/utils/dataset.py) | Nomes exatos de classes e tratamento de atividade em janelas. |
| [utils/plotting.py](https://github.com/KDMStromback/mm-fit/blob/e4b6b7e1fff68e3d93130ed087d23593c9016c94/utils/plotting.py) | Exemplos de acesso aos eixos de poses; visualização 3D com 17 pontos. |
| [Zenodo, versão v2](https://zenodo.org/records/7672767) | Lista de vídeos RGB, tamanhos, DOI e descrição da distribuição. |
| [API do Zenodo](https://zenodo.org/api/records/7672767) | Arquivos publicados, acesso aberto e licença declarada. |

Referência do código consultado: commit `e4b6b7e1fff68e3d93130ed087d23593c9016c94`, datado de 01/08/2021. O identificador e os tamanhos foram consultados pela API do GitHub. As páginas HTML estavam acessíveis; os endpoints JSON falharam na ferramenta de navegação e foram consultados diretamente por HTTPS, com leitura limitada a 2 MB por resposta.

## Fatos verificados: formatos e organização

O site descreve vídeo RGB-D sincronizado com sensores vestíveis e estimativas de pose. Trata-se de dados multimodais: medições diferentes da mesma atividade, com relógios/frequências distintos. Não é uma coleção organizada apenas como uma pasta por exercício. [Fonte: site](https://mmfit.github.io/).

O notebook exemplifica uma pasta `mm-fit/w00/` com `w00_labels.csv`, `w00_pose_2d.npy`, `w00_pose_3d.npy` e arquivos como `w00_sw_l_acc.npy`. A Etapa 2.2 confirmou esses caminhos no índice do ZIP distribuído. Apenas os CSVs foram extraídos; o conteúdo dos arrays ainda não foi inspecionado. [Fonte documental: EDA](https://github.com/KDMStromback/mm-fit/blob/master/EDA.ipynb); evidência local: `data/raw/mmfit_acquisition/2026-11-14/zip_catalog.json`.

| Conteúdo | Formato verificado nas fontes | Observação |
| --- | --- | --- |
| Acelerômetro, giroscópio e magnetômetro | `.npy`, dimensão declarada `(N, 5)` | Frame, timestamp e três coordenadas. |
| Frequência cardíaca | `.npy`, `(N, 3)` | Frame, timestamp e valor. |
| Pose 2D | `.npy`, `(2, N, 19)` | Coordenadas, amostras e frame mais 18 pontos. |
| Pose 3D | `.npy` | Dimensões conflitantes na documentação; verificar o arquivo real. |
| Anotações por série | `.csv` | Quatro campos posicionais, detalhados abaixo. |
| Vídeo RGB no Zenodo | `.mp4` | Nomes `w00_rgb.mp4` até `w20_rgb.mp4`. |

Dimensões dos arrays: [notebook](https://github.com/KDMStromback/mm-fit/blob/master/EDA.ipynb). Vídeos: [registro Zenodo](https://zenodo.org/records/7672767).

`N` representa amostras da modalidade; não deve ser presumido igual entre sensores. O frame é uma referência para alinhamento, não necessariamente o índice da linha de todos os arrays.

**Divergência 3D:** a tabela do EDA informa `(3, N, 33)`, enquanto o texto e o mapa de articulações mencionam 17 pontos. A função oficial de visualização também espera 17. Não escolhemos uma dimensão como verdade: o inspetor relata o `shape` observado sem atribuir nomes aos eixos. [EDA](https://github.com/KDMStromback/mm-fit/blob/master/EDA.ipynb), [visualização](https://github.com/KDMStromback/mm-fit/blob/master/utils/plotting.py).

## Sessões, participantes e divisão dos dados

O EDA relaciona **21 IDs de sessão, `w00`–`w20`, a 10 participantes, `0`–`9`**. Agrupando o mapeamento publicado:

```text
participante 0: w01,w03,w06,w08,w10,w14
participante 1: w02,w04,w07,w09,w11,w15
participante 2: w00,w05
participante 3: w12       participante 4: w13
participante 5: w16       participante 6: w17
participante 7: w18       participante 8: w19
participante 9: w20
```

A divisão sugerida no EDA e usada pelo script oficial de referência é:

```text
train:       01,02,03,04,06,07,08,16,17,18
val:         14,15,19
test:        09,10,11
unseen_test: 00,05,12,13,20
```

O grupo `unseen_test` é apresentado pelos autores para avaliação entre participantes. [EDA](https://github.com/KDMStromback/mm-fit/blob/master/EDA.ipynb), [divisões no código oficial](https://github.com/KDMStromback/mm-fit/blob/master/train_multimodal_ar.py). Esse código foi somente consultado, não executado nem incorporado ao projeto.

**Divergência de contagem:** a descrição do Zenodo diz 20 sessões, mas seu catálogo contém 21 MP4s. O inventário publicado concorda com os IDs do EDA; não corrigimos a descrição nem pressupomos o motivo da diferença. O total listado é aproximadamente 39,1 GB. [Fonte: Zenodo](https://zenodo.org/records/7672767).

Uma sessão é uma gravação de treino e pode conter várias séries/exercícios. Um participante pode ter várias sessões. Separar somente por vídeo não garante participantes diferentes: isso deverá orientar o protocolo de avaliação futuro.

## Anotações e localização das três classes

O leitor oficial usa CSV separado por vírgula, sem pular cabeçalho, na ordem:

| Posição | Interpretação verificada |
| --- | --- |
| 1 | Frame inicial da série, inteiro. |
| 2 | Frame final da série, inteiro. |
| 3 | Total de repetições da série, inteiro. |
| 4 | Nome da atividade. |

A seleção de trechos em `get_subset` usa limites de frame inclusivos. Isso descreve o código dos autores; ainda precisamos conferir a correspondência com os vídeos distribuídos. [Fonte: utils.py](https://github.com/KDMStromback/mm-fit/blob/master/utils/utils.py).

| Exercício do projeto | Rótulo exato no MM-Fit |
| --- | --- |
| Agachamento / squat | `squats` |
| Rosca bíceps / biceps curl | `bicep_curls` |
| Polichinelo / jumping jack | `jumping_jacks` |

O código oficial inclui dez exercícios e uma classe adicional `non_activity`, atribuída pelo carregador a janelas fora dos intervalos de atividade. Isso não comprova que `non_activity` esteja escrita nos CSVs. O contador de repetições retornado é associado à série. [Fonte: dataset.py](https://github.com/KDMStromback/mm-fit/blob/master/utils/dataset.py).

Para localizar registros, abra os CSVs efetivamente disponíveis e filtre a quarta coluna pelos nomes exatos acima. A Etapa 2.2 já confirmou registros reais, detalhados abaixo, sem assumir que toda sessão contenha todas as classes. A grafia `biceps_curl`, por exemplo, não será convertida silenciosamente para `bicep_curls`.

As fontes verificadas fornecem intervalo e contagem **por série**. Não foi confirmado um arquivo com o início/fim de **cada repetição**. Portanto, o total de uma série não pode ser usado como rótulo de contagem de cada janela menor, nem dividido uniformemente entre frames como se fossem eventos observados.

## Metadados pequenos: o que obter primeiro

A árvore oficial do GitHub contém os seguintes arquivos consultáveis separadamente:

| Arquivo | Tamanho informado pela API |
| --- | --- |
| `README.md` | 2.404 bytes |
| `utils/utils.py` | 5.106 bytes |
| `utils/dataset.py` | 4.903 bytes |
| `LICENCE.txt` | 1.073 bytes |
| `EDA.ipynb` | 1.461.727 bytes, incluindo saídas |

Esses arquivos são documentação/código de referência, **não anotações reais de séries**. Para obtê-los manualmente, abra os links oficiais e use a opção **Raw/Download** do GitHub; o notebook pode ser consultado no navegador sem executar suas células. Não é necessário clonar ou instalar o ambiente antigo dos autores. [Árvore consultada pela API](https://api.github.com/repos/KDMStromback/mm-fit/git/trees/master?recursive=1).

A API do Zenodo é um JSON consultável no navegador ou salvável manualmente como metadado de referência. Ela lista vídeos e licença; não contém rótulos por série. Não há CSVs, arrays ou arquivos de profundidade na lista de arquivos **desse registro**. Isso não nega sua existência em outras distribuições.

O botão de download do site aponta para [`mm-fit.zip`](https://s3.eu-west-2.amazonaws.com/vradu.uk/mm-fit.zip). Não encontramos nas páginas consultadas uma URL oficial de CSV individual. Entretanto, o servidor permite recuperar os membros do ZIP por **HTTP Range**, conforme a aquisição efetivamente executada abaixo. O inspetor continua exclusivamente local; a aquisição foi realizada por comandos pontuais com a biblioteca padrão do Python, sem adicionar dependências ou alterar seu código.

## Etapa 2.2: aquisição real sem download completo

### ZIP remoto verificado

O `HEAD` do objeto oficial retornou tamanho **1.742.309.258 bytes** (1,742 GB; aproximadamente 1,623 GiB), `Accept-Ranges: bytes` e `Last-Modified: Sun, 27 Dec 2020 20:23:44 GMT`. O teste `Range: bytes=0-0` retornou **206** e `Content-Range: bytes 0-0/1742309258`.

Identificadores observados:

```text
URL: https://s3.eu-west-2.amazonaws.com/vradu.uk/mm-fit.zip
ETag: "c72b4cb675f8947c448aa57622f86af3-102"
x-amz-version-id: siCk1n3EvPszsjcJsPsywP8ovDdgCW5U
```

Não há número de versão semântica confirmado para esse ZIP. Esses identificadores e a data representam o snapshot consultado. O ETag foi usado em `If-Match` para impedir a mistura de objetos diferentes durante a leitura. **Ele não foi tratado como MD5 do ZIP**: ETags de uploads multipartes não equivalem ao MD5 do arquivo completo. [Referência AWS](https://docs.aws.amazon.com/AmazonS3/latest/API/API_Object.html).

O índice contém **324 entradas** (incluindo diretórios), com extensões de arquivos `.csv` e `.npy`. O total descompactado declarado pelo índice é **3.789.427.169 bytes**. Não há MP4 nem arquivo cujo nome indique README, licença, copyright ou termos nessa listagem. Os dados de vídeo devem vir da distribuição separada do Zenodo.

### Como a extração parcial funcionou

1. Consultar os cabeçalhos do ZIP, sem ler o corpo completo.
2. Ler o final do ZIP e seu diretório central usando intervalos HTTP. O Python `zipfile` listou as entradas com nomes, tamanhos, métodos de compressão, offsets e CRCs. Essa consulta transferiu **33.626 bytes de corpo**.
3. Identificar as 21 entradas `.csv` a partir do índice real. O conjunto soma **17.265 bytes descompactados**; cada CSV tem entre 567 e 937 bytes.
4. Para cada entrada ainda ausente, ler seu cabeçalho local e somente os bytes comprimidos correspondentes, usando os offsets do índice. Descomprimir Deflate e conferir tamanho/CRC antes de aceitar o conteúdo.
5. Salvar os bytes originais, sem regravar o CSV por um parser. Os caminhos internos `mm-fit/wXX/wXX_labels.csv` foram preservados sob `data/raw/`.

As leituras foram limitadas a no máximo 1 MiB por requisição e 3 MiB por execução. Respostas diferentes de 206, intervalos inesperados ou mudança de ETag abortavam a operação, sem aceitar um download integral como alternativa. Houve uma desconexão transitória após dois CSVs; eles foram preservados e validados na retomada. A retomada precisou ler **8.024 bytes de corpo** do ZIP. Esses valores não são um total exato de todo o tráfego: a tentativa interrompida teve leituras adicionais não integralmente registradas, e cabeçalhos HTTP/metadados JSON não estão incluídos.

Limitações da solução: depende de acesso público ao objeto, suporte real a Range e manutenção do snapshot. Cada membro é uma unidade de compressão independente, por isso recuperar CSVs pequenos é barato; baixar um membro grande ainda pode exigir todos os seus bytes comprimidos. A existência de Range não torna um vídeo comprimido um conjunto de recortes prontos. CRCs de membros não validam o ZIP inteiro nem constituem assinatura dos autores. A operação utilizou a funcionalidade documentada de [Range/If-Match do S3](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html).

### Arquivos locais e proveniência

| Caminho local | Conteúdo e origem |
| --- | --- |
| `data/raw/mm-fit/w00/w00_labels.csv` até `data/raw/mm-fit/w20/w20_labels.csv` | 21 membros originais do ZIP oficial, sem alterações de bytes. |
| `data/raw/mmfit_acquisition/2026-11-14/zenodo_record_7672767.json` | Resposta original da API oficial: nomes, tamanhos, URLs, checksums esperados e licença do registro de vídeos. |
| `data/raw/mmfit_acquisition/2026-11-14/zip_catalog.json` | Registro gerado da listagem do ZIP e da identificação do snapshot; não é arquivo publicado pelos autores. |
| `data/raw/mmfit_acquisition/2026-11-14/acquisition_manifest.json` | Registro gerado de origem, tamanho e CRC/SHA-256 de cada CSV; hash e origem do JSON do Zenodo. |
| `data/raw/mmfit_acquisition/2026-11-14/range_requests_resumed.jsonl` | Registro incremental das leituras HTTP da retomada. |
| `data/raw/mmfit_acquisition/2026-11-14/video_availability.json` | Resultado dos HEADs dos dois vídeos candidatos; nenhum corpo de vídeo nessa consulta. |
| `data/raw/mmfit_acquisition/2026-11-14/video_range_support.json` | Teste de um byte de cada candidato para verificar Range; não contém vídeo utilizável. |
| `data/processed/mmfit_inspection/2026-11-14/labels_report.json` | Saída derivada de `inspect_csv`, com resumos das 21 sessões, registros alvo e comparação dos vídeos. |
| `data/processed/mmfit_inspection/2026-11-14/validation_report.json` | Resultado derivado das verificações de integridade, esquema e preservação dos CSVs. |

Os dados e os comprovantes locais continuam cobertos pelo `.gitignore`. Nenhum teste anterior foi apagado ou substituído. `requirements.txt` permanece com `pytest` e `numpy`; não foi instalada biblioteca de treinamento, vídeo ou interface.

**Integridade:** os 21 CSVs passaram em tamanho, CRC-32 contra o índice do ZIP e SHA-256 contra o manifesto de aquisição. O inspetor leu todos os registros nos modos genérico e MM-Fit, sem modificar os originais. Foram confirmadas **616 séries**, quatro campos por registro, inteiros válidos e intervalos não negativos/ordenados. Isso valida o formato e os bytes obtidos; não comprova a correção humana das anotações ou a sincronização com os MP4s. O SHA-256 foi calculado localmente, não comparado com uma assinatura/hash publicado pelos autores. O ZIP completo não foi baixado nem teve um hash integral calculado.

### Menor sessão útil e alternativa com três classes

Comparando os **21 CSVs reais** com os tamanhos publicados dos **21 vídeos individuais**, a menor sessão completa listada com pelo menos uma classe do MVP é **w19**. Para cobrir as três classes em uma única sessão, a menor opção listada é **w16**. Não se afirma que uma sessão completa seja o menor recorte temporal possível; nenhum recorte oficial separado foi identificado nas fontes consultadas.

| Sessão | CSV local | Vídeo (situação na Etapa 2.2) | Agachamento | Rosca bíceps | Polichinelo |
| --- | --- | --- | --- | --- | --- |
| `w19` | 705 bytes, 26 séries | `w19_rgb.mp4`: 415.360.385 bytes, 415,4 MB (396,1 MiB) | 3 séries / 30 repetições | 4 séries / 40 repetições | Nenhum registro |
| `w16` | 919 bytes, 33 séries | `w16_rgb.mp4`: 693.408.886 bytes, 693,4 MB (661,3 MiB) | 3 séries / 30 repetições | 3 séries / 30 repetições | 4 séries / 31 repetições |

As contagens são **anotadas nos CSVs**, não produzidas por um modelo nem recontadas visualmente. Na Etapa 2.2, o vínculo entre CSV e MP4 era apenas o ID de sessão. Na Etapa 2.3, somente `w16` foi baixado com autorização; a revisão de suas imagens e as limitações de alinhamento estão descritas adiante. `w19` continua sem vídeo local.

Em `w19`, as nove classes efetivamente anotadas são: `squats`, `pushups`, `dumbbell_shoulder_press`, `lunges`, `dumbbell_rows`, `situps`, `tricep_extensions`, `bicep_curls` e `lateral_shoulder_raises`. **Não há `jumping_jacks` nesse CSV.** No conjunto dos 21 CSVs, foram encontrados os dez exercícios descritos nas fontes, incluindo `jumping_jacks`.

Os sete registros de interesse do MVP em `w19` são:

| Registro CSV | Frame inicial | Frame final | Repetições anotadas | Atividade |
| --- | --- | --- | --- | --- |
| 1 | 1014 | 1510 | 10 | `squats` |
| 2 | 2469 | 2955 | 10 | `squats` |
| 3 | 3869 | 4343 | 10 | `squats` |
| 22 | 43830 | 44509 | 10 | `bicep_curls` |
| 23 | 45120 | 45761 | 10 | `bicep_curls` |
| 24 | 48102 | 48685 | 10 | `bicep_curls` |
| 25 | 49214 | 49838 | 10 | `bicep_curls` |

Por exemplo, a linha real `1014,1510,10,squats` delimita uma série anotada de agachamentos com dez repetições. Não são dez rótulos de frame nem dez intervalos individuais. Não convertemos esses limites em segundos antes de verificar os frames/timestamps do vídeo correspondente.

Hashes dos dois CSVs candidatos, também registrados no manifesto:

```text
w19_labels.csv
CRC-32: f54a2c25
SHA-256: b3e4467df3aaaa2349a0fdfc6bad8fb86e09858bbf3af3fa0bdeb5001ae60887

w16_labels.csv
CRC-32: 642ab48f
SHA-256: cb8bbff394f1321d39d8acd2770985ce83a4379e53770d020ff5c58fe7a1eeb5
```

### Vídeos: disponibilidade, integridade esperada e custo

Os dois endpoints oficiais retornaram **HEAD 200**, com `Content-Length` igual ao tamanho publicado e `Content-Disposition` com o nome esperado. Embora os HEADs não anunciassem `Accept-Ranges`, um GET limitado a `bytes=0-0` retornou **206**, o `Content-Range` correto e exatamente um byte para cada vídeo. Isso confirma suporte a intervalos nesses endpoints, sem validar o conteúdo integral ou criar uma amostra reproduzível de vídeo.

| Arquivo | URL de download individual oficial | MD5 publicado (w16 conferido na Etapa 2.3) |
| --- | --- | --- |
| `w19_rgb.mp4` | [Conteúdo no Zenodo](https://zenodo.org/api/records/7672767/files/w19_rgb.mp4/content) | `5d5f8dd6434deffba8842cfefe0101db` |
| `w16_rgb.mp4` | [Conteúdo no Zenodo](https://zenodo.org/api/records/7672767/files/w16_rgb.mp4/content) | `fb72897e28c1481a0ca93a0716b3e238` |

Versão do registro: **v2**, conforme o HTML oficial; identificador fixo `7672767` e DOI `10.5281/zenodo.7672767`. O campo `metadata.version` da resposta JSON estava ausente/nulo; não foi inventado um valor para ele. O `Last-Modified` observado nos endpoints de vídeo foi `Sat, 25 Apr 2026 05:37:16 GMT`, preservado nos comprovantes sem interpretá-lo como data de coleta.

| Opção | Vantagem | Limitação e armazenamento aproximado |
| --- | --- | --- |
| CSVs via Range + vídeo `w19` | Menor sessão completa publicada com alvo do MVP. | Aproximadamente 415,4 MB mais metadados; falta polichinelo nessa sessão. Requer autorização para o vídeo. |
| CSVs via Range + vídeo `w16` | Uma sessão com as três classes, confirmadas nos rótulos. | Aproximadamente 693,4 MB mais metadados; requer autorização. |
| ZIP completo + extração apenas de CSVs | Alternativa caso o servidor deixe de aceitar Range. | 1,742 GB temporários para o ZIP; somando `w19`, cerca de 2,158 GB. Desnecessário no estado atual. |
| ZIP completo + todos os arrays descompactados + `w19` | Dados multimodais completos mais um vídeo. | Cerca de 5,947 GB mantendo ZIP, conteúdo extraído e vídeo. Fora da amostra mínima. |
| Pedir CSVs/recorte específico aos autores | Pode evitar o download de uma sessão inteira. | Disponibilidade, prazo, licença e tamanho do recorte dependem de resposta; não foram confirmados. |

MB/GB acima são decimais; MiB/GiB usam potências de 1024. O catálogo inteiro de vídeos soma **39.109.960.473 bytes** (39,11 GB) e não é necessário para esta validação. Não há estimativa de custo financeiro ou tempo de download, pois dependem da conexão e de suas condições. Até a Etapa 2.2 não houve download volumoso; a Etapa 2.3 obteve somente o vídeo `w16`, explicitamente autorizado.

## Etapa 2.3: vídeo real, decodificação e revisão das anotações

### Aquisição autorizada e compatibilidade

Em **15/11/2026**, a API do registro [Zenodo 7672767](https://zenodo.org/records/7672767) foi consultada novamente e confirmou:

```text
Arquivo: w16_rgb.mp4
URL: https://zenodo.org/api/records/7672767/files/w16_rgb.mp4/content
Tamanho: 693408886 bytes
MD5 publicado e observado: fb72897e28c1481a0ca93a0716b3e238
SHA-256 local: 4fcd63e9d4b0a0758841224b9c45391c4ba02d9093aafc65232ab67975191966
Registro: 7672767, v2 conforme HTML
Licença declarada dos vídeos: CC BY 4.0
Destino: data/raw/mm-fit/w16/w16_rgb.mp4
```

O download usou **83 blocos**, de no máximo 8 MiB. Cada resposta foi validada como HTTP 206, com `Content-Range` e tamanho compatíveis com o intervalo solicitado. O estado dos blocos e seus hashes foi salvo para permitir retomada de um `.part`; nesta execução não foi necessário simular uma interrupção. O nome final só foi atribuído depois da validação de tamanho e MD5. O vídeo e os 21 CSVs voltaram a ter seus hashes conferidos após gerar as prévias, sem alterações. Nenhum outro MP4, ZIP ou array foi obtido.

Foi instalado somente **`opencv-python==5.0.0.93`**, após verificar no [PyPI](https://pypi.org/project/opencv-python/) que o wheel `opencv_python-5.0.0.93-cp37-abi3-win_amd64.whl` é aceito pelas tags do Python 3.14.7 desta máquina. `abi3` indica uso da ABI estável; o nome `cp37` não limita esse wheel apenas ao Python 3.7. A importação foi validada e reportou `cv2.__version__ == '5.0.0'`, com backend FFmpeg disponível. Não foram instalados MediaPipe, Streamlit, scikit-learn ou componentes de GPU.

A resposta original da API, a consulta do PyPI e a checagem de compatibilidade estão em `data/raw/mmfit_acquisition/2026-11-15/`. `w16_download_state.json` registra o progresso e `w16_video_manifest.json` registra a aquisição concluída e verificada. O SHA-256 é calculado localmente; o hash comparado com o publicado pelos autores é o MD5.

### Metadados e auditoria técnica observados

| Propriedade | Resultado |
| --- | --- |
| Backend | FFmpeg, via OpenCV 5.0.0 |
| FPS reportado | 30,0 |
| Resolução | 1280 × 720 |
| Frames reportados e efetivamente decodificados | 81.640 em ambos os casos |
| Duração nominal `quantidade / FPS` | 2721,333333 s = 45 min 21,33 s |
| Timestamp do primeiro frame reportado | 0 ms |
| Timestamp do último frame reportado | 2.721.300 ms = 2721,3 s |
| Passo entre timestamps | Aproximadamente 33,333333 ms |
| Passos repetidos ou regressivos | Zero |
| Maior resíduo entre timestamp relativo e `índice / 30` | Aproximadamente `4,66e-10` ms, compatível com arredondamento numérico |
| Amostras guardadas na leitura sequencial | 72, incluindo primeiro/último frame |
| Quadros das folhas de contato comparados por hash com leitura sequencial | 70/70 idênticos |

Esses resultados demonstram consistência do vídeo **como apresentado pelo backend**. Não demonstram que o relógio ou os IDs usados para produzir o CSV tenham a mesma origem ou escala. O último frame começa em 2721,3 s; sua duração nominal de 1/30 s explica a diferença para a duração total.

### Intervalos reais das classes do MVP em w16

Os limites abaixo são **os inteiros originais do CSV**, sem correções:

| Registro | Classe | Início | Fim | Repetições anotadas |
| --- | --- | --- | --- | --- |
| 1 | `squats` | 3772 | 4438 | 10 |
| 2 | `squats` | 5819 | 6385 | 10 |
| 3 | `squats` | 7413 | 7950 | 10 |
| 24 | `bicep_curls` | 60804 | 61420 | 10 |
| 25 | `bicep_curls` | 63421 | 64136 | 10 |
| 26 | `bicep_curls` | 66033 | 66793 | 10 |
| 30 | `jumping_jacks` | 76070 | 76109 | 1 |
| 31 | `jumping_jacks` | 76490 | 76838 | 10 |
| 32 | `jumping_jacks` | 78177 | 78527 | 10 |
| 33 | `jumping_jacks` | 80046 | 80400 | 10 |

Foram geradas folhas de contato com cinco pontos internos de cada intervalo, mais contexto nominal de um segundo antes/depois. A hipótese testada foi **`índice_video = frame_CSV`**, origem zero e deslocamento zero. Todos os índices ficaram dentro dos limites do vídeo. O relatório automático mantém essa hipótese marcada como **não verificada**, mesmo quando as prévias são geradas; a revisão visual tem registro separado.

### Correspondência observada e limites da sincronização

A inspeção visual das amostras confirmou agachamentos, flexão alternada dos braços com halteres e abertura/fechamento de braços/pernas nos trechos internos selecionados. Isso fornece **um exemplo real de cada classe**, com arquivo de origem íntegro e extração de frames conferida.

Entretanto, o mapeamento direto não foi validado como exato para todas as fronteiras:

- **Agachamento, registro 1:** no contexto amostrado, a pessoa está ereta no índice 3770 e já desce no 3785. O início anotado 3772 fica próximo desse começo visível. Isso não identifica o primeiro frame exato da ação.
- **Rosca bíceps, registro 24:** há flexão com halteres nos índices 60765/60774, anteriores ao início anotado 60804. Nos índices 61400/61420, próximos ao fim anotado, a pessoa já se inclina para apoiar os halteres. O intervalo inclui transição e não delimita apenas a execução.
- **Polichinelo curto, registro 30:** o contexto ampliado mostra abertura/fechamento em torno dos índices **75980–76010**, anteriores ao intervalo anotado **76070–76109**. Nas amostras densas desse último intervalo, predominam postura em pé e movimento das mãos. Esse registro curto não deve ser tratado como um positivo temporalmente validado sem revisão adicional.

Essas diferenças são maiores que a diferença de um frame entre bases zero e um. **Não foi estabelecido um deslocamento constante ou fator de escala**, nem identificada a causa. Deriva temporal/escala, imprecisão da anotação e diferenças de referência/exportação são hipóteses a investigar, não descobertas confirmadas. Os instantes visualmente citados são amostras, não fronteiras reanotadas. Nenhuma correção foi aplicada aos originais.

O estado correto é: **classes dos exemplos internos confirmadas; sincronização exata global ainda não resolvida**. Também foi observado que partes da cabeça e das mãos elevadas podem sair pelo limite superior da imagem, o que precisará ser considerado na futura extração de pose.

### Prévias, relatórios e reprodução

Os clipes são derivados de **4 segundos / 120 frames**, em **480 × 270**, sem áudio, com texto de classe/índice e recompressão. São prévias visuais; não substituem o original e não são resultados de classificação.

| Classe | Registro de referência | Índices reais extraídos do vídeo | Arquivo derivado |
| --- | --- | --- | --- |
| `squats` | 1 | 4105–4224 | `previews/squats_preview.mp4` |
| `bicep_curls` | 24 | 61112–61231 | `previews/bicep_curls_preview.mp4` |
| `jumping_jacks` | 31 | 76664–76783 | `previews/jumping_jacks_preview.mp4` |

Os caminhos acima são relativos a `data/processed/w16_video/2026-11-15/`. Essa pasta também contém:

- `video_report.json`: metadados, todos os intervalos alvo, timestamps, hashes amostrados e resultados das buscas de frames.
- `alignment_review.json`: observações visuais, hipóteses não resolvidas, evidências e auditoria de preservação dos originais.
- `preview_manifest.json`: origem, atribuição aos autores, licença do vídeo, alterações realizadas e tamanhos/hashes dos 11 derivados (3 clipes, 3 folhas de contato, uma por classe, e 5 folhas de fronteiras).
- `validation_report.json`: versões instaladas, resultado final dos testes, integridade dos derivados e confirmação de que somente o vídeo-fonte autorizado está local.
- `boundaries/`: contextos mais densos que sustentam as observações de sincronização acima.

O novo `scripts/inspect_video.py` funciona somente com arquivos locais. Metadados e anotações, sem presumir alinhamento:

```powershell
.\.venv\Scripts\python.exe scripts/inspect_video.py data/raw/mm-fit/w16/w16_rgb.mp4 --labels data/raw/mm-fit/w16/w16_labels.csv
```

Comando usado para a auditoria real e as prévias, com hipótese explícita:

```powershell
.\.venv\Scripts\python.exe scripts/inspect_video.py data/raw/mm-fit/w16/w16_rgb.mp4 --labels data/raw/mm-fit/w16/w16_labels.csv --annotation-origin 0 --scan --previews data/processed/w16_video/2026-11-15/previews --report data/processed/w16_video/2026-11-15/video_report.json
```

`--scan` decodifica o vídeo inteiro e pode demorar vários minutos em CPU; o script exibe progresso na saída de erro a cada 10 mil frames, mantendo JSON na saída padrão. O relatório e a pasta de prévias devem ser **novos**: o script recusa sobrescrever resultados existentes. Para repetir o comando, escolha outros caminhos de saída. `--annotation-origin 1` e `--offset-frames` permitem inspecionar outras hipóteses, mas não as transformam em calibração confirmada e não corrigem possíveis diferenças de escala.

### Conceitos usados e conversão em tempo

Um **frame** é uma imagem da sequência. **FPS** é a quantidade de frames apresentados por segundo. Neste arquivo, 30 FPS correspondem nominalmente a 1/30 s por frame, cerca de 33,33 ms.

Para um índice **do próprio vídeo**, baseado em zero e com cadência constante conhecida, o tempo relativo é `t = índice_video / FPS`. Aqui o primeiro timestamp reportado é zero; o índice 300 corresponde a 10 s. Para um índice CSV, é preciso antes conhecer o mapeamento. Se fosse confirmado apenas um deslocamento, seria `índice_video = frame_CSV - origem_CSV + deslocamento`. Se houver deriva, essa fórmula simples pode ser insuficiente. Em vídeo de cadência variável, devem ser usados os timestamps dos frames em vez de dividir por um FPS médio.

É necessário verificar isso antes de treinar porque um erro temporal pode atribuir o rótulo de exercício a repouso ou transição, cortar repetições e contaminar as métricas. A boa correspondência do interior de uma série não comprova que seus dois limites estejam corretos.

### Testes e resultado desta etapa

`tests/test_inspect_video.py` acrescentou 17 casos aos 27 existentes, usando vídeo AVI/MJPG sintético de 20 frames a 10 FPS e CSVs minúsculos. Eles cobrem metadados, conversão em tempo, parâmetros inválidos, origens/deslocamentos explícitos, limites, leitura sequencial versus busca, clipes decodificáveis, preservação do original, erros e execução direta da CLI. Não são dados artificiais usados como substitutos do MM-Fit.

A suíte final teve **44 testes aprovados em 1,80 s**. Separadamente, o vídeo real teve seus **81.640 frames decodificados**, as 70 imagens de contato coincidiram por hash com a sequência, os três clipes tiveram **120 frames efetivamente decodificados cada**, o MD5 original permaneceu correto e os 21 CSVs mantiveram seus SHA-256 anteriores. O `pip check` não encontrou dependências quebradas. Os rótulos de classe e os problemas de fronteira foram revisados visualmente; a quantidade de repetições não foi recontada.

## Etapa 2.4: auditoria reproduzível e seleção pendente de decisão humana

### Entrega e separação das responsabilidades

- [Manifesto de seleção v1](manifests/w16_selection_v1.json): arquivo leve, separado dos CSVs brutos, com origem/hashes, intervalos originais, candidatos, status, justificativas e campos de revisão humana.
- [Relatório HTML local de revisão](../data/processed/w16_temporal_audit/v1/review.html): documento estático, sem aplicação/classificador ou aprovação automática. Abrir no navegador local; imagens e vídeo são locais, sem recursos externos.
- `src/data/selection.py`: regras do manifesto, comparação com as anotações e função `approved_segments` para consultar somente decisões humanas aprovadas.
- `scripts/review_alignment.py`: prepara imagens/rascunho, gera o relatório e valida fontes/manifesto.
- `tests/test_selection.py`: testes de consistência, preservação, decisões humanas e contagens parciais.

O manifesto fica em `docs/manifests/` para poder ser versionado junto ao código quando o Git for inicializado. As imagens e registros volumosos ficam em `data/processed/w16_temporal_audit/v1/`, cobertos pelo `.gitignore`. O rascunho automático foi preservado como `generated_manifest.json`; o manifesto v1 acrescenta observações amostradas do assistente, sem preencher decisões humanas. Os CSVs e o MP4 não foram editados.

### Protocolo executado

Foram incluídos todos os dez registros alvo de w16: **1, 2, 3, 24, 25, 26, 30, 31, 32 e 33**, sem descartar silenciosamente o registro duvidoso.

Para cada fronteira, foram amostrados quatro segundos nominais antes/depois, em passos de 15 frames (0,5 s neste vídeo), além do índice da fronteira e seus vizinhos de um frame. Também foram amostrados cinco pontos do interior original e, quando possível, cinco pontos de uma janela central candidata. O número CSV é usado apenas como endereço de inspeção por hipótese de identidade; isso **não declara a origem/escala calibradas**.

Resultado: **447 índices únicos lidos**, com posição/timestamp/hash registrados em `review_samples.json`, e **39 folhas JPEG**. Houve inspeção visual amostrada pelo assistente das 20 folhas de fronteira e das nove folhas de candidatos. Não houve reanotação contínua frame a frame, recontagem de repetições ou decisão humana.

Uma janela central de 120 frames (quatro segundos) só é sugerida quando o intervalo original tem pelo menos 240 frames, deixando margem. Essa regra geométrica reduz exposição às fronteiras; **não aprova a classe nem prova sincronização**. O registro 30 tem 40 frames e não recebeu candidato de quatro segundos.

### Intervalos e avaliação observada

Os frames candidatos abaixo são índices do vídeo, baseados em zero e inclusivos, propostos sob a hipótese de identidade apenas para revisão. **Todos têm status `pending_human`; todos os frames revisados estão `null`.**

| Registro | Exercício | Frames originais CSV | Candidato parcial | Avaliação do assistente |
| --- | --- | --- | --- | --- |
| 1 | `squats` | 3772–4438 | 4045–4164 | Interior compatível; fronteiras próximas de transições visíveis. |
| 2 | `squats` | 5819–6385 | 6042–6161 | Interior compatível; já há descida perto do início anotado. |
| 3 | `squats` | 7413–7950 | 7622–7741 | Interior compatível; limites exatos pendentes. |
| 24 | `bicep_curls` | 60804–61420 | 61052–61171 | Flexão antes do início; apoio de halteres perto do fim. |
| 25 | `bicep_curls` | 63421–64136 | 63719–63838 | Mesmo tipo de transição nas fronteiras; interior compatível. |
| 26 | `bicep_curls` | 66033–66793 | 66353–66472 | Mesmo tipo de transição nas fronteiras; interior compatível. |
| 30 | `jumping_jacks` | 76070–76109 | Nenhum | `doubtful_alignment`: movimento no contexto anterior; revisão prioritária. |
| 31 | `jumping_jacks` | 76490–76838 | 76604–76723 | Interior compatível; movimento já ocorre antes do início anotado. |
| 32 | `jumping_jacks` | 78177–78527 | 78292–78411 | Interior compatível; fim inclui postura ereta/movimento de mãos. |
| 33 | `jumping_jacks` | 80046–80400 | 80163–80282 | Interior compatível; fronteiras requerem revisão. |

Esses candidatos diferem das prévias da Etapa 2.3: agora a janela de quatro segundos é **centrada** no intervalo, em vez de começar no ponto médio. Não são séries completas. `original_repetitions` preserva o valor do CSV apenas como contexto; **`selection_repetitions` é `null` em todas as entradas**. Não se presume que cada janela contenha dez repetições, nem se divide a contagem original proporcionalmente pela duração.

### Deslocamento, escala ou imprecisão: o que a evidência permite dizer

As folhas novas reforçam o padrão observado na Etapa 2.3. Por exemplo, os agachamentos iniciais apresentam mudança de postura junto às fronteiras. Na rosca do registro 24, os índices 60759/60774 já mostram flexão antes de 60804, e 61390/61420 mostram apoio dos halteres. No registro 30, os índices 75980/75995 mostram abertura antes de 76070; as amostras do intervalo original mostram principalmente postura ereta e mãos em movimento. Nas séries longas de polichinelos, há abertura antes dos inícios anotados e postura ereta perto dos fins.

Há motivo para investigar **diferença de referência ou deriva/escala**, além de **imprecisão nas fronteiras**, mas não para escolher uma correção. Os exercícios aparecem em blocos diferentes do treino: tipo de exercício, estilo de anotação e posição temporal mudam juntos. Sem marcadores correspondentes do mesmo evento, definidos consistentemente, esse padrão não separa essas hipóteses. Timestamps uniformes do MP4 não comprovam a cadência ou origem usadas no CSV.

Por isso, `mapping.csv_origin`, `mapping.offset_frames` e `mapping.scale` permanecem **`null`**, com estado `unresolved`. Nenhum valor foi ajustado ou aplicado. A versão 1 do validador recusa preencher uma correção global sem outro protocolo de calibração. O registro 30 ficou duvidoso, sem ser apagado ou automaticamente declarado incorreto: pode haver associação temporal inadequada sob a hipótese usada.

Para testar deslocamento constante versus mudança de escala posteriormente, será necessário registrar correspondências humanas de eventos bem definidos em momentos distintos da sessão e verificar se uma transformação explica também pontos que não foram usados para propô-la. Não ajustar uma reta a limites vagos como se fossem medições exatas.

### Decisões humanas e porta para extração de poses

Estado inicial do v1: **10 pendentes, 0 aprovados, 0 rejeitados, 9 candidatos**. Nesse snapshot, `approved_segments` retorna lista vazia. Após a decisão humana registrada no v2, retorna as três entradas descritas abaixo. Validação de formato não é aprovação visual.

Para avançar com pouco retrabalho, priorizar os candidatos **w16-row001**, **w16-row024** e **w16-row031**, um de cada classe. Uma pessoa deve conferir o trecho completo correspondente no vídeo e suas imagens, decidir se o interior contém o exercício e registrar uma decisão numa cópia versionada do manifesto. Não é necessário resolver toda a sessão para começar uma extração exploratória restrita a interiores explicitamente aprovados.

Uma aprovação exige `status: approved_human`, `assessment: reliable_interior`, `usable_for_pose: true` e revisor, data com fuso e motivo em `human_review`. Se houver frames realmente revisados, preencher `revised_video_frames` e `revision_justification`; o original fica preservado. Uma rejeição usa `rejected_human`, com revisor/data/motivo e `usable_for_pose: false`. Não preencher esses campos apenas para passar no teste: eles registram uma decisão real.

Esta versão trata somente de **seleções parciais**. Mesmo com aprovação, o alvo de repetições permanece `null`; validar séries completas e contagens exigirá outro escopo. O registro curto 30 e todas as fronteiras exatas continuam exigindo revisão/calibração antes de serem usados como referência temporal precisa.

Para iniciar MediaPipe em uma próxima etapa: aprovar ao menos os três interiores prioritários; validar novamente manifesto e hashes; confirmar compatibilidade da versão a instalar com Python 3.14; definir saída com ID da seleção, índice do vídeo, timestamp, coordenadas e visibilidade dos pontos; e tratar cabeça/mãos fora do enquadramento sem fabricar pontos válidos. Não foi instalado nem implementado MediaPipe nesta etapa. Separação por participante continua necessária para uma futura avaliação de ML.

### Revisão humana recebida e manifesto v2

O usuário confirmou os três clipes candidatos apresentados separadamente: agachamento reconhecível e em execução, rosca bíceps em execução e bem visível, e polichinelo reconhecível, com as mãos momentaneamente fora do enquadramento quando elevadas.

As decisões foram registradas em [w16_selection_v2.json](manifests/w16_selection_v2.json), preservando o v1 e seus hashes de origem. Como não foi fornecido nome, a autoria foi registrada como usuário desta conversa. O timestamp identifica o registro da decisão; o instante exato em que cada clipe foi assistido não foi informado.

| Entrada aprovada | Exercício | Índices do vídeo, inclusivos | Duração |
| --- | --- | --- | --- |
| `w16-row001` | `squats` | 4045–4164 | 4 s |
| `w16-row024` | `bicep_curls` | 61052–61171 | 4 s |
| `w16-row031` | `jumping_jacks` | 76604–76723 | 4 s |

Estado v2 validado: **3 aprovados, 7 pendentes, 0 rejeitados**. `approved_segments` retorna somente essas três seleções, somando **360 frames / 12 s**, todas sem alvo de repetições. `revised_video_frames` e os parâmetros globais de mapeamento continuam `null`: o usuário aprovou os interiores candidatos, sem reanotar as séries originais.

A saída temporária das mãos foi registrada em `pose_limitations` e na justificativa humana do polichinelo. A extração posterior deve conservar indicadores de confiança/visibilidade e marcar pontos não observáveis como ausentes/inválidos, sem apresentá-los como observações confiáveis. Essa ressalva não foi convertida em rejeição: o usuário explicitamente considerou o movimento reconhecível.

Os clipes exatos revisados estão em `data/processed/w16_temporal_audit/v1/human_review_clips/`, com 120 frames cada e um manifesto próprio de origem/hashes. O [relatório v2](../data/processed/w16_temporal_audit/v2/review.html) reutiliza as evidências preservadas do v1; os textos PENDING HUMAN nas imagens são o estado histórico da geração, enquanto a decisão atual está no manifesto v2. A validação das três decisões/fontes está em `data/processed/w16_temporal_audit/v2/validation_report.json`.

Para o primeiro teste exploratório de MediaPipe, não é necessário aprovar as outras sete entradas. O trabalho restante é técnico: verificar compatibilidade/instalação, definir o formato dos pontos e máscaras de ausência e executar somente os três interiores aprovados. Não foi instalado nem executado MediaPipe ao registrar essas decisões.

```powershell
.\.venv\Scripts\python.exe scripts/review_alignment.py validate --manifest docs/manifests/w16_selection_v2.json
```

### Reprodução e testes

Na raiz do projeto, gerar um **novo** conjunto de materiais e um **novo** rascunho (trocar `v1` por outra versão para não sobrescrever a revisão existente):

```powershell
.\.venv\Scripts\python.exe scripts/review_alignment.py prepare --video data/raw/mm-fit/w16/w16_rgb.mp4 --labels data/raw/mm-fit/w16/w16_labels.csv --session w16 --window-seconds 4 --context-seconds 4 --step-frames 15 --output data/processed/w16_temporal_audit/v1 --manifest docs/manifests/w16_selection_v1.json --expected-md5 fb72897e28c1481a0ca93a0716b3e238
```

O comando gera propostas pendentes. As observações do assistente presentes no v1 são registros visuais adicionados depois da geração; não são uma detecção automática de movimento. Para renderizar um relatório a partir do manifesto, usar um destino HTML novo:

```powershell
.\.venv\Scripts\python.exe scripts/review_alignment.py report --manifest docs/manifests/w16_selection_v1.json --output data/processed/w16_temporal_audit/v1/review.html
.\.venv\Scripts\python.exe scripts/review_alignment.py validate --manifest docs/manifests/w16_selection_v1.json
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --tb=short
```

`validate` pode ser repetido e não grava aprovações. Confere hashes, metadados do vídeo, todas as entradas alvo contra o CSV e presença dos materiais. O relatório também verifica as fontes antes de renderizar. As saídas são recusadas se já existirem ou se estiverem em `data/raw/`. Não há acesso à rede nesses comandos.

Resultado final: **71 testes passaram em 2,49 s**, preservando os 44 anteriores e acrescentando 27 casos. Cobrem janelas centrais, intervalos/IDs/caminhos inválidos, alterações nas anotações, correções globais não calibradas, aprovação humana incompleta, datas sem fuso, contagem indevida em seleção parcial, geração/escape do HTML, execução da CLI e preservação dos arquivos. Os testes de vídeo usam arquivos sintéticos minúsculos e não substituem o MM-Fit. `pip check` passou, sem novas dependências.

### Conceitos: alinhamento, ruído e dados derivados

**Alinhamento temporal** é relacionar o mesmo instante/evento entre o vídeo e as anotações. Um erro constante pode deslocar todos os eventos; uma diferença de escala pode produzir desvio que varia com o tempo; fronteiras humanas também podem ser aproximadas. São hipóteses distintas e devem ser verificadas.

**Ruído nos rótulos** ocorre quando a informação usada como alvo não corresponde adequadamente ao exemplo, por exemplo selecionar uma transição como se fosse execução contínua. Uma postura ereta entre repetições é normal e, isoladamente, não prova erro: é necessário observar a sequência e definir a regra de anotação. No aprendizado supervisionado, alvos inadequados podem ensinar associações erradas e distorcer a avaliação, mesmo quando o algoritmo está implementado corretamente.

**Dados brutos** preservam a evidência e permitem refazer análises; **dados processados** registram sugestões, recortes e decisões sem substituir essa evidência. A separação, os hashes e as versões do manifesto permitem explicar de onde cada exemplo veio e desfazer uma decisão de seleção sem modificar o MM-Fit original.

## Etapa 3.1: extração exploratória de poses

Execução local em 15/11/2026, restrita aos três interiores aprovados em `docs/manifests/w16_selection_v2.json`. O v1 e o v2 foram preservados byte a byte. MediaPipe Tasks Pose Landmarker **1.2.3**, modelo oficial **Full float16**, CPU, modo **VIDEO**, uma pose por frame. O modelo foi obtido do link oficial (9.398.198 bytes), não é um classificador treinado neste projeto. Origem, geração HTTP, licença Apache 2.0 da ficha do modelo e SHA-256 constam no [recibo](models/pose_landmarker_full_official.json). Fonte e condições de uso dos dados MM-Fit continuam separadas.

O ambiente Python 3.14.7 executou a inferência real. `opencv-python` foi substituído por `opencv-contrib-python==5.0.0.93`, na mesma versão, porque MediaPipe exige essa distribuição; somente uma variante fornece `cv2`. NumPy 2.5.4 e pytest 9.2.0 foram mantidos. Dependências transitivas e versões completas estão no relatório; instalação e testes são explicados em [pose_extraction.md](pose_extraction.md).

### Resultados numéricos observados

Execução final: [run_metadata.json](../data/processed/poses/w16/mediapipe_full_run03/run_metadata.json). Ela contém 360 frames, **33 landmarks de imagem e 33 mundiais por frame**, scores de visibilidade/presença e proveniência. Não houve frame sem pose nem campo numérico ausente nesta amostra; o esquema e os testes também cobrem essas condições quando ocorrerem. Não houve treinamento nem associação de contagens originais aos trechos.

| Seleção | Frames originais inclusivos | Processados | Com pose | Sem pose | Tempo do trecho / inferência |
| --- | --- | ---: | ---: | ---: | --- |
| w16-row001 — squats | 4045–4164 | 120 | 120 (100%) | 0 | 5,91 s / 3,78 s |
| w16-row024 — bicep_curls | 61052–61171 | 120 | 120 (100%) | 0 | 5,59 s / 3,78 s |
| w16-row031 — jumping_jacks | 76604–76723 | 120 | 120 (100%) | 0 | 5,31 s / 3,75 s |

Tempo total medido da extração, geração de saídas e conferência posterior de hashes: **17,92 s**; não inclui a instalação/download ou a validação inicial das fontes. Varia com máquina e cache; não é um benchmark geral. A execução final ocupa aproximadamente **12,3 MB**. As execuções exploratórias anteriores `run01` e `run02` também foram preservadas; para revisão, use `run03`, com legendas fora da imagem e folhas temporais mais densas.

Visibilidade mínima observada, **esquerda/direita**, arredondada a três casas. Valores próximos a 1 não são certificação de posição correta:

| Pontos | squats | bicep_curls | jumping_jacks |
| --- | --- | --- | --- |
| Ombros | 1,000 / 1,000 | 1,000 / 0,999 | 0,998 / 0,998 |
| Cotovelos | 0,988 / 0,938 | 0,966 / 0,793 | 0,991 / 0,918 |
| Punhos | 0,982 / 0,953 | 0,948 / 0,900 | 0,966 / 0,934 |
| Quadris | 1,000 / 1,000 | 0,999 / 1,000 | 0,998 / 0,999 |
| Joelhos | 0,993 / 0,986 | 0,997 / 0,994 | 0,978 / 0,982 |
| Tornozelos | 0,984 / 0,976 | 0,993 / 0,994 | 0,938 / 0,961 |

O limiar descritivo é **0,5**. Não houve score de visibilidade abaixo desse limiar em nenhum dos três trechos. Em jumping_jacks houve **um** score de presença abaixo de 0,5: landmark 31 (`left_foot_index`), frame **76689**, presença **0,424**. Nos outros dois trechos não houve presença abaixo do limiar. Pontos/scores brutos foram preservados, sem preenchimento, clipping ou exclusão.

Há evidências que exigem cuidado apesar dos scores altos:

- **Squats:** a projeção de `left_foot_index` (31) ficou fora de [0,1] em X/Y nos **120 frames**. Isso descreve a previsão geométrica, não comprova que o pé real esteja invisível. Frames **4045, 4046, 4047** foram destacados automaticamente para revisão. A folha temporal permite ver agachamento e retorno; não aprova a precisão do pé.
- **Bicep_curls:** nenhum ponto projetado fora da imagem, nenhum score abaixo de 0,5 e nenhum campo ausente. Nas amostras visuais, braços alternam flexão/extensão e a sobreposição acompanha o corpo de forma plausível. Não houve frame sinalizado pela heurística; isso não significa ausência de erros. Início/meio/fim e 12 amostras temporais continuam disponíveis para revisão.
- **Jumping_jacks:** pelo menos um ponto fora da imagem em **120 frames**; punho esquerdo em **37/120**, direito em **28/120**; indicador esquerdo em **42**, direito em **40**. Cabeça e extremidades também têm projeções fora do quadro. Frames **76719, 76682, 76683** foram destacados por quantidade de pontos sinalizados; o frame **76689** é adicionalmente relevante pelo score baixo de presença do pé. Nas amostras visuais, as mãos levantadas saem do enquadramento, em consonância com a limitação humana já registrada no v2. Não conectar pontos fora da imagem evita desenhar membros inventados na prévia; suas estimativas permanecem nas saídas brutas.

A inspeção visual do assistente usou as três folhas temporais e o frame 76719. É uma observação das amostras, **não aprovação humana da extração** nem medição de erro contra landmarks de referência. Os metadados mantêm `preview_review_status=pending_human`. Não alteramos o status do manifesto v2 por ter ocorrido detecção. Os avisos de runtime e as limitações do modelo estão registrados em [pose_extraction.md](pose_extraction.md).

### Tempos, saídas e preservação

Os 360 frames usaram PTS reportado pelo OpenCV, com arredondamento somente para a API: nenhum fallback/ajuste monotônico foi necessário. Os timestamps inteiros absolutos foram **134833–138800 ms**, **2035067–2039033 ms** e **2553467–2557433 ms**. Esses intervalos entre primeiro e último timestamp têm 119 períodos; cada clipe contém 120 frames, duração nominal de quatro segundos. O relógio de rastreamento foi reiniciado por trecho, mantendo os tempos absolutos. Isso não estabelece offset/escala entre todos os CSVs e o vídeo.

Saídas finais por exercício:

| Exercício | Vídeo com esqueleto | Folha temporal | Metadados e qualidade |
| --- | --- | --- | --- |
| squats | [overlay.mp4](../data/processed/poses/w16/mediapipe_full_run03/w16-row001/overlay.mp4) | [temporal_review.jpg](../data/processed/poses/w16/mediapipe_full_run03/w16-row001/temporal_review.jpg) | [metadata.json](../data/processed/poses/w16/mediapipe_full_run03/w16-row001/metadata.json) |
| bicep_curls | [overlay.mp4](../data/processed/poses/w16/mediapipe_full_run03/w16-row024/overlay.mp4) | [temporal_review.jpg](../data/processed/poses/w16/mediapipe_full_run03/w16-row024/temporal_review.jpg) | [metadata.json](../data/processed/poses/w16/mediapipe_full_run03/w16-row024/metadata.json) |
| jumping_jacks | [overlay.mp4](../data/processed/poses/w16/mediapipe_full_run03/w16-row031/overlay.mp4) | [temporal_review.jpg](../data/processed/poses/w16/mediapipe_full_run03/w16-row031/temporal_review.jpg) | [metadata.json](../data/processed/poses/w16/mediapipe_full_run03/w16-row031/metadata.json) |

Cada pasta também contém `landmarks.npz`, `raw_results.jsonl`, `review.jpg` e imagens dos frames destacados. O esquema, os conceitos de coordenadas/scores e o comando para reproduzir estão em [pose_extraction.md](pose_extraction.md). O código da CLI não faz downloads; somente lê vídeo/modelo locais e escreve em pasta nova. Saídas derivadas continuam ignoradas pelo Git.

Os hashes SHA-256 antes/depois de **26 arquivos protegidos** coincidiram: 21 CSVs, vídeo w16, manifestos v1/v2, modelo e recibo. O vídeo também passou pela validação MD5/SHA original antes da inferência. SHA dos manifestos preservados: v1 `728e0f9460a304a033da643b59eb30c5d5f975be8ec86e624911033ca6abafc6`; v2 `4c898dfa60cadf6b6da4003c0ff3c28e028b89743980c66bf1a04e2a7fdf8ed6`.

### Verificações e próximos passos

Os testes cobrem seleção humana e recortes parciais, limites inclusivos e contagem de frames, BGR→RGB, resultados de 33 pontos, ausência de pose, campos opcionais, preservação de scores baixos/coordenadas fora da imagem, timestamps e fallback, NPZ sem pickle, vídeos pequenos, preservação dos arquivos e recusa de sobrescrita. Não são métricas de acurácia do modelo.

Resultado final: **102 testes passaram em 4,24 s**, mantendo os 71 anteriores e acrescentando 31 casos. `pip check`: **No broken requirements found**. A auditoria separada das saídas reais validou os três NPZ, igualdade exata entre seus valores e os JSONs brutos, hashes das saídas e decodificação de cada prévia (120 frames, 640×408, 30 FPS), além da preservação dos 26 arquivos. Evidências em [validation_report.json](../data/processed/poses/w16/mediapipe_full_run03/validation_report.json). Execução final da CLI: código de saída 0. O log preserva os avisos do runtime. Não houve falha na suíte final; a checagem inicial de ETag recusou presumir que o modelo `/1/` fosse o `latest`, levando à aquisição pelo link efetivamente documentado.

A etapa produziu um exemplo real **extraído** para cada classe; a qualidade das poses ainda exige revisão humana dos vídeos sobrepostos, especialmente pés e mãos. Antes de treinar faltam uma política para pontos problemáticos, features, mais exemplos/pessoas e uma divisão de avaliação que evite vazamento por participante/série. As três janelas parciais não se tornaram séries completas e não recebem as dez repetições do CSV original.

## Condições de uso e atribuição

O JSON oficial do registro Zenodo declara acesso `open` e licença `cc-by-4.0`. A [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) permite compartilhar/adaptar sob suas condições, incluindo atribuição, link da licença e indicação de alterações, sem sugerir endosso. Sua aplicação aqui se refere ao registro verificado de vídeos.

O repositório de código tem [licença MIT](https://github.com/KDMStromback/mm-fit/blob/master/LICENCE.txt), que exige preservar seus avisos ao redistribuir cópias abrangidas. **Não estendemos automaticamente a MIT ou a licença do Zenodo aos CSVs do ZIP.** O índice do ZIP foi inspecionado e não contém arquivo de licença/README/termos identificável pelo nome. A licença específica desses membros não foi confirmada; o manifesto registra essa limitação. Preserve origem e atribuição e esclareça os termos com os autores antes de redistribuir esses arquivos.

Os autores pedem citação do trabalho: David Strömbäck, Sangxia Huang e Valentin Radu, *MM-Fit: Multimodal Deep Learning for Automatic Exercise Logging Across Sensing Devices*, 2020, [DOI 10.1145/3432701](https://doi.org/10.1145/3432701). O registro de vídeos tem [DOI 10.5281/zenodo.7672767](https://doi.org/10.5281/zenodo.7672767).

## Usar a ferramenta de inspeção

Execute na raiz do projeto, usando a `.venv` com Python 3.14:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/inspect_dataset.py data/raw
```

O resultado é JSON na saída padrão. Com apenas `.gitkeep`, o inventário informa zero arquivos, sem concluir que o dataset não tenha exercícios. Diretórios são percorridos recursivamente, sem seguir links simbólicos; não se atribui sessão ou participante a um nome de pasta arbitrário.

Os CSVs abaixo já são reais e estão disponíveis localmente:

```powershell
# CSV genérico: mostra registros e quantidades de colunas; não presume cabeçalho.
.\.venv\Scripts\python.exe scripts/inspect_dataset.py data/raw/mm-fit/w19/w19_labels.csv

# Esquema MM-Fit explícito: resumo de séries/repetições de todas as classes.
# A prévia, por padrão, seleciona as três classes do MVP.
.\.venv\Scripts\python.exe scripts/inspect_dataset.py data/raw/mm-fit/w19/w19_labels.csv --mmfit-labels

# Busca específica; --exercise pode ser repetido para combinar classes.
.\.venv\Scripts\python.exe scripts/inspect_dataset.py data/raw/mm-fit/w19/w19_labels.csv --mmfit-labels --exercise bicep_curls --preview 10

# Sessão cuja anotação cobre também polichinelos.
.\.venv\Scripts\python.exe scripts/inspect_dataset.py data/raw/mm-fit/w16/w16_labels.csv --mmfit-labels --exercise jumping_jacks --preview 10
```

O arquivo pode ter outro nome: a interpretação depende da opção, não de um padrão `wXX`. Os campos JSON `sets_by_activity` e `repetitions_by_activity` resumem o CSV inteiro. `target_set_count` conta séries selecionadas; `target_preview` mostra no máximo `--preview` registros, incluindo frames e `csv_record` (posição lógica no CSV original, contando registros vazios). A prévia não é uma lista completa se houver mais correspondências. Valores desconhecidos de atividade aparecem no resumo, sem normalização automática.

Para NPY, a forma de uso continua `python scripts/inspect_dataset.py caminho/arquivo.npy`, mas nenhum array real foi obtido nesta etapa.

Limites e comportamento:

- CSV: limite de 10 MiB por arquivo e limite de campo do módulo `csv`. Leitura em fluxo, prévia padrão de cinco registros, células da prévia genérica limitadas a 160 caracteres. Linhas vazias são contadas e ignoradas.
- Não há detecção automática de cabeçalho, separador ou codificação. Padrões: vírgula e UTF-8 com suporte a BOM. Use `--delimiter ';'` ou `--encoding` quando souber o formato real.
- `--mmfit-labels` requer um CSV com exatamente quatro campos, inteiros válidos e intervalo não negativo/ordenado. Um cabeçalho inesperado provoca erro, sem ser descartado silenciosamente.
- NPY: NumPy usa mapeamento de memória somente de leitura (`mmap_mode='r'`) e `allow_pickle=False`. Arrays de objetos são recusados; não se calculam estatísticas de todo o array. [Referência NumPy](https://numpy.org/doc/stable/reference/generated/numpy.load.html).
- No `inspect_dataset.py`, vídeos e outros formatos continuam limitados a caminho, extensão e tamanho; não há inspeção interna de ZIP. A decodificação e as prévias pertencem ao novo `inspect_video.py`, que também preserva os originais.
- Falhas de leitura/validação são informadas em JSON na saída de erro, com código de saída 2; sucesso usa 0. Um relatório de forma/tamanho não comprova integridade numérica, alinhamento ou qualidade das poses.

## Como os dados poderão virar exemplos de Machine Learning

Este é um **plano posterior**, não um pipeline executado:

1. Inspecionar os arquivos reais e conferir a ligação entre sessão, participante, vídeo, frames e anotações. Confirmar offsets e convenção do frame inicial antes de recortar vídeo; não assumir que dividir por 30 resolve todo o alinhamento.
2. Definir grupos de treino/validação/teste usando o participante como referência quando o objetivo for generalização para pessoas novas. Só depois formar janelas, mantendo sessões relacionadas no grupo correto.
3. Selecionar trechos anotados das três classes, estabelecendo o tratamento de repouso, transições e janelas que cruzam limites. Não atribuir uma classe arbitrária a trechos mistos.
4. Dividir cada trecho em sequências temporais de duração definida. Uma janela é um conjunto ordenado de frames/poses; várias janelas da mesma série não são observações independentes entre si.
5. Transformar a sequência em características numéricas, por exemplo ângulos e variações temporais, após definir pontos/eixos e tratar falhas de pose. Isso formará a entrada `X`; o nome da atividade será o alvo `y`. Guardar participante, sessão e frames como proveniência/grupos, não como atalhos para prever a classe.
6. Ajustar normalização e demais transformações aprendidas somente no treino. Avaliar separadamente e relatar limitações, sem inventar métricas nesta exploração.

As poses fornecidas pelo dataset não devem ser consideradas equivalentes aos pontos de uma futura extração com MediaPipe. Será necessário definir uma representação compatível entre treinamento e inferência; esta tarefa não implementa esse mapeamento.

## Verificação automatizada e pendências

`tests/test_inspect_dataset.py` cria arquivos minúsculos com `tmp_path` do pytest: CSVs genéricos e de quatro campos, arrays NPY e bytes que simulam um arquivo de vídeo. Eles verificam leitura, contagens, filtros exatos, erros, preservação dos arquivos e execução da CLI. Não são dados reais nem resultados de treinamento.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pip check
```

A opção `-p no:cacheprovider` evita a pasta de cache que apresentou restrição de permissões anteriormente; não oculta falhas de testes.

Verificação da Etapa 2.2: **27 testes passaram em 0,71 s**, incluindo o teste de ambiente e todos os testes anteriores, com Python 3.14.7, pytest 9.2.0 e NumPy 2.5.4. O `pip check` não encontrou dependências quebradas. Separadamente, os **21 CSVs reais / 616 séries** passaram pelas verificações de tamanho, CRC, SHA-256, esquema e preservação dos bytes. A suíte foi executada de forma autorizada fora do isolamento do agente para acessar a pasta temporária normal do Windows, sem alterar permissões.

Após a revisão humana, **três interiores estão aprovados no v2** e foram usados na extração exploratória da Etapa 3.1 acima. Usar fronteiras exatas ou contagens exige revisão adicional. Também faltam esclarecer os termos específicos dos CSVs, revisar as poses/tratamento de pontos problemáticos e planejar avaliação por participante. Uma única sessão não sustenta uma afirmação de generalização. Não houve treinamento, classificação de exercícios, interface de produto ou contagem automática de repetições.
