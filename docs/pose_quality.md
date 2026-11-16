# Qualidade das poses e política inicial de máscaras — Etapa 3.2

Esta etapa audita os resultados da extração, sem executar MediaPipe novamente, ler novos vídeos, treinar classificadores ou calcular atributos para um classificador. Estatísticas de velocidade são diagnósticos da sequência, não um conjunto de treinamento. Os resultados brutos continuam intactos.

## Entradas e confirmação do esquema

Entradas: três segmentos w16 aprovados em `docs/manifests/w16_selection_v2.json`, extraídos em `data/processed/poses/w16/mediapipe_full_run03`. A [documentação da extração](pose_extraction.md) descreve o esquema original. A auditoria confirma:

- Um NPZ por segmento, sem pickle; 120 índices consecutivos, baseados em zero e inclusivos, timestamps crescentes e identificação da sessão/segmento/classe.
- `landmarks` e `world_landmarks`: `(120,33,5)`, ponto flutuante, campos `x,y,z,visibility,presence`. As máscaras originais têm suas formas e tipos conferidos; a política nova é recalculada dos valores brutos, sem reutilizar `usable_for_overlay` como aprovação.
- JSONL com 120 registros por segmento. Índices, identificação, timestamps, detecção e cada valor dos 33 pontos de imagem/mundiais devem corresponder **exatamente** ao NPZ, incluindo `null`/NaN para campos não fornecidos. As listas vazias de frames sem pose são distintas de landmarks com scores baixos.
- Hashes dos NPZ, JSONL e vídeos sobrepostos devem corresponder tanto ao relatório de extração quanto ao registro da revisão humana anterior. Um arquivo divergente interrompe a auditoria.

As estatísticas incluem todos os **33 pontos**, não apenas as articulações dos gráficos: contagens, mínimo, máximo, média, mediana, percentis 5/95 e desvio padrão dos scores e coordenadas; coordenadas mundiais; variação absoluta entre frames em XYZ; velocidades XY e Z; razões de exclusão e cobertura das máscaras. Valores ausentes não entram nas estatísticas e aparecem como `count=0`/`null` quando não há observações finitas. As contagens de ausência permanecem explícitas. Nenhuma coordenada é substituída por zero.

## Detecção não é precisão

Uma lista de pose indica que o modelo encontrou uma configuração corporal. Isso não comprova que cotovelo, punho ou pé foram localizados corretamente. A validação de precisão numérica exigiria coordenadas de referência e uma métrica de erro; não temos essa comparação.

Visibilidade é um score sobre a possibilidade de enxergar o ponto considerando oclusões; presença estima sua presença na cena. São estimativas do modelo, não garantias. Nesta amostra houve scores altos para pontos projetados fora da imagem. A revisão humana prévia aprovou qualitativamente os overlays com ressalvas, sem transformar esses scores em verdade de referência.

X/Y de imagem usam as bordas 0 e 1. X/Y finitos fora desses limites são projeções **fora da imagem**, não necessariamente valores ausentes ou prova de erro de classe. XYZ não finitos são outra condição. Z normalizado pode ser negativo ou maior que 1: **não** aplicamos a ele o teste de borda da imagem. As coordenadas mundiais também não são testadas contra [0,1]. Z estimado não equivale a profundidade calibrada.

## Política inicial, versão 1

Os limiares são decisões exploratórias documentadas, não parâmetros universalmente validados. A política exige, para cada ponto/frame:

1. Uma pose foi retornada.
2. X, Y e Z são finitos.
3. Visibilidade e presença foram fornecidas, são finitas e estão em [0,1].
4. Visibilidade **≥0,5** e presença **≥0,5**.
5. X e Y pertencem a **[0,1]**, incluindo as bordas.

O resultado é `valid_landmark`, uma máscara booleana `(N,33)`. **True significa elegível segundo esta política, não landmark numericamente correto ou humanamente aprovado.** Um ponto excluído não exclui automaticamente os demais pontos nem o frame inteiro. Os valores originais não são alterados, interpolados, limitados ou apagados.

`reason_bits` (`uint16`, `(N,33)`) registra motivos combináveis:

| Bit | Nome | Significado |
| ---: | --- | --- |
| 1 | `no_pose` | Nenhuma pose retornada no frame. |
| 2 | `nonfinite_xyz` | Pelo menos uma coordenada XYZ não finita. |
| 4 | `missing_score` | Visibilidade ou presença indisponível/não finita. |
| 8 | `low_visibility` | Visibilidade fornecida abaixo de 0,5. |
| 16 | `low_presence` | Presença fornecida abaixo de 0,5. |
| 32 | `outside_image` | X/Y finitos, mas pelo menos um fora de [0,1]. |
| 64 | `score_out_of_range` | Score finito fora de [0,1]. |

Os motivos podem se sobrepor: suas contagens não devem ser somadas como se fossem exclusivas. Em um frame sem pose, por exemplo, também faltarão coordenadas e scores. `valid_world_coordinates` exige a mesma máscara de confiança da imagem e XYZ mundiais finitos; não certifica a escala ou acurácia das coordenadas mundiais.

### Variação temporal e candidatos a salto

Só calculamos uma diferença entre frames **consecutivos do mesmo segmento**, ambos com pose e XYZ finitos. Não conectamos lacunas, ausência de pose nem segmentos distantes. O primeiro frame não tem derivada: o valor diagnóstico é NaN e a máscara de transição é falsa.

Usamos PTS bruto do OpenCV quando todos os valores são finitos, não negativos e crescentes; senão usamos os timestamps inteiros preservados da tarefa, também exigindo crescimento. Nesta amostra os três segmentos utilizaram PTS, sem estimar tempos novos.

Para transição anterior → atual, `dt` em segundos:

```text
velocidade_xy = hypot(dx * largura, dy * altura) / diagonal_da_imagem / dt
velocidade_z  = abs(dz) / dt
```

XY é expresso em **frações da diagonal por segundo**; a conversão considera a diferença entre largura e altura (1280×720). Z é expresso em **unidades Z normalizadas por segundo**, não metros/s. Guardamos também estatísticas de |dx|, |dy| e |dz|, sem misturar unidades mundiais.

O limiar é calculado separadamente para cada ponto, segmento e canal:

```text
MAD = mediana(abs(velocidade - mediana(velocidade)))
limiar = max(piso, mediana(velocidade) + 6 * 1,4826 * MAD)
alerta = velocidade > limiar
```

Pisos iniciais: **XY = 1 diagonal/s** e **Z = 2 unidades/s**. Exigimos pelo menos 20 transições observadas para a mediana/MAD; abaixo disso usamos apenas o piso e registramos `absolute_floor_insufficient_samples`. O piso evita que pequenas variações gerem muitos alertas quando MAD é zero ou muito pequeno. O multiplicador 6 torna a regra conservadora. O fator 1,4826 é uma convenção de escala da MAD; **não** estamos assumindo normalidade nem atribuindo significância estatística aos alertas.

A referência usa transições com coordenadas finitas, inclusive pontos fora da imagem; o evento registra se os dois extremos passaram na máscara estática. Assim, não escondemos a variabilidade da saída bruta. Não usamos velocidade como prova de erro: movimento rápido real, mudança de perspectiva e instabilidade da estimativa podem produzir alertas semelhantes. Esses pisos/multiplicadores não foram calibrados contra anotações de erro nem ajustados para remover os alertas observados.

Os limiares são descrições locais para auditoria. Em um futuro experimento de ML, não devem virar um transformador ajustado sobre todo o conjunto de teste; políticas aprendidas precisam respeitar a separação de treino/avaliação.

### Máscaras de transições, sem apagar coordenadas

- `observed_pair`: transição observável segundo os critérios temporais acima.
- `candidate_jump_xy`, `candidate_jump_z`: alertas separados, marcados no índice do **frame atual**, relativo ao anterior.
- `valid_temporal_pair_xy`: os dois pontos passam na máscara estática, a transição é observável e não tem alerta XY.
- `valid_temporal_pair`: versão conservadora para XYZ; exige também ausência de alerta Z.

Uma variação suspeita apenas em Z não elimina a transição de `valid_temporal_pair_xy`. Mesmo um alerta XY não altera `valid_landmark`: pontos e transições são objetos distintos. Essas máscaras são elegibilidade conservadora para futuras derivadas; não declaram o movimento errado e podem ser revistas. Ainda não há atributos, ângulos, janelas de ML, interpolação ou classificador implementados.

**Mascaramento de atributos** significa que um cálculo futuro só poderá usar os pontos necessários quando suas máscaras permitirem. Por exemplo, um ângulo de joelho depende de quadril, joelho e tornozelo; um pé excluído não deveria inutilizar um atributo que não usa esse pé. Aqui criamos máscaras de pontos/transições; a regra de cada atributo será definida na próxima etapa. Se faltarem entradas, o atributo deverá ficar ausente com sua máscara, não receber coordenadas zero: zero é uma posição real e poderia criar ângulos/velocidades falsos.

## Gráficos e arquivos

O [relatório observado](reports/w16_pose_quality_analysis_v1.md) resume a execução final. Abra o [HTML local](../data/processed/pose_quality/w16/v2/report.html) para navegar pelas tabelas e dez gráficos:

- Agachamento: quadris, joelhos, tornozelos, esquerda/direita.
- Rosca bíceps: ombros, cotovelos, punhos, esquerda/direita.
- Polichinelo: ombros, punhos, quadris, tornozelos, esquerda/direita.

Cada gráfico contém seis painéis: X, Y, Z, scores, velocidade XY e velocidade Z. O eixo temporal é relativo ao primeiro PTS do segmento; o título preserva os limites absolutos. Cruz vermelha sinaliza exclusão pela máscara estática, inclusive quando o motivo está em outro eixo; círculo vermelho sinaliza candidato temporal. As linhas brutas continuam visíveis. Não interpretar os marcadores como erros confirmados.

Arquivos criados:

| Arquivo | Responsabilidade |
| --- | --- |
| `src/pose/quality.py` | Validação NPZ/JSONL, estatísticas, máscaras, diagnóstico temporal e validação de revisão manual. |
| `src/pose/quality_report.py` | Execução local, hashes, gráficos PNG e relatório HTML estático; não é interface do produto. |
| `scripts/analyze_pose_quality.py` | CLI para analisar e validar um registro manual de revisão. |
| `tests/test_pose_quality.py` | Testes controlados das novas funções, preservando os testes anteriores. |
| `quality_report.json` na pasta de saída | Estatísticas completas dos 99 pares segmento/ponto, política, alertas com frames absolutos, revisão anterior e hashes antes/depois. |
| `<segmento>/masks.npz` | Máscaras novas e `reason_bits`, mais índice original/timestamp; **não** contém coordenadas corrigidas. |
| `<segmento>/*.png`, `report.html` | Gráficos temporais e relatório de leitura. |
| `review_template.json` | Registro manual pendente vinculado ao SHA-256 do relatório. |
| `started.json` | Proveniência inicial; ausência de relatório final indica execução incompleta. |

No NPZ de máscaras, cada máscara/`reason_bits` tem forma `(120,33)`; `frame_index` e `timestamp_ms` têm forma `(120,)`. Carregue com `allow_pickle=False`. A sessão/ID/classe e a origem dos arrays permanecem no relatório que referencia essa pasta; os índices são os mesmos da extração.

Matplotlib 3.11.2 já estava instalado como dependência do SDK. Agora foi declarado como dependência direta em `requirements.txt` porque este código o usa diretamente. Não foi necessário instalar novos pacotes. NumPy calcula as estatísticas; não adicionamos pandas, SciPy ou bibliotecas de treinamento. Versões testadas constam no JSON.

## Reprodução

Na raiz, escolhendo sempre uma pasta nova:

```powershell
.\.venv\Scripts\python.exe scripts/analyze_pose_quality.py analyze --output data/processed/pose_quality/w16/nova_execucao
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --tb=short
.\.venv\Scripts\python.exe -m pip check
```

Sem downloads e sem alteração dos arquivos de origem. A saída deve ficar fora da pasta de extração e dentro de `data/processed`, sem sobrescrita. Arquivos parciais são preservados se ocorrer uma falha. Os hashes incluem dados originais, extrações anteriores, manifestos e relatórios humanos anteriores.

## Como registrar a revisão humana

A [decisão visual anterior](reports/w16_pose_quality_human_review_v1.md) continua válida como decisão **qualitativa sobre os overlays da run03**: agachamento e polichinelo aprovados com ressalvas; rosca aprovada. A análise não revoga nem amplia essa decisão. O novo template começa **pendente** porque diz respeito aos gráficos/alertas e à política agora produzidos; não exige fingir que os overlays nunca foram revisados.

1. Abra `report.html`, veja os gráficos e consulte o overlay original nos frames candidatos quando necessário. Z não pode ser validado em profundidade apenas olhando uma imagem 2D.
2. Copie `review_template.json` para um **arquivo novo**, por exemplo `docs/reports/w16_quality_policy_review_v1.json`; não edite relatórios anteriores.
3. Para cada segmento, use `status`: `aprovado`, `aprovado_com_ressalvas`, `reprovado` ou `pendente`. Em decisão não pendente, preencha `reviewer`, `reason`, `recorded_at` em ISO 8601 com fuso e `decision_origin="explicit_human_review"`. A data é a do registro da decisão, não uma hora de visualização inventada. Preserve `segment_id` e `quality_report_sha256`.
4. Valide o novo arquivo, mantendo o template original preservado:

```powershell
.\.venv\Scripts\python.exe scripts/analyze_pose_quality.py validate-review --review docs/reports/w16_quality_policy_review_v1.json --report data/processed/pose_quality/w16/v2/quality_report.json
```

O comando verifica a estrutura e o vínculo com o relatório, não cria uma decisão humana nem avalia precisão. É permitido deixar segmentos pendentes. Um status não pendente exige revisor, justificativa, data com fuso e origem explícita. A avaliação continua qualitativa, sem garantir precisão numérica.

## Limites e próxima etapa

Ruído nos landmarks pode criar movimentos e ângulos falsos ou esconder diferenças entre exercícios, levando o classificador a aprender artefatos da câmera/modelo. Por isso preservamos valores brutos, máscaras, motivos e alertas. Antes dos atributos, precisamos escolher quais cálculos usar, definir validade a partir dos pontos necessários e decidir o uso de Z diante dos alertas. A revisão humana pode orientar a política, sem remover silenciosamente alertas automáticos.

Os três trechos já têm autorização humana para engenharia exploratória. Esta etapa entrega sua base técnica com máscaras; três janelas da mesma sessão continuam insuficientes para avaliar generalização. Mais tarde serão necessários mais exemplos/pessoas e divisão de avaliação por participante/série, sem vazamento entre janelas próximas. Nada disso foi implementado aqui.
