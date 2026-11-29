# Protocolo pré-registrado da RA-17

## Hipótese e critérios

A grade de 30 Hz preserva a inferência em CFR de 30 FPS e permite analisar cadências
derivadas usando o Random Forest, o esquema, as máscaras e o contador v2 congelados.

- Identidade em 100% dos `ref30`: os oito campos de `AnalysisResult`, votos,
  previsões por janela e todos os arrays legados devem coincidir byte a byte.
- Para cada cadência, a mesma classe em pelo menos 95% dos clipes com classe
  conclusiva no modo estrito. Contar como divergência toda variante inconclusiva
  cuja referência tinha classe. Também informar o denominador total, a concordância
  de resultado no total e todos os inconclusivos.
- Diferença absoluta de contagem de até uma repetição em pelo menos 90% dos
  clipes com contagem numérica nos dois modos. Informar o número de pares
  comparáveis e a cobertura de contagem. Sem pares comparáveis, o critério falha.
- Comparar previsões por janela pelo índice inicial e calcular o P95 da diferença
  absoluta em cada uma das 36 colunas para pares finitos das janelas alinhadas.
  Informar janelas ausentes, inelegíveis, tempo e erro nas nove referências humanas.
- Com identidade confirmada, o menor FPS CFR derivado aprovado define o
  `MIN_FPS`. Se nenhum abaixo de 30 passar, usar 29 FPS e registrar o resultado
  VFR separadamente. Se a identidade falhar e exigir mudanças científicas, parar
  a integração.

## Amostra e variantes

Usar todos os segmentos disponíveis em
`data/processed/supervised_preparation/stage4_3*/v1/segments/` com participante
registrado, vídeo-fonte local e intervalo inclusivo em `pose/metadata.json`.
Quando a preparação reutiliza uma pose anterior, seguir o `pose_path` de
`segment_result.json` e conferir se o intervalo coincide nos dois recibos.
Excluir os participantes 4, 7 e 9 antes de abrir as fontes. O estudo é interno
ao MM-Fit, com recortes de treino e validação já conhecidos.

- `ref30`: regravação a 30 FPS, analisada em `strict` e `grid30`.
- `fps25`, `fps24`, `fps20` e `fps15`: escolher o quadro original mais
  próximo de cada instante-alvo e regravar com o mesmo codec e encoder.
- `vfr`: deslocar PTS em até 5 ms e descartar aproximadamente 2% dos quadros,
  com padrão determinístico.
- `fps60dup`: sequência sintética em 60 FPS, duplicando quadros apenas na
  geração do teste para verificar a seleção de quadros pelo motor.

Usar o recorte w12 verificado por SHA-256 como teste independente de identidade.
Registrar em separado eventuais gravações nativas de celular e as respectivas
referências disponíveis. Nenhuma gravação real ou vídeo derivado entra no Git.
O FFmpeg é usado apenas para gerar os arquivos de avaliação.
