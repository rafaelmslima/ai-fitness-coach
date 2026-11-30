"""Análise de uma série de poses ao vivo com o mesmo pós-pose do upload.

Recebe poses já calculadas (uma vez por quadro), monta a grade de 30 Hz com os instantes reais
de captura e aplica features, Random Forest congelado, votos e contador v2. Não treina, não
reescreve nenhuma etapa científica e não grava nada em disco.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from src.models.temporal_grid import GridError, assemble_grid, plan_grid
from src.models.video_engine import classify_pose_arrays
from src.pipeline.real_analysis import _short_curl_forearm, count_classification

MIN_GRID_SLOTS = 30  # uma janela de 1 s a 30 Hz
TIP_CURL_SIDE_VIEW = "TIP_CURL_SIDE_VIEW"
DISPLAY_MIN_WINDOWS = 2  # só mostra o nome com ao menos 2 janelas elegíveis...
DISPLAY_MIN_AGREEMENT = 2 / 3  # ...e o líder com >= 2/3 dos votos (evita piscar no início da série)
_FROM_EXERCISE = "__from_exercise__"


@dataclass(frozen=True, slots=True)
class LiveAnalysis:
    exercise: str | None  # None: ainda sem janela elegível ou sem maioria estrita
    repetitions: int | None  # None: indisponível (nunca zero por falta de dado)
    eligible_windows: int
    tip: str | None = None
    # Só para a tela: exercício mostrado ao vivo. Não altera `exercise` (resultado final da série).
    display_exercise: str | None = _FROM_EXERCISE
    # Atributos (n, 36) das janelas elegíveis, para o filtro de exercício ao fechar a série.
    features: np.ndarray | None = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        if self.display_exercise == _FROM_EXERCISE:
            object.__setattr__(self, "display_exercise", self.exercise)


def display_exercise_for(exercise: str | None, votes: dict, eligible_windows: int) -> str | None:
    """Exercício a mostrar na tela: só quando o voto está claramente decidido."""
    total = sum(votes.values())
    if exercise is None or eligible_windows < DISPLAY_MIN_WINDOWS or total <= 0:
        return None
    return exercise if max(votes.values()) / total >= DISPLAY_MIN_AGREEMENT else None


NO_RESULT = LiveAnalysis(None, None, 0, None)
BRIDGE_ABOVE_MS = 60.0  # lacunas maiores que isto recebem quadros interpolados (a grade só interpola até 70 ms)
BRIDGE_MAX_MS = 200.0  # lacunas maiores que isto (câmera travou, pessoa saiu) continuam vazias
EMPTY_POSE = (False, np.full((33, 5), np.nan), np.full((33, 5), np.nan))


def bridge_gaps(times_ms: np.ndarray, poses: list) -> tuple[np.ndarray, list]:
    """Cobre perdas e atrasos curtos de entrega interpolando quadros dentro da lacuna.

    Na rede, o tremor de ±15 ms e as perdas de ~3% criam lacunas de 80-100 ms entre quadros a 20 FPS; a
    grade de 30 Hz só interpola até 70 ms e deixaria posições vazias no meio da repetição (o contador v2
    fica inconclusivo). Os quadros inseridos ficam sobre o segmento linear entre os vizinhos, a mesma
    interpolação que `assemble_grid` aplica, só que sobre lacunas de até 200 ms e apenas quando os dois
    vizinhos têm pose. Série sem lacunas é devolvida sem mudança, então 15/20/30 FPS regulares seguem
    idênticos ao upload. Só vale para o ao vivo: o upload usa os PTS originais.
    """
    times = np.asarray(times_ms, dtype=np.float64)
    gaps = np.diff(times)
    wide = np.flatnonzero((gaps > BRIDGE_ABOVE_MS) & (gaps <= BRIDGE_MAX_MS))
    if wide.size == 0:
        return times, poses
    out_times, out_poses, start = [], [], 0
    for i in wide:
        out_times.extend(times[start:i + 1])
        out_poses.extend(poses[start:i + 1])
        inserted = int(np.ceil(gaps[i] / BRIDGE_ABOVE_MS)) - 1
        left, right = poses[i], poses[i + 1]
        for j in range(1, inserted + 1):
            alpha = j / (inserted + 1)
            out_times.append(times[i] + alpha * gaps[i])
            if left[0] and right[0]:
                landmarks, world = np.empty((33, 5)), np.empty((33, 5))
                for target, a, b in ((landmarks, left[1], right[1]), (world, left[2], right[2])):
                    target[:, :3] = a[:, :3] + alpha * (b[:, :3] - a[:, :3])
                    target[:, 3:] = np.minimum(a[:, 3:], b[:, 3:])
                out_poses.append((True, landmarks, world))
            else:
                out_poses.append(EMPTY_POSE)
        start = i + 1
    out_times.extend(times[start:])
    out_poses.extend(poses[start:])
    return np.asarray(out_times), out_poses


def analyze_pose_sequence(times_ms: np.ndarray, poses: list[tuple[bool, np.ndarray, np.ndarray]],
                          width: int, height: int, predictor) -> LiveAnalysis:
    """Reanalisa uma série: `poses[i]` = (detectada, landmarks (33, 5), mundo (33, 5)) no instante `times_ms[i]`."""
    times = np.asarray(times_ms, dtype=np.float64)
    if len(times) != len(poses):
        raise ValueError("times_ms e poses devem ter o mesmo tamanho.")
    if len(times) < 2:
        return NO_RESULT
    times, poses = bridge_gaps(times, poses)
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
    exercise = analysis.result.exercise
    features = np.asarray([w["features"] for w in analysis.windows if w["eligible"]], dtype=float)
    return LiveAnalysis(exercise, repetitions, eligible, tip,
                        display_exercise_for(exercise, analysis.votes, eligible), features)
