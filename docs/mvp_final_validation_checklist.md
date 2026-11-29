# Checklist de aceite final do MVP 1.0

Use este checklist depois da validação técnica da RA-06. Registre evidências
com data, commit, ambiente e resultado esperado. A Issue RA-06 fica aberta
até cumprir os critérios de avaliação externa.

## Verificação técnica concluída em 29/11/2026

- [x] Checkout limpo inicializou o modo real com os modelos versionados e
  `engine_available: true`. [Smoke](reports/mvp_1_0_smoke_2026_11_29.md)
- [x] A grade preservou 57/57 resultados a 30 FPS e o estudo confirmou
  o mínimo operacional de 15 FPS. [Validação RA-17](reports/ra17_fps_validation_v1.md)
- [x] Os quatro cenários HTTP e os uploads em viewport móvel de 390 × 844
  foram verificados. [Resultados ponta a ponta](reports/mvp_1_0_smoke_2026_11_29.md)
- [x] Regressões Python, React e estudo EM-13 registrados.
  [Comandos e resultados](reports/mvp_1_0_smoke_2026_11_29.md)
- [x] Três gravações reais de celular foram aceitas por upload HTTP local
  em `grid30` e recusadas em `strict`. [Smoke de formato](reports/mvp_1_0_phone_smoke_v1.md)

## Upload manual pelo celular

- [ ] Provisionar o bundle congelado e confirmar `engine_available: true`.
- [ ] Usar a rede local e a configuração de API e React do
  [guia RA-08](ra08_integration.md#primeiro-upload-pelo-celular).
- [ ] Registrar aparelho, navegador, codec, FPS, duração e tamanho. Testar
  um MP4 de 30 FPS e uma gravação nativa com FPS variável, até 30 s e 100 MiB,
  com uma pessoa e um exercício completo no quadro.
- [ ] Conferir seleção, prévia, envio, espera e exibição do exercício,
  contagem, confiança indisponível e avisos. Confirmar o modo `real`.
- [ ] Conferir a resposta para entrada incompatível ou inconclusiva e a
  possibilidade de trocar o vídeo. Registrar falhas de codec separadas
  das falhas de análise. Manter demonstrações em uma execução separada.

## Avaliação externa e aceite

- [x] Pré-registrar exercícios, inclusão, métricas e tratamento de contagens
  indisponíveis. [Protocolo](reports/external_eval_protocol_v1.md)
- [ ] Usar vídeos autorizados de pessoas externas ao MM-Fit. Registrar
  exercício e ciclos completos por revisão humana. Para rosca alternada,
  anotar os braços e a modalidade antes de comparar.
- [ ] Separar erro de classificação, erro de contagem e casos inconclusivos.
  Reportar cobertura, contagens exatas e erro nas contagens comparáveis
  com seus denominadores.
- [ ] Documentar falhas de enquadramento, pausas, FPS e casos de baixa
  observabilidade. Manter os resultados separados das métricas do experimento
  congelado e das nove referências exploratórias do contador v2.
- [ ] Rafael revisa método, hashes e análise. Emersom revisa o fluxo de
  upload, prévia, erros e apresentação dos oito campos. Registrar o aceite e
  as pendências na Issue RA-06.
