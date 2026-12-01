"""Análise de uma série de poses ao vivo com o mesmo pós-pose do upload.

Recebe poses já calculadas (uma vez por quadro), monta a grade de 30 Hz com os instantes reais
de captura e aplica features, Random Forest congelado, votos e contador v2. Não treina, não
reescreve nenhuma etapa científica e não grava nada em disco.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

import numpy as np

from src.data.supervised_processing import motion_review
from src.features.extraction import aggregate_windows, compute_frame_features
from src.models.temporal_grid import GridError, assemble_grid, plan_grid
from src.models.video_engine import classify_pose_arrays
from src.counting.counter_v2 import AdaptiveConfig, pair_arm_events
from src.pipeline.real_analysis import _short_curl_forearm, count_classification
from src.pose.quality import landmark_masks, temporal_analysis

logger = logging.getLogger(__name__)

MIN_GRID_SLOTS = 30  # uma janela de 1 s a 30 Hz
TIP_CURL_SIDE_VIEW = "TIP_CURL_SIDE_VIEW"
DISPLAY_MIN_WINDOWS = 2  # só mostra o nome com ao menos 2 janelas elegíveis...
DISPLAY_MIN_AGREEMENT = 2 / 3
DISPLAY_RECENT_WINDOWS = 4  # a tela vota só nas últimas ~4 s de janelas elegíveis...
DISPLAY_RECENT_MIN_WINDOWS = 3  # ...com pelo menos 3 delas...
DISPLAY_RECENT_MIN_AGREEMENT = 0.75  # ...e 3 de 4 concordando (transição de postura pisca menos)  # ...e o líder com >= 2/3 dos votos (evita piscar no início da série)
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
    # Só para o feedback do LLM: arrays por quadro da grade (atributos e pontos) que `summarize_motion` lê.
    arrays: dict | None = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        if self.display_exercise == _FROM_EXERCISE:
            object.__setattr__(self, "display_exercise", self.exercise)


def display_exercise_for(exercise: str | None, votes: dict, eligible_windows: int,
                         min_windows: int = DISPLAY_MIN_WINDOWS, min_agreement: float = DISPLAY_MIN_AGREEMENT) -> str | None:
    """Exercício a mostrar na tela: só quando o voto está claramente decidido."""
    total = sum(votes.values())
    if exercise is None or eligible_windows < min_windows or total <= 0:
        return None
    return exercise if max(votes.values()) / total >= min_agreement else None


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


def _classify(times: np.ndarray, poses: list, width: int, height: int, predictor):
    """Grade de 30 Hz + features + RF (o mesmo pós-pose do upload); None quando não há grade utilizável."""
    times, poses = bridge_gaps(times, poses)
    try:
        plan = plan_grid(times)
    except GridError:
        return None  # FPS medido abaixo do mínimo, PTS repetido etc.: sem resultado, sem inventar
    if len(plan.slot_kind) < MIN_GRID_SLOTS:
        return None
    arrays = assemble_grid(plan, {int(i): poses[int(i)] for i in plan.needed_frames})
    metadata = {"video": {"pose_input_width": width, "pose_input_height": height}}
    return classify_pose_arrays(arrays, width, height, predictor, metadata=metadata)


def window_features(times_ms: np.ndarray, poses: list, width: int, height: int, predictor=None) -> np.ndarray | None:
    """Atributos (36,) da última janela de 1 s (30 posições da grade); None se ela não for elegível.

    Usado pelo segmentador a cada 0,5 s. Mesmos atributos e mesma elegibilidade do RF, pelo caminho
    enxuto medido offline (`scripts/evaluate_exercise_segmenter.py::window_features`): sem o relatório
    descritivo de qualidade e sem o RF, que custam ~80% do tempo e não entram na decisão."""
    times = np.asarray(times_ms, dtype=np.float64)
    if len(times) < 2 or len(times) != len(poses):
        return None
    times, poses = bridge_gaps(times, poses)
    try:
        plan = plan_grid(times)
    except GridError:
        return None
    n = len(plan.slot_kind)
    if n < MIN_GRID_SLOTS:
        return None
    arrays = assemble_grid(plan, {int(i): poses[int(i)] for i in plan.needed_frames})
    last = slice(n - MIN_GRID_SLOTS, n)
    selected = {k: arrays[k][last] for k in ("landmarks", "world_landmarks", "pose_detected", "timestamp_msec_raw")}
    raw = selected["timestamp_msec_raw"]
    selected["frame_index"] = np.arange(MIN_GRID_SLOTS)
    selected["timestamp_ms"] = np.rint(raw - raw[0]).astype(np.int64)
    masks = landmark_masks(selected["landmarks"], selected["pose_detected"])
    motion = temporal_analysis(selected, width, height)
    static = masks["valid_landmark"]
    temporal_xy = np.zeros_like(static)
    temporal_xy[1:] = static[:-1] & static[1:]
    temporal_xy &= motion["observed_pair"] & ~motion["candidate_jump_xy"]
    index, stamps = selected["frame_index"], motion["time_ms"]
    computed = compute_frame_features(selected["landmarks"][..., :2], static, temporal_xy, index, stamps, width, height)
    rows = aggregate_windows(computed["values"], computed["valid"], index, stamps, MIN_GRID_SLOTS, MIN_GRID_SLOTS, .8)["rows"]
    if len(rows) != 1:
        return None
    row = rows[0]
    table = {k: np.asarray([row[k]]) for k in ("values", "frame_start", "frame_end")}
    mark, = motion_review(selected, {"valid_temporal_pair_xy": temporal_xy}, stamps,
                          computed["normalization"], width, height, table)["windows"]
    if not row["valid"].all() or mark["reasons"] or not np.isfinite(row["values"]).all():
        return None
    return np.asarray(row["values"], dtype=float)


def observed_repetitions(count) -> int | None:
    """Ao vivo: repetições observadas quando o contador v2 (conservador) se abstém por qualidade.

    O contador v2 recusa o número diante de qualquer falha de observação (buraco de quadros da rede,
    articulação perdida), mesmo com os ciclos completos detectados. No ao vivo isso apagava séries
    reais (11 roscas pareadas, status inconclusivo). Aqui contamos os ciclos completos detectados:
    rosca = pares sincronizados dos dois braços (ou os soltos, se não houver pares); demais = eventos.
    O upload continua usando só o número confirmado."""
    if count.exercise == "bicep_curls":
        arms = count.per_arm or {}
        left, right = arms.get("left", {}).get("events", []), arms.get("right", {}).get("events", [])
        if not left and not right:
            return None
        paired = pair_arm_events({"events": left}, {"events": right}, AdaptiveConfig())
        if paired is None:
            return max(len(left), len(right)) or None
        pairs, singles = paired
        return (len(pairs) if pairs else len(singles)) or None
    return len(count.events) or None


FEEDBACK_ARRAYS = ("frame_features", "frame_features_valid", "landmarks", "mask_valid_landmark")


def feedback_arrays(arrays: dict) -> dict:
    """Subconjunto (referências, sem cópia) dos arrays que o resumo de ângulos do LLM precisa."""
    return {k: arrays[k] for k in FEEDBACK_ARRAYS if k in arrays}


def analyze_pose_sequence(times_ms: np.ndarray, poses: list[tuple[bool, np.ndarray, np.ndarray]],
                          width: int, height: int, predictor) -> LiveAnalysis:
    """Reanalisa uma série: `poses[i]` = (detectada, landmarks (33, 5), mundo (33, 5)) no instante `times_ms[i]`."""
    times = np.asarray(times_ms, dtype=np.float64)
    if len(times) != len(poses):
        raise ValueError("times_ms e poses devem ter o mesmo tamanho.")
    if len(times) < 2:
        return NO_RESULT
    analysis = _classify(times, poses, width, height, predictor)
    if analysis is None:
        return NO_RESULT
    eligible = int(analysis.metadata.get("eligible_windows", 0))
    if analysis.result.status != "success":
        return LiveAnalysis(None, None, eligible, None)
    count = count_classification(analysis)
    repetitions = count.repetitions if count.status == "ok" else observed_repetitions(count)
    if os.environ.get("LIVE_DEBUG") == "1":
        arms = {side: [round(e["target_timestamp_msec"] / 1000, 2) for e in info.get("events", [])]
                for side, info in (count.per_arm or {}).items()}
        logger.info("live-count: exercicio=%s status=%s reps=%s modo=%s picos_por_braco=%s avisos=%s",
                    analysis.result.exercise, count.status, count.repetitions, count.motion_mode, arms,
                    [w for w in (count.warnings or [])][:3])
    tip = TIP_CURL_SIDE_VIEW if _short_curl_forearm(analysis, count) else None
    exercise = analysis.result.exercise
    features = np.asarray([w["features"] for w in analysis.windows if w["eligible"]], dtype=float)
    # Tela: voto só das últimas janelas, para trocar logo de exercício quando a série começou com
    # outro movimento (ex.: andando, que o RF chama de rosca). O resultado final usa a série inteira.
    recent = [w["prediction"] for w in analysis.windows if w["eligible"] and w.get("prediction")][-DISPLAY_RECENT_WINDOWS:]
    recent_votes = {c: recent.count(c) for c in set(recent)}
    recent_leader = max(recent_votes, key=recent_votes.get) if recent_votes else None
    return LiveAnalysis(exercise, repetitions, eligible, tip,
                        display_exercise_for(recent_leader, recent_votes, len(recent), DISPLAY_RECENT_MIN_WINDOWS,
                                             DISPLAY_RECENT_MIN_AGREEMENT), features, feedback_arrays(analysis.arrays))
