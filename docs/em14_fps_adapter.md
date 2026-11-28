# EM-14 — Adaptador de FPS para MP4

Responsável: Emersom. Revisão e validação científica: Rafael (RA-17).
Código: [`src/fps_adapter/`](../src/fps_adapter/). Testes: [`tests/test_fps_adapter.py`](../tests/test_fps_adapter.py).
Estudo que o fundamenta: [EM-13](reports/em13_fps_study_v1.md).

> **Não está ligado à API.** O módulo é isolado e nada no fluxo atual muda até a
> RA-17 decidir a liberação. Não altera modelo, features, contador ou contrato REST.

## O que faz

O motor RA-03 só aceita MP4 com FPS declarado 30 ± 0,001 e cada quadro em
`i × 1000/30` ms ± 0,5 ms. O adaptador prepara a entrada para essa regra sem
interpolar nem reordenar, repetindo um quadro só em falhas isoladas, usando a estratégia B do EM-13 (grade de 30 Hz por
timestamps):

| Entrada | Decisão | Saída |
| --- | --- | --- |
| Já cumpre a regra do motor | `passthrough` | O próprio arquivo, intacto; nada é escrito |
| ≈30 FPS com variação até 8 ms (ex.: celular/WhatsApp) | `adapted` | Mesmos quadros, cada um na sua vaga de 30 Hz |
| 29,97 / 59,94 FPS (e taxas até ±0,5% de 30/60) | `adapted` | O relógio é esticado para 30/60 FPS (0,1% em NTSC) antes de medir o tremor; duração muda na mesma proporção |
| ≈30 FPS com quadro perdido no primeiro/último meio segundo | `adapted` | A borda até a falha é cortada; nada é repetido |
| ≈30 FPS com quadros perdidos isolados no meio (câmera) | `adapted` | Cada falha de uma vaga repete o quadro anterior; até 2% das vagas, nunca duas seguidas; aviso de que a contagem pode ficar indisponível |
| 60 FPS (ou múltiplos de 30, deslocamento ≤ 3 ms) | `adapted` | Um quadro a cada dois; nenhum duplicado |
| 50 FPS e outras conversões irregulares | `rejected` (`UNSUPPORTED_FPS`) | Deslocariam quadros em até 6,7 ms |
| 24, 25 FPS ou travamentos | `rejected` (`UNSUPPORTED_FPS`) | 17–20% das vagas ou falhas seguidas: duplicação demais |
| Variação acima do limite | `rejected` (`UNSUPPORTED_TIMING` / `UNSUPPORTED_FPS`) | — |
| PTS repetido ou regressivo | `rejected` (`UNRELIABLE_TIMESTAMPS`) | Não reordena nem corrige |
| Mais de 30 s | `rejected` (`VIDEO_TOO_LONG`) | — |
| Sem FFmpeg/ffprobe | `rejected` (`ADAPTER_UNAVAILABLE`) | O chamador mantém o fluxo atual |

### Garantias

- **Pixels idênticos.** Os quadros escolhidos são decodificados e regravados com
  x264 sem perdas (`-qp 0`) no mesmo `pix_fmt` (`yuv420p`/`yuvj420p`); os testes
  comparam `framemd5` de origem e saída. Outros formatos (ex.: 10 bits de iPhone)
  são convertidos para `yuv420p` e marcados em `report.pixel_format.converted`.
- **Só o tempo muda.** Cada quadro é deslocado no máximo `max_shift_ms`
  (padrão 8 ms; 1,445 e 4,889 ms nos dois vídeos reais medidos). Exceção: falhas
  isoladas repetem o quadro anterior.
- **Original preservado.** O SHA-256 é conferido antes e depois; divergência gera
  exceção.
- **Saída verificada.** Antes de devolver, o adaptador lê a saída de novo e confere
  a regra do motor; os testes conferem também com `inspect_video` e
  `check_timestamp` do próprio `src/models/video_engine.py`.
- **Limpeza.** Em qualquer falha, a saída parcial é apagada. O diretório de
  trabalho pertence ao chamador.
- **Rotação.** O FFmpeg entrega quadros já rotacionados, como o OpenCV faz ao ler
  o original; a saída não carrega metadado de rotação.

## API do módulo

```python
from pathlib import Path
from src.fps_adapter import AdapterPolicy, adapt_to_30fps

result = adapt_to_30fps(Path(upload_path), Path(tmpdir), AdapterPolicy())
result.status       # "passthrough" | "adapted" | "rejected"
result.code         # código do contrato REST quando rejected, senão None
result.message      # motivo legível
result.output_path  # arquivo a analisar (original ou tmpdir/adapted_30fps.mp4)
result.warning      # "[FPS_ADAPTED] ..." para AnalysisResult.warnings quando adapted
result.report       # proveniência: hashes, cadência, plano, pix_fmt, tempos
```

`plan_frames(pts, declared_fps, policy)` é a parte pura e pode ser usada sem FFmpeg.

## Integração proposta (para Rafael decidir)

Ponto natural: na API, depois de gravar o upload no diretório temporário e antes
de chamar `analyze_video`. Sugestão, atrás de uma variável desligada por padrão:

```python
if settings.fps_adapter_enabled:                # FPS_ADAPTER=on; padrão off
    adapted = adapt_to_30fps(video_path, tmpdir)
    if adapted.status == "rejected" and adapted.code != "ADAPTER_UNAVAILABLE":
        return error_response(422, adapted.code, adapted.message)
    if adapted.status != "rejected":
        video_path = adapted.output_path
result = analyze_video(str(video_path))
if settings.fps_adapter_enabled and adapted.warning:
    result.warnings.append(adapted.warning)
```

- `ADAPTER_UNAVAILABLE` cai no comportamento atual (o motor recusa como hoje).
- O aviso `[FPS_ADAPTED]` já é exibido pelo React (o prefixo é ocultado).
- Os códigos de recusa são os mesmos do contrato atual; o React já os explica.
- Registrar `result.report` no log de diagnóstico da análise.
- FFmpeg passa a ser dependência do servidor quando a variável estiver ligada.

## Verificação

Comandos (FFmpeg 9.1, Python 3.14.7, ambiente da API):

```powershell
.\.venv-api\Scripts\python.exe -m pytest tests/test_fps_adapter.py -q -p no:cacheprovider
# 18 passed
```

Caso real (vídeo de celular enviado pelo WhatsApp, 217 quadros, 7,2 s; o vídeo
não está no repositório), com o bundle `models-rf-v1` e a API em modo real:

| Entrada | Resposta da API |
| --- | --- |
| Original (30,0059 FPS, desvio até 1,445 ms) | 422 `UNSUPPORTED_FPS` |
| Saída do adaptador (217/217 quadros, pixels idênticos) | 200, `bicep_curls`, repetições `null` (contador inconclusivo) |

Isso mostra que o vídeo passa a ser **aceito**; não mostra que a classificação ou a
contagem estão corretas. Essa avaliação é a RA-17.

## Limitações

- `max_shift_ms = 8`, `max_decimation_shift_ms = 3`, `max_repeat_ratio = 0,02`,
  `max_rate_deviation = 0,005` e a
  aceitação de 60 FPS são propostas, não limites validados.
- **Repetição de quadros (desvio da recomendação do EM-13, por decisão do Emersom):**
  numa falha isolada no meio do vídeo o quadro anterior é repetido. **Medido:** no
  vídeo de câmera (1 quadro perdido no início), repetir deixou o braço esquerdo com
  `invalid_observation_or_temporal_link` e a contagem `null`; cortar os 2 quadros
  iniciais em vez de repetir deu 3 repetições bilaterais (3 + 3 por braço). Por
  isso falhas nas bordas (`edge_trim_slots = 15`, 0,5 s) são cortadas, e a repetição
  ficou só para falhas no meio, com aviso de que a contagem pode ficar
  indisponível. A RA-17 deve decidir se a repetição no meio fica ou vira recusa.
  Repetições e cortes estão em `report.plan` e no aviso.
- Não aceita 24/25 FPS: pela análise do EM-13, ficariam no limite da cobertura de
  80% das janelas, e completar a grade exigiria duplicar quadros.
- Testado só com H.264 em MP4; HEVC de iPhone, 10 bits e B-frames longos não
  foram testados.
- O custo cresce com a resolução: decodifica o vídeo inteiro e regrava sem perdas
  (≈2 s para 478×850, 7 s). Os arquivos temporários sem perdas são grandes.
- Os timestamps vêm do ffprobe; o motor usa os do OpenCV. Nos casos medidos
  coincidem (desvio máximo 1,444 ms no OpenCV e 1,445 ms no ffprobe).

## Taxa real e centralização da grade

A taxa é estimada contando quantos períodos de 30 (ou 60) FPS cabem em cada intervalo
e dividindo pela duração: o tremor se cancela e um quadro perdido conta como dois
períodos, em vez de parecer um relógio mais lento. Se a taxa estiver a até 0,5% de
30 ou 60 FPS, os tempos são esticados para a taxa exata (29,97 → 30: 0,1%; a
velocidade calculada dos movimentos muda na mesma proporção). A grade de 30 Hz é
centralizada pela mediana dos resíduos dos quadros, e não ancorada só no primeiro,
para que o tremor de um quadro não desloque todos os outros. Antes disso, um vídeo de
29,97 FPS perfeitamente regular era recusado a partir de ~8 s, porque o atraso de
0,1% por quadro se acumulava.
