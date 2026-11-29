# Validação RA-17 com MediaPipe real

Os resultados abaixo usam variantes geradas a partir de recortes MM-Fit.
Os limiares foram registrados no [protocolo](ra17_protocol_v1.md).

- Identidade em CFR de 30 FPS: **57/57**.
- Menor cadência CFR aprovada: **15 FPS**.
- Commit avaliado: `33a355a49955bbb13959ebcb76dd10f12ea179ca`.

| Variante | Classe | Resultado total | Contagem ±1 | Contagem numérica | Votos por janela | P95 máx. das 36 colunas | Mediana (s) | Critérios |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| identity30 | 53/53 | 57/57 | 44/44 | 44/57 | 204/204 | 0 | 6.38 | atingidos |
| fps25 | 50/53 | 52/57 | 44/44 | 46/57 | 149/204 | 5.656 | 5.44 | abaixo do limiar |
| fps24 | 51/53 | 53/57 | 44/44 | 45/57 | 149/204 | 6.633 | 5.33 | atingidos |
| fps20 | 51/53 | 53/57 | 44/44 | 45/57 | 150/204 | 8.102 | 4.27 | atingidos |
| fps15 | 51/53 | 53/57 | 44/44 | 47/57 | 150/204 | 8.618 | 3.48 | atingidos |
| vfr | 52/53 | 54/57 | 44/44 | 45/57 | 153/204 | 4.866 | 6.18 | atingidos |
| fps60dup | 53/53 | 57/57 | 43/43 | 44/57 | 204/204 | 5.403 | 6.73 | atingidos |

O critério de classe usa os 53 clipes conclusivos da referência. A coluna
de resultado total também contabiliza os quatro inconclusivos da referência.
Em 15 FPS, a concordância de classe foi 96,23% e as 44 contagens comparáveis
ficaram dentro de uma repetição. Isso confirma `MIN_FPS = 15` pela regra
pré-registrada. Em 25 FPS, a concordância foi 94,34%, abaixo dos 95%
exigidos para essa variante. O mínimo operacional segue a menor cadência
aprovada e cada variante tem seu próprio resultado. A comparação por clipe
inclui o efeito do recorte da última janela. [Adendo](#adendo-janela-final-e-interpretação)

Os sete participantes da amostra são 0, 1, 2, 3, 5, 6 e 8. Os três
recortes w16 de pose reutilizada foram localizados por seus recibos da
preparação. No recorte w12 RA-08, verificado separadamente pelo SHA-256
`86774536a06ddd83390a374a0520497f8954b482a1049495dd9e000eac7ce75c`,
o teste real também confirmou igualdade dos arrays legados e dos oito
campos de `AnalysisResult`. O MP4 sintético a 60 FPS exercita seleção de
quadros e preserva a fase do original. Os testes do planejador a 59,94 FPS
cobrem a seleção de quadros próximos fora da tolerância de `snap`.

Os tempos da tabela são medianas do motor de classificação com seis
processos em paralelo. O JSON inclui os tempos de contagem por recorte.
O P95 por coluna, os hashes dos modelos e dos MP4, as previsões por janela e os resultados
de todos os clipes estão no [JSON](ra17_fps_validation_v1.json).

```powershell
python -m scripts.verify_ra17 --data <raiz-com-dados>/data --output .local/ra17/nova-execucao --workers 6
```

## Referências humanas

| Segmento | Humano | strict | 25 | 24 | 20 | 15 | VFR | 60 sintético |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| w05-row001 | 3 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| w05-row022 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| w05-row028 | 5 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
| w12-row001 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| w12-row022 | 4 | 3 | 3 | 3 | 3 | 3 | 3 | 3 |
| w16-row001 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| w16-row024 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| w16-row031 | 4 | — | — | — | — | — | — | 3 |
| w17-row033 | 4 | 3 | 3 | 3 | 3 | 3 | 3 | 3 |

## Gravação nativa

Os resultados da tabela são todos de recortes regravados. A busca em
`data/external/` e nas pastas acessíveis de `.local/` encontrou recortes e
fixtures já conhecidos. A auditoria posterior verificou o formato de três
vídeos reais de celular. Os clipes ficam fora da avaliação externa cega.
[Smoke de celular](mvp_1_0_phone_smoke_v1.md) · [Checklist de aceite](../mvp_final_validation_checklist.md)

## Adendo: janela final e interpretação

A análise abaixo usa as previsões do JSON original, com as janelas alinhadas
pela posição. A variante perdeu a janela final em todos os 57 recortes CFR
derivados abaixo de 30 FPS e em 55 dos 57 recortes VFR. Na referência, 55
recortes têm 120 quadros e quatro janelas. Os outros dois, `w05-row029` e
`w05-row030`, têm 90 quadros e três janelas. A 25 FPS, o último quadro do
recorte de 120 quadros termina cerca de 6,7 ms antes do último ponto de 30 Hz.
A grade termina em 119 posições, ou em 89 nos recortes mais curtos, e sobra
uma janela incompleta (`PARTIAL_TAIL`).

| Variante | Recortes com janela final perdida | Janelas alinhadas | Previsões trocadas / comparáveis | Perdeu elegibilidade | Ganhou elegibilidade | Votos da referência perdidos no fim |
|---|---:|---:|---:|---:|---:|---:|
| 30 FPS, identidade | 0/57 | 226 | 0/204 | 0 | 0 | 0 |
| 25 FPS | 57/57 | 169 | 1/150 | 1 | 1 | 53 |
| 24 FPS | 57/57 | 169 | 1/150 | 1 | 2 | 53 |
| 20 FPS | 57/57 | 169 | 0/150 | 1 | 2 | 53 |
| 15 FPS | 57/57 | 169 | 0/150 | 1 | 3 | 53 |
| VFR | 55/57 | 171 | 0/153 | 0 | 1 | 51 |
| 60 FPS sintético | 0/57 | 226 | 0/204 | 0 | 0 | 0 |

Previsões comparáveis exigem voto nas duas versões. Ganhos e perdas de
elegibilidade contam apenas janelas presentes nas duas.

A 25 FPS, remover só a última janela explica três das cinco mudanças de
resultado. `w16-row031` perde seu único voto. Em `w17-row002` e
`w17-row004`, a remoção desfaz o empate, e esses dois recortes estavam
fora do denominador de classe conclusiva. Em `w17-row001` uma previsão
alinhada também muda, e em `w17-row026` a penúltima janela também perde
elegibilidade. O critério pré-registrado continua abaixo do limiar a 25 FPS
(50/53). A perda sistemática da última janela impede atribuir esse resultado
ao efeito isolado da reamostragem. A evidência por janela sustenta
`MIN_FPS = 15`, com 150/150 previsões coincidentes nas janelas comparáveis
a 15 FPS e 44/44 contagens a até uma repetição da referência.

```powershell
python -m scripts.verify_ra17 --addendum docs/reports/ra17_fps_validation_v1.json --output docs/reports/ra17_fps_validation_v1_addendum.json
```

[JSON do adendo](ra17_fps_validation_v1_addendum.json)
