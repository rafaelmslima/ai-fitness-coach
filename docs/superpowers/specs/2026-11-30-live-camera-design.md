# Treino ao vivo (beta) — desenho

Aprovado por Rafael em 30/11/2026 ("vamos fazer o que você falou").

## Intenção

A pessoa abre a câmera (celular ou notebook), posiciona o aparelho e faz o exercício.
Enquanto se move, a tela mostra o exercício reconhecido e a contagem subindo, e mostra
"Descansando" quando ela para. Precisa funcionar no celular (Android e iPhone) e estar
pronto para a apresentação acadêmica.

## Objetivos

- Exercício, contagem, estado (em movimento, descansando, fora do quadro) e séries na tela,
  com atraso de 1 a 2 s.
- Esqueleto desenhado sobre a imagem da câmera.
- Mesmos resultados do upload para o mesmo trecho de movimento.
- Repouso detectado e medido com dados do MM-Fit.

## Não objetivos

- Retreinar ou alterar o Random Forest, as features, as máscaras ou o contador v2.
- Avaliar técnica, várias pessoas, gravar vídeo ou histórico.
- Mudar o contrato REST v1.

## Anti-objetivos

- Mostrar exercício quando a pessoa está parada (o RF sempre escolhe uma das 3 classes).
- Tratar ausência de pose como repouso.
- Fallback silencioso para mock quando o servidor falha.

## Abordagens consideradas

| Abordagem | Prós | Contras | Decisão |
|---|---|---|---|
| **A. Pose no servidor**: navegador envia JPEG 960 px a ~20 FPS por WebSocket | Mesmo código validado; celular só filma; igual em iPhone e Android | 5–9 Mbit/s de rede; um usuário por vez | **Escolhida** |
| B. Pose no navegador (MediaPipe Web, PR #41) | Esqueleto instantâneo, pouca rede | Diferença de até 20° no cotovelo vs Python (2/3 clipes reprovados); 10–16 FPS no notebook; celular não medido | Descartada para o prazo |
| Retreinar o RF com classe "repouso" | Um modelo só | Invalida modelo congelado e validações; intervalos do MM-Fit são transições ruidosas; atrapalha a comparação com a CNN | Descartada; repouso vira detector separado (cascata já prevista em `docs/architecture.md`) |

Evidência de viabilidade (30/11/2026, notebook do Rafael): pose Python a 25 ms/quadro
em qualquer resolução (~40 FPS máx.). Pipeline completo em quadros JPEG nos 4 controles
(w12 e 3 vídeos de celular): 960 px a 30 e 15 FPS reproduziu 4/4 exercícios e 4/4
contagens do upload; 640 px a 30 FPS perdeu a contagem da rosca do Android.

## Decisões

- **Reanálise da série em andamento**: a cada 1 s, o servidor roda o pipeline do upload
  sobre as poses da série atual (do fim do último repouso até agora). A pose de cada quadro
  é calculada uma única vez. Evita motor incremental novo e o problema de causalidade
  apontado na RA-13; o resultado final de cada série coincide com o do upload.
- **Repouso**: regra de quantidade de movimento (`src/live/rest_detector.py`), calibrada e
  medida nos intervalos entre séries do MM-Fit. Calibração com participantes de treino
  (w05, w11, w14, w16, w19); medição com w17 (validação) e w12. **Proibidos: w13, w18, w20
  (participantes 4, 7 e 9).** Comparação opcional com regressão logística.
- **HTTPS no celular**: `run_demo.py --https` (certificado autoassinado na rede local) e
  `--tunnel` (Cloudflare quick tunnel, se `cloudflared` estiver instalado).
- **Contrato**: `docs/live_contract_v1.md`.
- **Interface**: página "Ao vivo (beta)" no React; upload segue como caminho principal.

## Riscos a medir no protótipo

- Contagem oscilando durante a série (ex.: 7 → 6) por causa da reanálise.
- Tremor de entrega dos quadros: lacunas acima de 70 ms viram posições vazias na grade.
  Por isso o alvo é 20 FPS, não 15.
- Rede e túnel no local da apresentação.
- O rastreador do MediaPipe fica contínuo na sessão (no upload ele reinicia por vídeo).

## Deixado ao executor

Estrutura interna dos módulos, nomes privados, layout visual dentro de
`docs/frontend_guidelines.md`, estratégia de testes de cada parte.
