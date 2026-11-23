"""Contagem preliminar de ciclos completos; sem atividade, técnica ou classificação."""

from dataclasses import asdict, dataclass, field
from collections import deque
import math

import numpy as np

from src.features.extraction import FEATURE_NAMES, feature_schema, validate_sequence


@dataclass(frozen=True)
class CounterConfig:
    version: str = "RA04-preliminary-v1"
    squat_bottom_deg: float = 110.
    squat_top_deg: float = 160.
    curl_flexed_deg: float = 60.
    curl_extended_deg: float = 150.
    jack_closed_shoulder_deg: float = 40.
    jack_open_shoulder_deg: float = 100.
    jack_closed_ankles_body: float = .5
    jack_open_ankles_body: float = .9
    smoothing_seconds: float = .067
    minimum_state_seconds: float = .06
    minimum_cycle_seconds: float = .4
    minimum_between_reps_seconds: float = .4
    maximum_cycle_seconds: float = 8.
    maximum_gap_seconds: float = .2
    minimum_observation_seconds: float = .5
    curl_mode: str = "bilateral"

    def __post_init__(self):
        for key, value in asdict(self).items():
            if key not in ("version", "curl_mode") and (type(value) not in (int, float) or not math.isfinite(value)):
                raise ValueError("Parâmetros numéricos devem ser finitos.")
        for low, high in ((self.squat_bottom_deg, self.squat_top_deg), (self.curl_flexed_deg, self.curl_extended_deg),
                          (self.jack_closed_shoulder_deg, self.jack_open_shoulder_deg)):
            if not 0 <= low < high <= 180:
                raise ValueError("Limiares angulares devem ser ordenados em [0,180].")
        if not 0 <= self.jack_closed_ankles_body < self.jack_open_ankles_body:
            raise ValueError("Limiares de abertura inválidos.")
        for key, value in asdict(self).items():
            if key.endswith("seconds") and (not math.isfinite(value) or value <= 0):
                raise ValueError("Tempos devem ser positivos e finitos.")
        if self.minimum_cycle_seconds >= self.maximum_cycle_seconds:
            raise ValueError("Duração máxima deve superar a mínima.")
        if self.curl_mode not in ("bilateral", "left", "right"):
            raise ValueError("Rosca alternada/automática não suportada; selecione bilateral, left ou right.")


@dataclass
class CountResult:
    exercise: str
    status: str
    repetitions: int | None
    observed_complete_cycles: int
    events: list[dict]
    warnings: list[str]
    config: dict
    diagnostics: dict = field(repr=False)

    def to_dict(self):
        return {"exercise": self.exercise, "status": self.status, "repetitions": self.repetitions,
                "observed_complete_cycles": self.observed_complete_cycles, "events": self.events,
                "warnings": self.warnings, "config": self.config,
                "preliminary": True, "diagnostics": self.diagnostics["summary"]}


def temporal_feature_mask(landmark_temporal_mask):
    mask = np.asarray(landmark_temporal_mask)
    if mask.ndim != 2 or mask.shape[1] != 33 or mask.dtype != np.bool_:
        raise ValueError("Máscara temporal deve ser bool (N,33).")
    return np.column_stack([mask[:, list(item["landmarks"])].all(axis=1) for item in feature_schema()])


class CycleMachine:
    """baseline -> outbound -> target -> returning -> baseline (+1)."""
    def __init__(self, config):
        self.config = config
        self.events = []
        self.last_count = -math.inf
        self.resets = []
        self.reset()

    def reset(self):
        self.state = "unarmed"
        self.candidate = None
        self.candidate_since = None
        self.cycle_start = None
        self.cycle_start_frame = None
        self.target_time = None

    def interrupt(self, time, frame, reason):
        self.resets.append({"timestamp_msec": float(time * 1000), "frame_index": int(frame), "reason": reason})
        self.reset()

    def step(self, phase, time, frame):
        config = self.config
        timed_out = self.cycle_start is not None and time - self.cycle_start > config.maximum_cycle_seconds
        if timed_out:
            self.interrupt(time, frame, "cycle_timeout_not_activity_detection")
        if phase != self.candidate:
            self.candidate, self.candidate_since = phase, time
        confirmed = time - self.candidate_since + 1e-9 >= config.minimum_state_seconds
        if self.state == "unarmed":
            if phase == "baseline" and confirmed:
                self.state = "baseline"
            return timed_out
        if self.state == "baseline" and phase != "baseline":
            self.state = "outbound"
            self.cycle_start, self.cycle_start_frame = time, frame
        if self.state == "outbound":
            if phase == "target" and confirmed:
                self.state, self.target_time = "target", time
            elif phase == "baseline" and confirmed:
                self.state, self.cycle_start = "baseline", None
        elif self.state in ("target", "returning"):
            if phase != "target":
                self.state = "returning"
            elif confirmed:
                self.state = "target"
            if phase == "baseline" and confirmed:
                elapsed = time - self.cycle_start
                if elapsed + 1e-9 >= config.minimum_cycle_seconds and time - self.last_count + 1e-9 >= config.minimum_between_reps_seconds:
                    self.events.append({"number": len(self.events) + 1,
                        "start_frame": int(self.cycle_start_frame), "end_frame": int(frame),
                        "start_timestamp_msec": float(self.cycle_start * 1000),
                        "target_timestamp_msec": float(self.target_time * 1000),
                        "completion_timestamp_msec": float(time * 1000), "cycle_seconds": float(elapsed)})
                    self.last_count = time
                else:
                    self.resets.append({"timestamp_msec": float(time * 1000), "frame_index": int(frame), "reason": "cycle_too_fast"})
                self.state, self.cycle_start, self.target_time = "baseline", None, None
        return timed_out


def signal_columns(exercise, config):
    if exercise == "squats":
        return (0, 1)
    if exercise == "bicep_curls":
        return {"bilateral": (2, 3), "left": (2,), "right": (3,)}[config.curl_mode]
    if exercise == "jumping_jacks":
        return (4, 5, 6)
    raise ValueError("Exercício não suportado pelo contador.")


def phase_for(exercise, signal, config):
    if exercise == "squats":
        return "baseline" if np.all(signal >= config.squat_top_deg) else ("target" if np.all(signal <= config.squat_bottom_deg) else "transition")
    if exercise == "bicep_curls":
        return "baseline" if np.all(signal >= config.curl_extended_deg) else ("target" if np.all(signal <= config.curl_flexed_deg) else "transition")
    closed = np.all(signal[:2] <= config.jack_closed_shoulder_deg) and signal[2] <= config.jack_closed_ankles_body
    opened = np.all(signal[:2] >= config.jack_open_shoulder_deg) and signal[2] >= config.jack_open_ankles_body
    return "baseline" if closed else ("target" if opened else "transition")


def count_repetitions(exercise, values, timestamps_msec, valid, *, feature_names,
                      frame_index=None, temporal_valid=None, config=None):
    """Recebe nove features/frame e máscaras; nunca lê vídeo, CSV ou classificador.

    Conta somente ciclos inteiros contidos no intervalo. Repetitions=None não
    apaga os eventos algorítmicos em partes válidas. Eles não são gabarito nem
    um limite inferior comprovado da quantidade física de repetições.
    """
    config = config or CounterConfig()
    columns = signal_columns(exercise, config)
    if list(feature_names) != list(FEATURE_NAMES):
        raise ValueError("Nome/ordem das nove features incompatível.")
    values, valid = np.asarray(values), np.asarray(valid)
    if values.ndim != 2 or values.shape[1] != 9 or values.dtype.kind != "f" or valid.shape != values.shape or valid.dtype != np.bool_:
        raise ValueError("Esperadas features float (N,9) e máscara bool (N,9).")
    n = len(values)
    frames = np.arange(n, dtype=np.int64) if frame_index is None else np.asarray(frame_index)
    times = np.asarray(timestamps_msec, dtype=float)
    if n:
        validate_sequence(frames, times)
    elif frames.shape != (0,) or times.shape != (0,):
        raise ValueError("Dimensões temporais inválidas.")
    temporal = np.ones_like(valid) if temporal_valid is None else np.asarray(temporal_valid)
    if temporal.shape != valid.shape or temporal.dtype != np.bool_:
        raise ValueError("Máscara temporal de features deve ser bool (N,9).")
    usable = valid[:, columns].all(axis=1) & np.isfinite(values[:, columns]).all(axis=1)
    for column in columns:
        usable &= (values[:, column] >= 0) & ((values[:, column] <= 180) if column < 6 else True)
    smoothed = np.full((n, len(columns)), np.nan)
    phases, states, total = [], [], []
    reset_flags = np.zeros(n, bool)
    machine, buffer = CycleMachine(config), deque()
    asynchronous = False
    async_since = None
    baseline_seen = False
    max_run, run_start = 0., None
    for i in range(n):
        time = times[i] / 1000
        interrupted = i > 0 and (frames[i] != frames[i-1] + 1 or (times[i] - times[i-1]) / 1000 > config.maximum_gap_seconds
                                  or not temporal[i, columns].all())
        if not usable[i] or interrupted:
            machine.interrupt(time, frames[i], "invalid_required_feature" if not usable[i] else "unreliable_temporal_link")
            buffer.clear(); reset_flags[i] = True; run_start = None; async_since = None
        if not usable[i]:
            phases.append("invalid"); states.append("unarmed"); total.append(len(machine.events)); continue
        if run_start is None:
            run_start = time
        max_run = max(max_run, time - run_start)
        buffer.append((time, values[i, list(columns)].copy()))
        while buffer and time - buffer[0][0] > config.smoothing_seconds + 1e-9:
            buffer.popleft()
        smoothed[i] = np.median(np.stack([row for _, row in buffer]), axis=0)
        phase = phase_for(exercise, smoothed[i], config)
        if exercise == "bicep_curls" and config.curl_mode == "bilateral":
            one_arm_only = smoothed[i].min() <= config.curl_flexed_deg and smoothed[i].max() >= config.curl_extended_deg
            if one_arm_only:
                async_since = time if async_since is None else async_since
                asynchronous |= time - async_since + 1e-9 >= config.minimum_state_seconds
            else:
                async_since = None
        if machine.step(phase, time, frames[i]):
            buffer.clear(); reset_flags[i] = True
        baseline_seen |= machine.state == "baseline"
        phases.append(phase); states.append(machine.state); total.append(len(machine.events))
    warnings = ["[PRELIMINARY] Regras exploratórias; precisão em vídeos reais ainda sem referência humana suficiente.",
                "[COMPLETE_CYCLES_ONLY] Ciclos parciais no início/fim não entram; não é a contagem da série MM-Fit completa."]
    inconclusive = []
    if n == 0 or max_run + 1e-9 < config.minimum_observation_seconds:
        inconclusive.append("insufficient_continuous_observation")
    if not baseline_seen:
        inconclusive.append("no_confirmed_baseline")
    if reset_flags.any():
        inconclusive.append("observation_interrupted_or_cycle_timed_out")
    if asynchronous:
        inconclusive.append("unilateral_or_alternating_motion_in_bilateral_mode")
    if temporal_valid is None:
        warnings.append("[TEMPORAL_MASK_NOT_SUPPLIED] Apenas máscaras por frame e limites temporais foram utilizados.")
    if machine.state in ("outbound", "target", "returning"):
        warnings.append("[PARTIAL_TAIL] Um movimento final não completou retorno confirmado à base.")
    warnings += [f"[INCONCLUSIVE] {reason}" for reason in inconclusive]
    count = len(machine.events)
    summary = {"frames": n, "required_feature_indices": list(columns), "valid_frames": int(usable.sum()),
        "valid_fraction": float(usable.mean()) if n else 0., "longest_continuous_observation_seconds": float(max_run),
        "reset_frames": int(reset_flags.sum()), "reset_events": machine.resets, "inconclusive_reasons": inconclusive,
        "baseline_seen": bool(baseline_seen), "final_state": machine.state,
        "count_target": "full cycles wholly inside supplied interval; not full annotated series",
        "no_activity_or_technique_assessment": True}
    diagnostics = {"summary": summary, "frame_index": frames.copy(), "timestamp_msec": times.copy(),
        "raw_features": values.copy(), "feature_valid": valid.copy(), "required_valid": usable,
        "smoothed_signals": smoothed, "phase": np.asarray(phases, dtype="U16"),
        "state": np.asarray(states, dtype="U16"), "observed_count": np.asarray(total, dtype=np.int64), "reset": reset_flags}
    return CountResult(exercise, "inconclusive" if inconclusive else "ok", None if inconclusive else count,
                       count, machine.events, warnings, asdict(config), diagnostics)
