# Estudo de FPS (EM-13)

Responsável: Emersom. Ferramentas para medir como vídeos MP4 a 24/25/30/60 FPS e
VFR se comportam frente à exigência atual do motor (30 FPS CFR, PTS dentro de 0,5 ms)
e comparar duas formas de adaptar a entrada para 30 Hz. **Não importa** modelo,
features, Random Forest ou contador, e não altera nada em `src/`.

Relatório: [docs/reports/em13_fps_study_v1.md](../../docs/reports/em13_fps_study_v1.md).

## Requisitos

- FFmpeg e ffprobe no PATH (testado com 9.1; no Windows: `scoop install ffmpeg`).
- Python ≥ 3.12 com `numpy` e `pytest`, num ambiente próprio:

```powershell
py -3.14 -m venv .venv-em13
.\.venv-em13\Scripts\python.exe -m pip install numpy==2.3.4 pytest==9.2.0
```

## Uso

Na pasta `tools/fps_study`:

```powershell
# Testes (puros + FFmpeg com vídeos sintéticos minúsculos; ~5 s)
..\..\.venv-em13\Scripts\python.exe -m pytest

# Estudo sintético: gera vídeos em data/processed/ (ignorado pelo Git) e imprime a tabela
..\..\.venv-em13\Scripts\python.exe -m fps_study.study --out ..\..\data\processed\em13_fps_study

# Recortes reais (quando Rafael liberar): só lê o original e confere o hash no fim
..\..\.venv-em13\Scripts\python.exe -m fps_study.study --out ..\..\data\processed\em13_clips --clip C:\caminho\squats_a.mp4
```

## Módulos

| Arquivo | Conteúdo |
| --- | --- |
| `fps_study/timing.py` | Funções puras: `diagnose_cadence` (CFR_30, CFR_OTHER, VFR, NON_MONOTONIC), `passes_engine_pts_check` (regra de 0,5 ms do motor) e `sample_to_grid` (estratégia B). |
| `fps_study/media.py` | FFmpeg/ffprobe: timestamps por quadro, vídeo-mestre codificado, variantes CFR/VFR, estratégia A, leitura dos índices e hash por quadro. |
| `fps_study/study.py` | Executa as duas estratégias em todas as variantes e grava `report.json` / `clips_report.json`. |

### Vídeo-mestre codificado

Para auditar exatamente qual quadro de origem cada estratégia usou, o mestre
sintético (120 FPS, 96×32, x264 sem perdas) grava o próprio índice em três blocos
de cinza. `read_codes` lê o plano Y cru (`yuv420p`); pedir `gray` ao FFmpeg
reescala a faixa 16–235 e corrompe os códigos. Em recortes reais, duplicatas são
detectadas por `framemd5`.

## Estratégias comparadas

- **A — vídeo intermediário 30 FPS CFR** (`ffmpeg -vf fps=30`): o resultado passa
  na checagem do motor, mas completa a grade repetindo quadros.
- **B — grade de 30 Hz por timestamps** (`sample_to_grid`): cada instante k/30 usa o
  quadro real mais próximo dentro de meio período; nunca repete quadro, não
  interpola e deixa lacunas explícitas; timestamps não monotônicos são recusados.
