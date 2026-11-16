# Preparação supervisionada e aquisição — Etapa 4.1

Esta etapa organiza dados oficiais para experimentos supervisionados, sem treinar um classificador. O resultado efetivamente verificado será registrado no [relatório final](reports/stage4_1_dataset_report.md); a disponibilidade de um vídeo não significa aprovação dos seus rótulos ou alinhamento.

## Planejamento: pessoas e classes antes de volume de séries

O inventário lê os **21 CSVs originais**, sem renomear classes ou modificar registros. O mapeamento sessão→participante vem do notebook oficial no commit `e4b6b7e1fff68e3d93130ed087d23593c9016c94`, recebido e preservado como referência. Cada registro continua tendo início/fim, contagem da série e classe; a contagem não é transferida para janelas parciais.

Para cada pessoa ainda ausente dos vídeos locais, escolhemos primeiro uma sessão com a melhor cobertura das três classes e depois a menor em bytes. Enumeramos as combinações desses representantes, com objetivo lexicográfico:

1. Mais participantes novos.
2. Mais participantes com as três classes anotadas.
3. Mais pares participante/classe cobertos.
4. Menos bytes, sem adquirir sessões redundantes da mesma pessoa.

O plano selecionou **w05, w11, w14, w17, w18, w19 e w20**, somando **8.781.524.519 bytes** de vídeos. w16 já local é validado novamente, mas não entra na transferência adicional. O conjunto planejado abrange oito participantes. w19 é pequeno e acrescenta uma pessoa, mas **não contém polichinelos anotados**; isso não é preenchido artificialmente. Os participantes 3/4 têm opções mais caras e ficaram fora desta aquisição. O orçamento é um teto, não uma meta de consumo.

Não usamos estatísticas de features, acurácia ou desempenho futuro para selecionar participantes. Série anotada, trecho candidato, trecho aprovado e janela de atributos são unidades diferentes, com contagens separadas nos relatórios.

## Disco, orçamento e retomada

Antes da rede, foi observado aproximadamente **34,86 GB livres**. O comprovante `storage_reservation.json` reserva logicamente **20 GB**: até 10 GB de transferências, 2 GB de temporários, 3 GB de derivados e 5 GB de segurança. Não foi criado um arquivo fictício de 20 GB. O espaço é conferido novamente durante os downloads; arquivos MP4 parciais são renomeados após validação, sem uma segunda cópia integral.

O limite de transferência é **10.000.000.000 bytes decimais**. Há uma única contabilidade persistente em `data/raw/mmfit_acquisition/stage4_1/budget.json`, incluindo os corpos HTTP de metadados, índice ZIP e arquivos. Os dados locais anteriores não são baixados novamente. O tamanho dos NPY descomprimidos não é somado outra vez à transferência: seus bytes de rede são os membros comprimidos recebidos por Range.

Antes de cada GET, seu tamanho máximo é reservado e persistido; a leitura não pode ultrapassar essa reserva. Requisições concorrentes usam o mesmo contador com trava de threads, e uma trava de arquivo impede dois controladores independentes de gastar o mesmo orçamento. Há até três transferências simultâneas, sem multiplicar o limite.

Após falha/interrupção, a reserva incompleta permanece cobrada conservadoramente. Isso evita subestimar bytes de uma tentativa interrompida. O relatório distingue:

- `observed_body_bytes`: conteúdo HTTP efetivamente recebido/registrado, reconciliado com o parcial quando aplicável.
- `charged_body_bytes`: cobrança conservadora, que pode incluir reserva não utilizada.
- `protocol_margin_bytes`: margem adicional reservada. A soma da cobrança e dessa margem nunca pode superar o teto.

O contador de conteúdo HTTP não é uma medição de pacotes TCP/TLS. A seleção fica bastante abaixo do limite; a margem/reservas não são relatadas como dados efetivamente baixados. Uma pausa controlada preservou o parcial de w05 para retomar com concorrência; a transição está documentada em `resume_parallel_transition.json`.

Cada intervalo exige **HTTP 206**, `Content-Range` e `Content-Length` exatos. Um servidor que devolva o arquivo inteiro em resposta a Range é recusado sem consumir o corpo integral. ETag/`If-Match` impedem misturar snapshots quando o servidor fornece esse identificador. Redirecionamentos são limitados a hosts oficiais permitidos. Estados `.download.json` identificam origem/tamanho/checksum e permitem continuar do tamanho atual do `.part`.

Após receber o arquivo inteiro, conferimos tamanho, MD5 oficial dos vídeos e SHA-256 local. Divergência preserva o parcial, sem promovê-lo a original aceito. Não há sobrescrita ou exclusão de dados brutos. Estados e checkpoints gerados pela própria aquisição são atualizados; os arquivos originais do dataset não são regravados.

## NPY: investigação real, sem equivalência presumida

O ZIP oficial de aproximadamente 1,74 GB não foi baixado integralmente. Consultamos o diretório central por Range e recuperamos **somente os dois membros de pose de w16**, preservando os bytes e verificando tamanho/CRC-32 do ZIP. O ETag multipart do arquivo ZIP é identificador HTTP; não foi tratado como MD5 integral.

Observações reais:

| Arquivo | Forma | Representação observada |
| --- | --- | --- |
| `w16_pose_2d.npy` | `(2,77491,19)` | Coluna de frame mais 18 articulações em dois eixos. |
| `w16_pose_3d.npy` | `(3,77491,18)` | Coluna de frame mais 17 articulações em três eixos. |

O texto do EDA descreve esses esqueletos como COCO de 18 pontos e Human3.6M de 17 pontos. A forma real do 3D esclarece a divergência histórica da tabela do notebook. A coluna de frame vai de **3052 a 80546**, com valores repetidos entre os eixos e sequência consecutiva. **Índice zero do array não é frame zero do vídeo.** Esse fato não permite deduzir sozinho uma correção temporal global.

Nosso contrato de entrada usa **33 landmarks MediaPipe**, com visibilidade/presença, origem e rastreamento específicos. Igualdade de nomes de algumas articulações não garante igualdade de coordenadas, escala, ruído ou confiança. Seria necessário validar explicitamente qualquer conversão. Nesta etapa os NPY são evidência de exploração, **não entrada das features nem do dataset aprovado**.

Por isso usamos os MP4 oficiais para futura extração com a representação MediaPipe já testada. Arquivos completos dentro do orçamento permitem conferir o MD5 publicado e manter índices absolutos; as prévias locais são derivados separados, sem alterar o original.

## Aprovação, máscaras e materiais de revisão

Os três interiores w16 aprovados permanecem preservados. As features e máscaras já produzidas são revalidadas e reutilizadas, evitando executar novamente MediaPipe sem necessidade. A preparação salva:

- `approved_windows_with_missing.npz`: as 12 janelas aprovadas, com NaN e máscaras, quatro por classe.
- `approved_complete_windows.npz`: subconjunto explícito das nove linhas completas, com 4 agachamentos, 4 roscas e 1 polichinelo. Não é imputação nem alteração dos arquivos anteriores.
- `provenance.json`: vínculo com a revisão humana, manifesto, hashes e indicação de que não houve treinamento.

O vetor de entrada continua sendo somente os 36 agregados numéricos em `values`; `exercise` é alvo separado. Participante, sessão, segmento, frames, timestamps e grupo proposto são metadados. Valores ausentes não recebem zero e IDs/classe não são concatenados a X.

Novos vídeos recebem conferência de checksum e metadados OpenCV, mas **não aprovação automática de sincronização**. O script existente de revisão gera folhas com quadros anteriores, internos e posteriores às fronteiras e manifestos novos em `docs/manifests/stage4_1/`, todos pendentes. A hipótese de identidade dos números de frame serve apenas para localizar a inspeção. Não há offset/escala corrigidos automaticamente, nem alteração dos CSVs.

Há clipes prioritários curtos, quando existe candidato com margem suficiente, escolhendo um registro real por classe/sessão. Classes ausentes não geram clipes. A legenda fica fora da imagem do corpo e indica explicitamente hipótese do CSV e pendência. Esses clipes não têm contagem de repetições atribuída. Registros curtos demais para a regra de janela central não são apagados: permanecem pendentes, podendo precisar de uma seleção menor após revisão.

Abra a [fila de revisão](../data/processed/training_preparation/stage4_1/review_index.html). Para cada clipe, confira:

1. O movimento corresponde à classe indicada como hipótese?
2. O trecho contém execução suficiente, sem depender de uma transição/repouso?
3. As articulações necessárias ficam visíveis? Há ressalvas de enquadramento?
4. As fronteiras do CSV parecem próximas do movimento nas folhas de contexto?

Uma aprovação deverá se referir aos frames exatos do clipe, registrada em **nova versão de manifesto** com justificativa. Não aprovar uma sessão inteira ou todas as suas séries a partir de um único exemplo. A CLI atual de MediaPipe continua restrita aos três trechos w16; só depois de novas decisões humanas sua generalização deverá manter a seleção exclusivamente aprovada.

## Proposta por participante, sem vazamento

| Grupo | Participantes | Vídeos selecionados |
| --- | --- | --- |
| Treino | 0,1,2,5,8 | w14,w11,w05,w16,w19 |
| Validação | 6 | w17 |
| Teste | 7,9 | w18,w20 |

Todas as sessões de uma mesma pessoa recebem o mesmo grupo no inventário dos 21 CSVs, inclusive as ainda não adquiridas. Participantes 3/4 permanecem não selecionados. Essa proposta difere de divisões por sessão que poderiam colocar a mesma pessoa em treino e teste. Ela foi fixada antes de ajustar modelos e não deriva de métricas.

Como w16 já orientou a engenharia exploratória de atributos, ele fica no treino. A separação foi definida antes de calcular features dos novos participantes ou avaliar um classificador; não apresentamos w16 como um teste intocado. O plano histórico original foi preservado, com esta explicação mais precisa sobre a cronologia.

Hoje apenas w16 tem janelas aprovadas, todas no grupo de treino. **Validação/teste ainda dependem da revisão dos novos trechos**, não são conjuntos já utilizáveis para medir desempenho. Janelas próximas, sobrepostas ou da mesma série/pessoa não se tornam observações independentes. Normalizações estatísticas e imputadores futuros precisam ser ajustados somente no treino; esta etapa não ajusta nenhum.

## Arquivos e comandos reproduzíveis

| Código | Função |
| --- | --- |
| `src/data/acquisition.py` | HTTP limitado, orçamento/travas, Range, retomada e extração/CRC dos membros ZIP. |
| `src/data/training_inventory.py` | Inventário dos CSVs, mapeamento oficial, seleção de pessoas e proposta de grupos. |
| `scripts/acquire_training_data.py` | Descoberta, sondagem NPY e downloads com o mesmo orçamento persistente. |
| `scripts/prepare_training_data.py` | Aguarda recibos completos, gera materiais pendentes e empacota somente features aprovadas. |
| `scripts/finalize_training_data.py` | Reconfere hashes/orçamento, executa testes e gera inventário com URLs e relatório final. |
| `tests/test_acquisition.py`, `test_training_inventory.py`, `test_training_preparation.py` | Falhas simuladas, orçamento concorrente, diversidade, grupos e exclusão de pendências. |

Os comandos de aquisição não precisam ser repetidos para arquivos já verificados. Não inicie dois controladores simultâneos; o bloqueio impede gasto concorrente não coordenado. A retomada reutiliza o mesmo diretório de orçamento, sem zerá-lo.

```powershell
.\.venv\Scripts\python.exe scripts/acquire_training_data.py all
.\.venv\Scripts\python.exe scripts/acquire_training_data.py status
.\.venv\Scripts\python.exe scripts/prepare_training_data.py --watch
# Após aquisição/revisões técnicas concluídas, finalização em diretório ainda não finalizado:
.\.venv\Scripts\python.exe scripts/finalize_training_data.py
```

Os scripts preservam históricos e recusam sobrescrever entregas finais. `status` lê a contabilidade sem tomar o controle da aquisição. O finalizador gera logs novos de pytest e pip check, não inventa seus resultados.

Inventários finais: [sessões](../data/processed/training_preparation/stage4_1/sessions.csv), [arquivos/URLs/checksums/SHA](../data/processed/training_preparation/stage4_1/file_sources_manifest.json), [pendências](../data/processed/training_preparation/stage4_1/pending_segments.csv), [validação](../data/processed/training_preparation/stage4_1/validation_report.json). Os CSVs de inventário são tabelas derivadas; os CSVs originais do MM-Fit permanecem intactos.

## Condições de uso e limites

Os vídeos vêm do [Zenodo 7672767](https://zenodo.org/records/7672767), que declara CC BY 4.0. O código oficial tem MIT. A licença específica de dados CSV/NPY do ZIP não foi confirmada e não recebe automaticamente uma dessas licenças. As origens, snapshots e ressalvas permanecem nos comprovantes locais. Consulte também o [MM-Fit](https://mmfit.github.io/) e a [documentação histórica do dataset](dataset.md).

MD5/CRC/SHA verificam os bytes recebidos, não a qualidade das anotações. Metadados e prévias testam leitura dos quadros amostrados; os novos vídeos não passaram por uma decodificação sequencial integral como o w16 na etapa anterior. Nenhum segmento pendente entra nos dados aprovados, nenhum modelo é treinado e nenhuma métrica de classificação é produzida nesta etapa.
