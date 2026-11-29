"""Uma rodada adaptativa preliminar; v1 preservada em counter.py."""

from collections import deque
from dataclasses import asdict, dataclass, field
import math

import numpy as np

from src.counting.counter import CountResult, CycleMachine
from src.features.extraction import FEATURE_NAMES, validate_sequence


@dataclass(frozen=True)
class AdaptiveConfig:
    version: str = "RA04-adaptive-v2"
    lower_quantile: float = .1
    upper_quantile: float = .9
    target_fraction: float = .3
    baseline_fraction: float = .7
    minimum_knee_range_deg: float = 25.
    minimum_elbow_range_deg: float = 35.
    minimum_shoulder_range_deg: float = 35.
    minimum_ankle_range_body: float = .35
    smoothing_seconds: float = .034
    minimum_state_seconds: float = .02
    minimum_cycle_seconds: float = .35
    minimum_between_reps_seconds: float = .35
    maximum_cycle_seconds: float = 8.
    maximum_gap_seconds: float = .2
    minimum_observation_seconds: float = .5
    bilateral_sync_seconds: float = .2
    curl_mode: str = "auto"
    # Com pares dominantes, conta os pares e avisa sobre movimentos sem par em vez
    # de abster. 1/3 = no máximo 1 solto para cada 3 pares. 0 restaura a abstenção
    # para qualquer mistura de pares e soltos.
    max_unpaired_per_pair: float = 1 / 3
    max_invalid_run_frames: int = 2

    def __post_init__(self):
        for key, value in asdict(self).items():
            if key in ("version", "curl_mode", "max_unpaired_per_pair", "max_invalid_run_frames"):
                continue
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError("Parâmetros numéricos devem ser positivos e finitos.")
        if not 0 < self.lower_quantile < self.upper_quantile < 1:
            raise ValueError("Quantis devem ser ordenados em (0,1).")
        if not 0 < self.target_fraction < self.baseline_fraction < 1:
            raise ValueError("Histerese relativa inválida.")
        if self.minimum_cycle_seconds >= self.maximum_cycle_seconds:
            raise ValueError("Durações mínima/máxima inválidas.")
        if self.curl_mode not in ("auto", "bilateral", "alternating", "left", "right"):
            raise ValueError("Modalidade de rosca não suportada.")
        ratio = self.max_unpaired_per_pair
        if type(ratio) not in (int, float) or not math.isfinite(ratio) or not 0 <= ratio < 1:
            raise ValueError("max_unpaired_per_pair deve estar em [0, 1).")
        if type(self.max_invalid_run_frames) is not int or self.max_invalid_run_frames < 0:
            raise ValueError("max_invalid_run_frames deve ser um inteiro não negativo.")


@dataclass
class RefinedCountResult(CountResult):
    per_arm: dict = field(default_factory=dict)
    motion_mode: str | None = None

    def to_dict(self):
        result = super().to_dict()
        result.update(per_arm=self.per_arm, motion_mode=self.motion_mode)
        return result


def _channels(exercise, values, valid, times, frames, temporal, cols, ranges, config):
    """Calibra com observações válidas e pausa a FSM durante falhas curtas."""
    n = len(values)
    usable = valid[:, cols].all(axis=1) & np.isfinite(values[:, cols]).all(axis=1)
    for j in cols:
        usable &= (values[:, j] >= 0) & ((values[:, j] <= 180) if j < 6 else True)
    hard_breaks = np.zeros(n, bool)
    breaks = np.zeros(n, bool)
    if n > 1:
        hard_breaks[1:] = (np.diff(frames) != 1) | (np.diff(times) > config.maximum_gap_seconds * 1000)
        breaks[1:] = hard_breaks[1:] | ~temporal[1:, cols].all(axis=1)
    held = np.zeros(n, bool)
    if config.max_invalid_run_frames:
        invalid_runs = np.flatnonzero(np.diff(np.r_[False, ~usable, False])).reshape(-1, 2)
        for begin, end in invalid_runs:
            if (begin > 0 and end < n and end - begin <= config.max_invalid_run_frames
                    and not hard_breaks[begin:end + 1].any()
                    and times[end] - times[begin - 1] <= config.maximum_gap_seconds * 1000):
                held[begin:end] = True
                # As ligações que tocam os quadros ausentes não têm observação dos dois lados.
                breaks[begin:end + 1] = False
    smoothed = np.full((n, len(cols)), np.nan)
    activation = np.full(n, np.nan)
    states = np.full(n, "unarmed", dtype="U16")
    phases = np.full(n, "invalid", dtype="U16")
    trace_count = np.zeros(n, np.int64)
    uninterrupted = usable | held
    resets = breaks | ~uninterrupted
    chunks, start = [], None
    for i in range(n):
        if start is not None and (not uninterrupted[i] or breaks[i]):
            chunks.append((start, i)); start = None
        if usable[i] and start is None:
            start = i
    if start is not None:
        chunks.append((start, n))
    events, extrema, calibrations, issues = [], [], [], []
    baseline_seen, longest = False, 0.
    for start, end in chunks:
        observed = np.flatnonzero(usable[start:end]) + start
        duration = (times[end-1] - times[start]) / 1000
        longest = max(longest, duration)
        buffer = deque()
        for i in observed:
            buffer.append(i)
            while buffer and times[i] - times[buffer[0]] > config.smoothing_seconds * 1000 + 1e-6:
                buffer.popleft()
            smoothed[i] = np.median(values[np.array(buffer)[:, None], np.array(cols)], axis=0)
        raw = smoothed[observed]
        low = np.quantile(raw, config.lower_quantile, axis=0)
        high = np.quantile(raw, config.upper_quantile, axis=0)
        span = high - low
        dynamic = bool(np.all(span >= np.array(ranges)))
        if exercise == "squats":
            stationary_base = bool(np.all(raw >= 160))
        elif exercise == "bicep_curls":
            stationary_base = bool(np.all(raw >= 150))
        else:
            stationary_base = bool(np.all(raw[:, :2] <= 40) and np.all(raw[:, 2] <= .5))
        calibrations.append({"frame_start": int(frames[start]), "frame_end": int(frames[end-1]),
            "low": low.tolist(), "high": high.tolist(), "span": span.tolist(),
            "minimum_ranges": list(ranges), "dynamic_range_sufficient": dynamic,
            "whole_contiguous_chunk_used_without_labels": True})
        if not dynamic and not stationary_base:
            issues.append("insufficient_excursion_or_partial_observation")
            continue
        if dynamic:
            # Limitar somente a ativação derivada; nunca alterar landmarks/features brutos.
            scaled = np.clip((raw - low) / span, 0, 1)
            signal = scaled.mean(axis=1)
            if exercise == "jumping_jacks":
                signal = 1 - signal  # Base fechada sempre tem ativação alta.
        else:
            signal = np.ones(len(observed))
        activation[observed] = signal
        machine = CycleMachine(config)
        previous = start - 1
        for i in observed:
            states[previous + 1:i] = machine.state
            trace_count[previous + 1:i] = len(events) + len(machine.events)
            value = activation[i]
            phase = "baseline" if value >= config.baseline_fraction else ("target" if value <= config.target_fraction else "transition")
            if machine.step(phase, times[i]/1000, int(frames[i])):
                resets[i] = True; issues.append("cycle_timeout")
            phases[i], states[i] = phase, machine.state
            baseline_seen |= machine.state == "baseline"
            trace_count[i] = len(events) + len(machine.events)
            previous = i
        for event in machine.events:
            events.append({**event, "number": len(events)+1})
        # Picos/vales são evidência diagnóstica, não um contador que ignore a FSM.
        for k in range(1, len(signal)-1):
            if signal[k] > signal[k-1] and signal[k] >= signal[k+1] and signal[k] >= config.baseline_fraction:
                extrema.append({"kind": "baseline_peak", "frame_index": int(frames[observed[k]]), "timestamp_msec": float(times[observed[k]])})
            if signal[k] < signal[k-1] and signal[k] <= signal[k+1] and signal[k] <= config.target_fraction:
                extrema.append({"kind": "target_valley", "frame_index": int(frames[observed[k]]), "timestamp_msec": float(times[observed[k]])})
    if n == 0 or longest + 1e-9 < config.minimum_observation_seconds:
        issues.append("insufficient_continuous_observation")
    if not baseline_seen:
        issues.append("no_confirmed_baseline")
    if resets.any():
        issues.append("invalid_observation_or_temporal_link")
    issues = sorted(set(issues))
    return {"repetitions": None if issues else len(events), "observed_complete_cycles": len(events),
        "events": events, "issues": issues, "calibrations": calibrations, "extrema": extrema,
        "usable": usable, "smoothed": smoothed, "activation": activation, "states": states,
        "phases": phases, "resets": resets, "held": held, "trace": trace_count, "longest": longest,
        "baseline_seen": bool(baseline_seen)}


def pair_arm_events(left, right, config):
    """Pareia eventos dos dois braços. Devolve (pares, soltos) ou None se ambíguo."""
    L, R, used, pairs = left["events"], right["events"], set(), []
    singles = []
    for event in L:
        candidates = [j for j, other in enumerate(R) if j not in used
            and abs(event["target_timestamp_msec"]-other["target_timestamp_msec"]) <= config.bilateral_sync_seconds*1000
            and min(event["completion_timestamp_msec"],other["completion_timestamp_msec"]) > max(event["start_timestamp_msec"],other["start_timestamp_msec"])]
        if len(candidates) > 1:
            return None
        if candidates:
            j = candidates[0]; used.add(j); other = R[j]
            pairs.append({"arms": ["left","right"], "start_frame": min(event["start_frame"],other["start_frame"]),
                "end_frame": max(event["end_frame"],other["end_frame"]),
                "start_timestamp_msec": min(event["start_timestamp_msec"],other["start_timestamp_msec"]),
                "target_timestamp_msec": (event["target_timestamp_msec"]+other["target_timestamp_msec"])/2,
                "completion_timestamp_msec": max(event["completion_timestamp_msec"],other["completion_timestamp_msec"])})
        else:
            singles.append({**event,"arms":["left"]})
    singles += [{**e,"arms":["right"]} for j,e in enumerate(R) if j not in used]
    singles.sort(key=lambda e:e["target_timestamp_msec"])
    return pairs, singles


def consolidate_arms(left, right, config):
    """Pares sincronizados contam uma vez; eventos alternados contam por braço.

    Mistura de pares e eventos soltos: se os soltos forem no máximo
    `max_unpaired_per_pair` dos pares, conta só os pares (modo bilateral_partial;
    os soltos viram aviso em count_repetitions_v2). Caso contrário, abstém.
    """
    if left["repetitions"] is None or right["repetitions"] is None:
        return None, "undetermined_quality", [], ["one_or_both_arms_inconclusive"]
    paired = pair_arm_events(left, right, config)
    if paired is None:
        return None, "undetermined_pairing", [], ["ambiguous_arm_event_pairing"]
    pairs, singles = paired
    L, R = left["events"], right["events"]
    if pairs and singles:
        if config.curl_mode == "alternating" or len(singles) > config.max_unpaired_per_pair * len(pairs):
            return None, "mixed", [], ["mixed_simultaneous_and_unpaired_events"]
        mode, combined = "bilateral_partial", pairs
    elif pairs:
        mode, combined = "bilateral", pairs
    elif not singles:
        mode, combined = "no_complete_cycle", []
    elif not L or not R:
        mode, combined = "left_only" if L else "right_only", singles
    elif all(a["arms"] != b["arms"] for a,b in zip(singles,singles[1:])):
        mode, combined = "alternating", singles
    else:
        return None, "mixed", [], ["unpaired_events_do_not_form_alternation"]
    if config.curl_mode in ("bilateral","alternating") and mode not in (
            config.curl_mode,"no_complete_cycle") and not (config.curl_mode == "bilateral" and mode == "bilateral_partial"):
        return None, mode, [], ["requested_mode_does_not_match_events"]
    combined = sorted(combined,key=lambda e:e["completion_timestamp_msec"])
    return len(combined), mode, [{**e,"number":i+1} for i,e in enumerate(combined)], []


ARM_NAMES = {"left": "esquerdo", "right": "direito"}


def unpaired_warnings(left, right, config, times):
    """Um aviso legível por movimento sem par, com o intervalo no vídeo e o braço que faltou."""
    paired = pair_arm_events(left, right, config)
    if paired is None:
        return []
    origin = float(times[0]) if len(times) else 0.0
    messages = []
    for event in paired[1]:
        side = event["arms"][0]
        other = "right" if side == "left" else "left"
        start = (event["start_timestamp_msec"] - origin) / 1000
        end = (event["completion_timestamp_msec"] - origin) / 1000
        seconds = lambda value: f"{value:.1f}".replace(".", ",")  # noqa: E731
        messages.append(
            f"[UNPAIRED_NOT_COUNTED] 1 movimento do braço {ARM_NAMES[side]}, entre "
            f"{seconds(start)} e {seconds(end)} s, não teve par no braço {ARM_NAMES[other]} e não foi "
            f"contado. Se você fez essa repetição com os dois braços, estenda e flexione o braço "
            f"{ARM_NAMES[other]} por completo.")
    return messages


def count_repetitions_v2(exercise, values, timestamps_msec, valid, *, feature_names,
                          frame_index=None, temporal_valid=None, config=None):
    config = config or AdaptiveConfig()
    if exercise not in ("squats","bicep_curls","jumping_jacks"):
        raise ValueError("Exercício não suportado.")
    if list(feature_names) != list(FEATURE_NAMES):
        raise ValueError("Ordem das nove features incompatível.")
    values, valid = np.asarray(values), np.asarray(valid)
    if values.ndim != 2 or values.shape[1] != 9 or values.dtype.kind != "f" or valid.shape != values.shape or valid.dtype != np.bool_:
        raise ValueError("Esperadas features float (N,9) e máscaras bool (N,9).")
    n = len(values); frames = np.arange(n,dtype=np.int64) if frame_index is None else np.asarray(frame_index)
    times = np.asarray(timestamps_msec,dtype=float)
    if n:
        validate_sequence(frames,times)
    elif frames.shape != (0,) or times.shape != (0,):
        raise ValueError("Dimensões temporais incompatíveis.")
    temporal = np.ones_like(valid) if temporal_valid is None else np.asarray(temporal_valid)
    if temporal.shape != valid.shape or temporal.dtype != np.bool_:
        raise ValueError("Máscara temporal incompatível.")
    per_arm, mode = {}, None
    if exercise == "bicep_curls":
        channels = {side:_channels(exercise,values,valid,times,frames,temporal,(j,),
                     (config.minimum_elbow_range_deg,),config) for side,j in (("left",2),("right",3))}
        for side, channel in channels.items():
            per_arm[side] = {k:channel[k] for k in ("repetitions","observed_complete_cycles","events","issues","calibrations","extrema")}
            per_arm[side]["held_invalid_frames"] = frames[channel["held"]].tolist()
        if config.curl_mode in ("left","right"):
            chosen = channels[config.curl_mode]
            count,mode,events,issues = chosen["repetitions"],config.curl_mode,chosen["events"],chosen["issues"]
        else:
            count,mode,events,issues = consolidate_arms(channels["left"],channels["right"],config)
        active = list(channels) if config.curl_mode not in ("left","right") else [config.curl_mode]
        base = channels[active[0]]
        smoothed = np.column_stack([channels[s]["smoothed"][:,0] for s in ("left","right")])
        activation = np.column_stack([channels[s]["activation"] for s in ("left","right")])
        states = np.asarray([f"L:{a}|R:{b}" for a,b in zip(channels["left"]["states"],channels["right"]["states"])])
        usable = np.logical_and.reduce([channels[s]["usable"] for s in active])
        resets = np.logical_or.reduce([channels[s]["resets"] for s in active])
        held = np.logical_or.reduce([channels[s]["held"] for s in active])
        cols = [2,3]; calibrations = per_arm; extrema = []
    else:
        cols = [0,1] if exercise == "squats" else [4,5,6]
        ranges = [config.minimum_knee_range_deg]*2 if exercise == "squats" else [config.minimum_shoulder_range_deg]*2+[config.minimum_ankle_range_body]
        base = _channels(exercise,values,valid,times,frames,temporal,tuple(cols),ranges,config)
        count, events, issues = base["repetitions"],base["events"],base["issues"]
        usable,resets,smoothed,activation,states = (base[k] for k in ("usable","resets","smoothed","activation","states"))
        held = base["held"]
        calibrations,extrema = base["calibrations"],base["extrema"]
    trace = np.asarray([sum(e["completion_timestamp_msec"] <= t+1e-6 for e in events) for t in times],dtype=np.int64)
    warnings = ["[PRELIMINARY] Rodada adaptativa única; não é avaliação externa independente.",
        "[BATCH_ADAPTATION] Quantis usam apenas pontos válidos de cada trecho contínuo completo, sem rótulos; não é streaming causal.",
        "[BOUNDARIES] Não completar ciclos artificiais nas bordas para reproduzir contagens humanas."]
    if temporal_valid is None:
        warnings.append("[TEMPORAL_MASK_NOT_SUPPLIED] Sem máscara temporal de landmarks.")
    warnings += [f"[INCONCLUSIVE] {reason}" for reason in issues]
    if mode == "bilateral_partial":
        warnings += unpaired_warnings(channels["left"], channels["right"], config, times)
    summary = {"frames":n,"required_feature_indices":cols,"valid_frames":int(usable.sum()),
        "valid_fraction":float(usable.mean()) if n else 0.,"inconclusive_reasons":issues,
        "adaptive_ranges":calibrations,"extrema_candidates":extrema,
        "baseline_seen":base["baseline_seen"],"reset_frames":int(resets.sum()),
        "held_invalid_frames":int(held.sum()),
        "rule":"normalized amplitude + hysteresis + independent FSMs; no interpolation across gaps"}
    diagnostics={"summary":summary,"frame_index":frames.copy(),"timestamp_msec":times.copy(),
        "raw_features":values.copy(),"feature_valid":valid.copy(),"required_valid":usable,
        "smoothed_signals":smoothed,"activation":activation,"state":states,
        "observed_count":trace,"reset":resets,"held_invalid":held}
    observed = len(events)
    return RefinedCountResult(exercise,"ok" if count is not None else "inconclusive",count,observed,
        events,warnings,asdict(config),diagnostics,per_arm,mode)
