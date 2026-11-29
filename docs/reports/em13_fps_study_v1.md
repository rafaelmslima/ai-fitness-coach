# EM-13 — Estudo técnico de FPS: relatório v1 (sintético)

Responsável: Emersom. Revisão pedida: Rafael. Data: 23/11/2026.
Branch: `feature/em-13-fps-study`, a partir de `origin/main` em `ca15291`.

> **Teste técnico, não validação do modelo.** Os vídeos deste relatório são
> sintéticos, sem pessoas. Nenhum passou por pose, features, Random Forest ou
> contador. Os números descrevem só o que cada estratégia faz com os quadros e
> timestamps. Se isso preserva classificação e contagem é a pergunta da RA-17.

## Estado do aceite do EM-13

| Critério | Situação |
| --- | --- |
| Três exercícios e 24/25/30/60 + VFR | **Parcial.** As taxas e o VFR estão cobertos com vídeo sintético. Os 6 recortes MM-Fit (2 por exercício) ainda não foram transferidos; o manifesto modelo está em [docs/manifests/em13/clips_template_v1.json](../manifests/em13/clips_template_v1.json) e o modo `--clip` já roda sobre eles |
| Originais não alterados, recortes fora do Git | **Atendido pelas ferramentas.** Toda saída vai para `data/processed/` (ignorado). O modo `--clip` confere o SHA-256 do original antes e depois; há teste para isso |
| Duração, timestamps, descartes e lacunas auditáveis | **Atendido.** `report.json` registra, por variante e estratégia, quadros, duplicatas, descartes, lacunas, maior lacuna e erros temporais |
| Teste técnico × validação documentados | Este relatório e o README de `tools/fps_study` |
| Relatório de alternativas para Rafael | Este documento; aguarda revisão |

## Método

- **Vídeo-mestre:** 8 s a 120 FPS CFR, 96×32, x264 sem perdas. Cada quadro grava
  o próprio índice em três blocos de cinza; o índice volta exato na leitura (teste
  `test_master_codes_and_timestamps_are_exact`). Assim cada quadro de saída é
  rastreado até o instante real de "captura" (índice/120).
- **Variantes (todas ARTIFICIAIS):** `fps=24/25/30/60` do FFmpeg, com duração
  preservada; dois VFR com média ≈ 30 FPS e intervalos de 25/33,3/41,7 ms; e um
  30 FPS com 0,4 s removidos (travamento).
- **"Aceita hoje":** reprodução da regra documentada do motor (quadro i em i/30 s
  a partir do primeiro PTS, ±0,5 ms). O motor real não foi executado (sem modelo
  nesta máquina).
- **Ambiente:** Windows 11, Python 3.14.7, FFmpeg 9.1, numpy 2.3.4.
  Reproduzir com `python -m fps_study.study --out …` em `tools/fps_study`.

## Estratégias

- **A — vídeo intermediário 30 FPS CFR** (`ffmpeg -vf fps=30 -fps_mode cfr`). Gera
  um novo MP4 que o pipeline atual aceitaria sem mudanças.
- **B — grade de 30 Hz por timestamps** (`sample_to_grid`). Para cada instante
  k/30 usa o quadro real mais próximo dentro de meio período (16,7 ms). Um quadro
  nunca ocupa duas vagas (no empate exato fica com a primeira); vaga sem quadro
  fica vazia; não há interpolação; PTS repetido ou regressivo recusa o vídeo.

## Resultados (8 s, 240 vagas de 30 Hz)

| Variante | Cadência | Aceita hoje | A: quadros | A: duplicados | A: descartados | A: erro vs PTS (ms) | A: passa 0,5 ms | B: genuínas | B: lacunas | B: erro vs PTS (ms) | B: maior lacuna |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 24 FPS | CFR | não | 240 | 48 (20%) | 0 | 25,0 | sim | 192 | 48 | 16,7 | 1 vaga |
| 25 FPS | CFR | não | 240 | 40 (17%) | 0 | 20,0 | sim | 200 | 40 | 13,3 | 1 vaga |
| 30 FPS | CFR | sim | 240 | 0 | 0 | 0,0 | sim | 240 | 0 | 0,0 | 0 |
| 60 FPS | CFR | não | 240 | 0 | 240 | 0,0 | sim | 240 | 0 | 0,0 | 0 |
| VFR alternado (25/41,7 ms) | VFR | não | 239 | 0 | 1 | 8,3 | sim | 240 | 0 | 8,3 | 0 |
| VFR em ciclo (33/25/42 ms) | VFR | não | 239 | 0 | 1 | 8,3 | sim | 240 | 0 | 8,3 | 0 |
| 30 FPS com 0,4 s faltando | VFR | não | 240 | 12 | 0 | **400,0** | sim | 228 | 12 | 0,0 | 12 vagas |

"Erro vs PTS" é a distância entre o instante que o quadro de saída representa e o
PTS do quadro de origem. Tempo de execução: ~0,06 s (A) e ~0,05 s (B) por variante
nestes vídeos minúsculos; **não extrapolar** para 720p/1080p, em que a A recodifica
o vídeo inteiro e a B não recodifica nada. A variante "30 FPS" já chega deslocada
8,3 ms do mestre porque o próprio filtro `fps` escolhe o quadro mais próximo ao
gerar a variante; isso é efeito da preparação, não das estratégias.

## Achados

1. **Hoje só CFR 30 passa.** 24, 25, 60 e VFR — inclusive VFR com média de 30 FPS —
   são recusados pela regra de 0,5 ms, como documentado (`UNSUPPORTED_FPS`,
   `UNSUPPORTED_TIMING`).
2. **As duas estratégias têm as mesmas observações reais.** Em todas as variantes,
   os quadros genuínos de A e de B coincidem (ex.: 192 em 24 FPS). A diferença está
   no que fazem com o resto.
3. **A fabrica observações e as torna indistinguíveis.** Em 24/25 FPS, 20%/17% das
   vagas são cópias do quadro anterior, e o MP4 resultante passa na regra do motor
   como se fosse 30 FPS genuíno. O pipeline perde a informação de que aqueles
   quadros não são novos.
4. **A esconde travamentos.** Com 0,4 s faltando, A preenche a lacuna com 12 cópias
   e um quadro passa a representar um instante 400 ms distante do real; o vídeo,
   antes recusado, seria aceito. B deixa a lacuna explícita (12 vagas, 0,4 s).
5. **60 FPS é o caso mais simples.** Ambas pegam um quadro a cada dois, sem lacunas,
   duplicatas ou erro temporal.
6. **VFR moderado cabe na grade.** Com intervalos entre 25 e 41,7 ms, B preenche
   todas as vagas com erro ≤ 8,3 ms.
7. **24 FPS fica no limite da cobertura atual.** A janela de features tem 30
   quadros e exige 80% de cobertura por atributo ([features.md](../features.md)),
   ou seja, 24 válidos. Pela B, 24 FPS rende exatamente 24 observações genuínas por
   janela: qualquer landmark perdido derruba o atributo. 25 FPS rende 25 (83%).

## Riscos para a RA-17 (hipóteses, não medidas)

- **Duplicatas e velocidade.** Entre um quadro e sua cópia o deslocamento é zero.
  Se o adaptador A for usado, as features de velocidade (em especial a vertical do
  quadril) e o contador podem ver micro-pausas a cada 4–6 quadros em 24/25 FPS.
- **Lacunas e o contador.** O contador v2 tolera gap máximo de 0,2 s
  ([counting_refinement_v2.md](../counting_refinement_v2.md)). Uma lacuna isolada
  de 1 vaga (33 ms) da B fica bem abaixo; o travamento de 0,4 s, não.
- **Integração da B exige mudança em área científica.** O pipeline atual espera
  uma sequência CFR sem buracos. Para consumir a grade com lacunas, a extração e as
  janelas precisam aceitar vagas vazias como valores ausentes (máscara), o que é
  revisão do Rafael.

## Proposta (candidata, para revisão)

1. **Estratégia candidata: B (grade por timestamps).** Não inventa observações,
   mantém lacunas e erros auditáveis e não recodifica o vídeo. A só deveria ser
   usada se cada quadro duplicado fosse marcado e tratado como ausente — o que, na
   prática, recria a B com custo de recodificação.
2. **Tratamento proposto por tipo de entrada:**

   | Entrada | Proposta |
   | --- | --- |
   | CFR 30 | Caminho atual, sem adaptação (regressão obrigatória) |
   | CFR 60 (e múltiplos de 30) | Grade B; primeira candidata à liberação |
   | CFR 25 | Grade B; liberar só se a RA-17 mostrar janelas elegíveis suficientes |
   | CFR 24 | Grade B; risco alto pela cobertura de 80% — provavelmente manter recusado |
   | VFR | Grade B se todas as vagas tiverem quadro a ≤ 16,7 ms e nenhuma lacuna > 0,2 s |
   | PTS repetido ou regressivo | Recusar (`UNRELIABLE_TIMESTAMPS`), sem reordenar |
   | Lacuna > 0,2 s | Recusar ou segmentar; nunca interpolar |

3. **Quality gate proposto:** cobertura genuína por janela ≥ 80% (mesma regra das
   features), maior lacuna ≤ 0,2 s (mesmo limite do contador), erro máximo ≤ meio
   período (16,7 ms), e o relatório de cadência anexado ao resultado para auditoria.

## Caso real: vídeo de celular enviado pelo WhatsApp

Primeira gravação nativa medida (24/11/2026). Só metadados; o vídeo não entra no
Git. Mesmo arquivo salvo com dois nomes (`WhatsApp Video 2026-11-17 at
09.11.01.mp4` e `1000214629.mp4`), SHA-256 `604a35c5…d391d7e542`.

| Medida | Valor |
| --- | --- |
| Codec e resolução | H.264, 478×850 (recomprimido pelo WhatsApp) |
| Declarado | `r_frame_rate` 30/1; `avg_frame_rate` 30,006 |
| Quadros e duração | 217 quadros, 7,23 s |
| Intervalo entre quadros | mediana 33,323 ms; mín. 33,244; máx. 33,411 |
| Cadência (`diagnose_cadence`) | VFR |
| Regra do motor (±0,5 ms) | **recusa**: 58 de 217 quadros fora; desvio máximo 1,445 ms |
| Estratégia B | 217 de 217 vagas genuínas, 0 lacunas, 0 duplicatas; erro máx. 1,445 ms, médio 0,462 ms |

Um vídeo comum "30 FPS" de celular, depois do WhatsApp, já não passa na regra
atual: a recusa vem de variação de ~1 ms, não de outra taxa de quadros. Na API
real a resposta esperada é `UNSUPPORTED_TIMING`; não foi confirmado no motor,
porque o bundle do modelo não estava disponível (ver abaixo). Para a RA-17: a
tolerância de 0,5 ms parece mais estrita do que a variação típica de celular, e
a estratégia B absorve esse caso sem perder ou duplicar quadros.

## Bloqueio para testar a análise real

Nesta máquina a API só roda em modo demo. Faltam, em `models/` (ignorado pelo Git):

- `models/stage5_1/rf_v1/random_forest.joblib`, `feature_schema.json` e
  `artifact_receipt.json` — bundle congelado do RF, a ser fornecido por Rafael
  (ver [ra08_integration.md](../ra08_integration.md#provisionamento)).
- `models/pretrained/pose_landmarker_full_float16_official.task` — público, pode
  ser baixado da fonte oficial e conferido pelo SHA-256.

Sem o bundle, o modo real responde `503 MODEL_UNAVAILABLE` e não foi possível
confirmar o comportamento do motor nos vídeos deste estudo.

## Próximos passos

1. **Rafael:** enviar o bundle do RF (`models/stage5_1/rf_v1/` com o recibo) para testar a análise real; indicar os 6 recortes (2 por exercício, só treino/validação, sem os
   participantes 4, 7 e 9) e transferi-los por meio privado; revisar este relatório.
2. **Emersom:** preencher o manifesto e rodar `--clip` nos recortes; gravar vídeos
   nativos de celular a 24/25/60 FPS e VFR para separar de variantes artificiais.
3. Com a revisão, escolher a estratégia e só então iniciar o EM-14.

## Limitações

- Conteúdo sintético, sem pessoas, pose ou movimento real.
- Todas as variantes são reamostragens do FFmpeg; nenhuma é gravação nativa.
- A regra de 0,5 ms foi reproduzida, não executada no motor real.
- Só MP4/H.264 sem perdas; codecs com B-frames e rotação de celular não foram testados.
- Tempos de execução medidos em vídeo 96×32 e não representam vídeos reais.
