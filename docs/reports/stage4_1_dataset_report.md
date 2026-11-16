# MM-Fit — Etapa 4.1: aquisição e preparação supervisionada

Conteúdo HTTP adicional efetivamente recebido: **8.819968913 GB decimais** (8,819,968,913 bytes). O w16/CSVs já existentes não foram baixados novamente. O contador inclui metadados, índice/cabeçalhos ZIP e NPY comprimidos; não conta novamente o tamanho descomprimido.

Orçamento: 10.000.000.000 bytes. Cobrança conservadora: 8,859,552,657 bytes, mais margem de 100,000,000 bytes; dentro do limite. A pausa/retomada para concorrência reteve reserva de bytes não utilizados, registrada no comprovante; isso não é tráfego fictício contabilizado como observado.

## Sessões, pessoas e séries anotadas

| Sessão | Participante | Grupo proposto | Agachamento | Rosca | Polichinelo |
| --- | ---: | --- | ---: | ---: | ---: |
| w05 | 2 | train | 3 | 3 | 3 |
| w11 | 1 | train | 3 | 3 | 3 |
| w14 | 0 | train | 3 | 3 | 3 |
| w16 | 5 | train | 3 | 3 | 4 |
| w17 | 6 | validation | 4 | 3 | 4 |
| w18 | 7 | test | 3 | 3 | 3 |
| w19 | 8 | train | 3 | 4 | 0 |
| w20 | 9 | test | 3 | 3 | 3 |

Total selecionado: **73 séries anotadas** das três classes, de 8 participantes. Contagens são rótulos de séries originais, não segmentos aprovados ou repetições medidas. Os 21 CSVs completos contêm 616 séries de todas as atividades.

A seleção maximiza participantes novos, depois cobertura das três classes por pessoa e então minimiza bytes, usando somente um vídeo por nova pessoa. w19 acrescenta participante com duas classes; não possui polichinelos anotados. Participantes 3/4 ficaram fora da aquisição por relação cobertura/custo. O planejamento foi feito antes de treinar ou avaliar modelos.

## NPY e integridade

Os membros reais w16_pose_2d.npy e w16_pose_3d.npy foram obtidos por HTTP Range do ZIP oficial, com tamanho/CRC conferidos e originais preservados. Formas observadas: **(2,77491,19)** e **(3,77491,18)**: 18 e 17 articulações mais a coluna de frame. O intervalo de referência é 3052–80546; índice de linha zero não significa frame zero. Não foi inferido offset/escala de tempo.

Essas representações e seus scores não equivalem ao MediaPipe de 33 pontos. Não foram convertidas nem misturadas às features. Os MP4 completos selecionados passaram em tamanho, MD5 publicado no Zenodo e SHA-256 local. A validação de checksum garante os bytes, não a sincronização dos rótulos. O ZIP tem ETag multipart e esse identificador não foi tratado como MD5 integral.

## Dados aprovados e pendências

Continuam utilizáveis **3 segmentos / 360 frames**, de w16/participante 5. Reutilizamos o pipeline MediaPipe e as features já executados/validados, evitando inferência redundante. Há 12 janelas aprovadas com máscaras (4 por classe) e um subconjunto explícito de 9 completas (4 agachamentos, 4 roscas, 1 polichinelo), sem imputação.

Existem **70 registros pendentes**, incluindo os 7 já pendentes de w16. Há 66 candidatos com intervalo central proposto; os demais precisam de seleção/revisão específica, sem correção automática. Foram gerados 20 clipes prioritários e folhas com contexto anterior/interno/posterior às fronteiras. Todos os novos intervalos permanecem pendentes.

Não executamos MediaPipe/features nos novos trechos sem alinhamento suficientemente confiável, nem criamos aprovação humana. Esses trechos não entram no conjunto aprovado. As versões existentes de manifesto/política continuam preservadas; os novos manifestos são arquivos separados e estão com mapping.status=unresolved.

Proposta: treino participantes 0/1/2/5/8; validação 6; teste 7/9. Nenhum participante aparece em mais de um grupo, e todas as sessões da mesma pessoa recebem o mesmo destino no inventário. Validação/teste ainda não têm janelas humanamente aprovadas; a proposta não é uma avaliação executada. Não basta repartir aleatoriamente janelas correlacionadas.

w16 já orientou a engenharia exploratória de atributos e por isso permanece no treino, não em um teste supostamente intocado. A divisão foi fixada antes das features dos novos participantes e de qualquer avaliação de classificador. A formulação curta do plano original é esclarecida aqui sem reescrever aquele comprovante histórico.

Houve 1 bloqueio(s) local(is) transitório(s) de checkpoint no Windows e 0 erro(s) HTTP. O bloqueio foi registrado e recuperado por retomada do parcial; o código agora também tenta novamente a substituição atômica antes de propagar PermissionError. Todos os checksums finais passaram. O histórico de erro não foi apagado.

## Arquivos, verificações e próximos passos

- [Inventário consolidado](../../data/processed/training_preparation/stage4_1/consolidated_inventory.json), [sessões CSV](../../data/processed/training_preparation/stage4_1/sessions.csv) e [arquivos com URLs/checksums/SHA](../../data/processed/training_preparation/stage4_1/file_sources_manifest.json).
- [Fila visual de revisão](../../data/processed/training_preparation/stage4_1/review_index.html) e [pendências CSV](../../data/processed/training_preparation/stage4_1/pending_segments.csv).
- [Dataset aprovado/proveniência](../../data/processed/training_preparation/stage4_1/approved/provenance.json) e [validação final](../../data/processed/training_preparation/stage4_1/validation_report.json).
- [Orçamento e requisições](../../data/raw/mmfit_acquisition/stage4_1/budget.json), [plano](../../data/raw/mmfit_acquisition/stage4_1/download_plan.json) e [compatibilidade NPY](../../data/raw/mmfit_acquisition/stage4_1/npy_compatibility.json).

Pytest: **204 testes passaram em 8.78 s**. `pip check`: No broken requirements found.. Foram conferidos os hashes de 291 arquivos históricos e preservados seus bytes. Espaço livre final observado: 25.99 GB.

Para iniciar treino com avaliação por pessoa: revisar clipes/fronteiras dos novos participantes, registrar aprovações em novas versões de manifesto, validar a seleção e então aplicar o mesmo MediaPipe/qualidade/atributos. A orquestração atual desses comandos permanece deliberadamente vinculada aos três trechos w16; uma generalização futura deverá aceitar somente novos manifestos aprovados, preservando a porta de qualidade e as funções geométricas já testadas. Definir tratamento de NaN apenas no treino e manter IDs/classe fora de X. Não houve classificador, contagem, interface ou métrica de desempenho nesta etapa.

Licenças: o registro Zenodo de vídeos declara CC BY 4.0; preservamos origem e atribuição ao MM-Fit. A licença específica dos NPY/CSVs do ZIP permanece não confirmada; não estendemos automaticamente MIT do código ou CC BY dos vídeos a esses membros. Referências: [MM-Fit](https://mmfit.github.io/), [Zenodo 7672767](https://zenodo.org/records/7672767), [artigo DOI 10.1145/3432701](https://doi.org/10.1145/3432701).
