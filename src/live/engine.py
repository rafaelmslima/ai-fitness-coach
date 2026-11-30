"""Análise de uma série de poses ao vivo com o mesmo pós-pose do upload.

Recebe poses já calculadas (uma vez por quadro), monta a grade de 30 Hz com os instantes reais
de captura e aplica features, Random Forest congelado, votos e contador v2. Não treina, não
reescreve nenhuma etapa científica e não grava nada em disco.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from src.models.temporal_grid import GridError, assemble_grid, plan_grid
from src.models.video_engine import classify_pose_arrays
from src.pipeline.real_analysis import _short_curl_forearm, count_classification

MIN_GRID_SLOTS = 30  # uma janela de 1 s a 30 Hz
TIP_CURL_SIDE_VIEW = "TIP_CURL_SIDE_VIEW"


@dataclass(frozen=True, slots=True)
class LiveAnalysis:
    exercise: str | None  # None: ainda sem janela elegível ou sem maioria estrita
    repetitions: int | None  # None: indisponível (nunca zero por falta de dado)
    eligible_windows: int
    tip: str | None = None


NO_RESULT = LiveAnalysis(None, None, 0, None)


def analyze_pose_sequence(times_ms: np.ndarray, poses: list[tuple[bool, np.ndarray, np.ndarray]],
                          width: int, height: int, predictor) -> LiveAnalysis:
    """Reanalisa uma série: `poses[i]` = (detectada, landmarks (33, 5), mundo (33, 5)) no instante `times_ms[i]`."""
    times = np.asarray(times_ms, dtype=np.float64)
    if len(times) != len(poses):
        raise ValueError("times_ms e poses devem ter o mesmo tamanho.")
    if len(times) < 2:
        return NO_RESULT
    try:
        plan = plan_grid(times)
    except GridError:
        return NO_RESULT  # FPS medido abaixo do mínimo, PTS repetido etc.: sem resultado, sem inventar
    if len(plan.slot_kind) < MIN_GRID_SLOTS:
        return NO_RESULT
    arrays = assemble_grid(plan, {int(i): poses[int(i)] for i in plan.needed_frames})
    metadata = {"video": {"pose_input_width": width, "pose_input_height": height}}
    analysis = classify_pose_arrays(arrays, width, height, predictor, metadata=metadata)
    eligible = int(analysis.metadata.get("eligible_windows", 0))
    if analysis.result.status != "success":
        return LiveAnalysis(None, None, eligible, None)
    count = count_classification(analysis)
    repetitions = count.repetitions if count.status == "ok" else None
    tip = TIP_CURL_SIDE_VIEW if _short_curl_forearm(analysis, count) else None
    return LiveAnalysis(analysis.result.exercise, repetitions, eligible, tip)
