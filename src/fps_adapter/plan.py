"""Plano de quadros para 30 Hz (EM-14): funções puras, sem FFmpeg, modelo ou E/S.

Recebe os timestamps reais de cada quadro e decide:
- PASSTHROUGH: o vídeo já cumpre a regra do motor (RA-03) e segue intacto;
- ADAPT: cada vaga de 30 Hz recebe um quadro real, deslocado no máximo
  `max_shift_ms`; quadros excedentes (ex.: 60 FPS) podem ser descartados;
  falhas nas BORDAS (primeiro/último meio segundo) são cortadas junto com os
  quadros de fora; falhas ISOLADAS no meio repetem o quadro anterior, até
  `max_repeat_ratio` das vagas (a repetição pode deixar a contagem indisponível);
- REJECT: falhas seguidas, falhas demais (24/25 FPS, travamentos), timestamps
  fora de ordem ou deslocamento acima do limite. Nunca interpola nem reordena.

Estratégia B do estudo EM-13 (docs/reports/em13_fps_study_v1.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median

TARGET_FPS = 30.0
# Regras do motor (src/models/video_engine.py): FPS declarado ±0,001 e PTS ±0,5 ms.
ENGINE_FPS_TOLERANCE = 0.001
ENGINE_PTS_TOLERANCE_S = 0.0005
# ffprobe imprime tempos com 6 casas decimais.
PTS_ROUNDING_S = 0.000002


@dataclass(frozen=True)
class AdapterPolicy:
    """Limites do adaptador. Valores iniciais NÃO validados cientificamente (RA-17)."""

    max_shift_ms: float = 8.0
    """Maior deslocamento entre o PTS real de um quadro e sua vaga de 30 Hz
    (≈ 1/4 do período; gravação de celular medida: 4,9 ms)."""
    allow_decimation: bool = True
    """Permite descartar quadros excedentes (ex.: 60 FPS → 30)."""
    max_decimation_shift_ms: float = 3.0
    """Limite mais estrito quando há descarte: aceita múltiplos de 30 (60, 120),
    não conversões irregulares como 50 → 30 (deslocamentos de até 6,7 ms)."""
    max_repeat_ratio: float = 0.02
    """Fração máxima de vagas preenchidas repetindo o quadro anterior. 0 desliga."""
    max_rate_deviation: float = 0.005
    """Desvio relativo máximo da taxa real para 30 ou 60 FPS que é corrigido esticando
    o relógio (29,97 e 59,94 FPS ficam a 0,1%). O tremor é medido depois dessa correção."""
    edge_trim_slots: int = 15
    """Falha dentro das primeiras/últimas N vagas (15 = 0,5 s) é cortada em vez de
    repetida: o quadro repetido quebra o elo temporal usado pelo contador."""
    max_seconds: float = 30.0
    """Mesmo limite de duração do contrato REST v1."""


@dataclass
class FramePlan:
    decision: str
    """PASSTHROUGH, ADAPT ou REJECT."""
    code: str | None = None
    reason: str = ""
    selected: list[int] = field(default_factory=list)
    """Índices dos quadros de origem usados, na ordem das vagas de 30 Hz."""
    source_frames: int = 0
    slots: int = 0
    gaps: int = 0
    """Vagas sem quadro real próprio."""
    repeated_slots: int = 0
    """Vagas preenchidas repetindo o quadro anterior (falhas isoladas)."""
    longest_gap_slots: int = 0
    trimmed_start_frames: int = 0
    trimmed_end_frames: int = 0
    """Quadros de origem cortados nas bordas para não repetir quadro."""
    unused_source_frames: int = 0
    max_shift_ms: float | None = None
    mean_shift_ms: float | None = None
    nominal_fps: float | None = None
    measured_fps: float | None = None
    """Taxa real estimada pela mediana dos intervalos."""
    time_scale: float = 1.0
    """Fator aplicado ao relógio do vídeo (ex.: 29,97/30 = 0,999). 1 = sem ajuste."""

    def summary(self) -> dict:
        data = {k: v for k, v in self.__dict__.items() if k != "selected"}
        data["selected_count"] = len(self.selected)
        return data


def passes_engine_rule(pts: list[float], declared_fps: float | None) -> bool:
    """Reproduz as duas checagens do motor: FPS declarado e PTS quadro a quadro."""
    if not pts or declared_fps is None or abs(declared_fps - TARGET_FPS) > ENGINE_FPS_TOLERANCE:
        return False
    t0 = pts[0]
    return all(abs((p - t0) - i / TARGET_FPS) <= ENGINE_PTS_TOLERANCE_S for i, p in enumerate(pts))


def _grid_slots(pts: list[float]) -> tuple[list[int | None], list[float]]:
    """Vagas de 30 Hz: índice do quadro real mais próximo de cada vaga ou None.

    A grade é centralizada pela mediana dos resíduos dos quadros próximos dela, não
    ancorada só no primeiro quadro: o tremor de um quadro não desloca todos os outros.
    Quadros a mais de 1/4 de período da grade (ex.: os ímpares de 60 FPS) não votam.
    """
    period = 1 / TARGET_FPS
    tol = period / 2
    residuals = [(p - pts[0]) - round((p - pts[0]) / period) * period for p in pts]
    near = [r for r in residuals if abs(r) < period / 4]
    origin = pts[0] + (median(near) if near else 0.0)
    n_slots = int((pts[-1] - origin) * TARGET_FPS + 0.5 - 1e-6) + 1  # empate exato não cria vaga extra
    slots: list[int | None] = []
    shifts: list[float] = []
    last_used: int | None = None
    j = 0
    for k in range(n_slots):
        t = origin + k * period
        while j + 1 < len(pts) and abs(pts[j + 1] - t) <= abs(pts[j] - t):
            j += 1
        err = pts[j] - t
        if abs(err) <= tol + PTS_ROUNDING_S and last_used != j:
            slots.append(j)
            shifts.append(abs(err) * 1000)
            last_used = j
        else:
            slots.append(None)
    return slots, shifts


def _edge_trim(slots: list[int | None], n: int, edge: int) -> tuple[int, int]:
    """Primeiro e último quadro de origem a manter para eliminar falhas nas bordas."""
    gaps = [k for k, s in enumerate(slots) if s is None]
    start, end = 0, n - 1
    lead = [k for k in gaps if k < edge]
    trail = [k for k in gaps if k >= len(slots) - edge]
    if lead:
        start = next((s for s in slots[max(lead) + 1:] if s is not None), start)
    if trail:
        end = next((s for s in reversed(slots[:min(trail)]) if s is not None), end)
    return start, end


def plan_frames(pts: list[float], declared_fps: float | None,
                policy: AdapterPolicy = AdapterPolicy()) -> FramePlan:
    n = len(pts)
    plan = FramePlan(decision="REJECT", source_frames=n)
    if n < 2:
        plan.code, plan.reason = "INVALID_VIDEO", "Vídeo com menos de dois quadros."
        return plan
    if any(b <= a for a, b in zip(pts, pts[1:])):
        plan.code = "UNRELIABLE_TIMESTAMPS"
        plan.reason = "Timestamps repetidos ou regressivos; o adaptador não reordena nem corrige."
        return plan
    span = pts[-1] - pts[0]
    plan.nominal_fps = (n - 1) / span if span > 0 else None
    if span + 1 / TARGET_FPS > policy.max_seconds + PTS_ROUNDING_S:
        plan.code, plan.reason = "VIDEO_TOO_LONG", f"Duração acima de {policy.max_seconds:g} s."
        return plan
    if passes_engine_rule(pts, declared_fps):
        plan.decision, plan.selected = "PASSTHROUGH", list(range(n))
        plan.slots, plan.max_shift_ms, plan.mean_shift_ms = n, 0.0, 0.0
        plan.reason = "Já é 30 FPS CFR dentro da tolerância do motor."
        return plan

    # Relógio levemente diferente de 30/60 FPS (29,97, 59,94…): estima a taxa real e
    # estica o tempo para a taxa-alvo, para não confundir um relógio constante com tremor.
    # Taxa = períodos-base contidos em cada intervalo / duração total: imune ao tremor
    # (que se cancela) e a quadros perdidos (um intervalo duplo conta como 2 períodos).
    intervals = [b - a for a, b in zip(pts, pts[1:])]
    plan.measured_fps = round(1 / median(intervals), 4)
    for base in (TARGET_FPS, 2 * TARGET_FPS):
        periods = sum(max(1, round(d * base)) for d in intervals)
        estimated = periods / span
        if abs(estimated / base - 1) <= policy.max_rate_deviation:
            plan.measured_fps = round(estimated, 4)
            plan.time_scale = estimated / base
            break
    if plan.time_scale != 1.0:
        pts = [pts[0] + (p - pts[0]) * plan.time_scale for p in pts]

    slots, shifts = _grid_slots(pts)
    start, end = (0, n - 1)
    if policy.edge_trim_slots and None in slots:
        start, end = _edge_trim(slots, n, policy.edge_trim_slots)
        if (start, end) != (0, n - 1) and end - start >= 1:
            # Recalcula a grade ancorada no novo primeiro quadro; índices voltam a ser do original.
            sub_slots, shifts = _grid_slots(pts[start:end + 1])
            slots = [None if s is None else s + start for s in sub_slots]
        else:
            start, end = 0, n - 1
    plan.trimmed_start_frames, plan.trimmed_end_frames = start, n - 1 - end
    n_slots = len(slots)

    gaps = sum(1 for s in slots if s is None)
    longest = run = 0
    for s in slots:
        run = run + 1 if s is None else 0
        longest = max(longest, run)
    plan.slots, plan.gaps, plan.longest_gap_slots = n_slots, gaps, longest
    kept = end - start + 1
    plan.unused_source_frames = kept - len({s for s in slots if s is not None})
    plan.max_shift_ms = round(max(shifts), 3) if shifts else None
    plan.mean_shift_ms = round(sum(shifts) / len(shifts), 3) if shifts else None

    if gaps:
        allowed = int(policy.max_repeat_ratio * n_slots)
        if longest > 1 or gaps > allowed or slots[0] is None:
            plan.code = "UNSUPPORTED_FPS"
            plan.reason = (f"{gaps} de {n_slots} vagas de 30 Hz ficariam sem quadro real "
                           f"(maior falha: {longest} seguida(s)); só falhas isoladas, até "
                           f"{allowed}, podem repetir o quadro anterior.")
            return plan
    if plan.unused_source_frames and not policy.allow_decimation:
        plan.code, plan.reason = "UNSUPPORTED_FPS", "Descarte de quadros desabilitado na política."
        return plan
    if (plan.unused_source_frames and plan.max_shift_ms is not None
            and plan.max_shift_ms > policy.max_decimation_shift_ms):
        plan.code = "UNSUPPORTED_FPS"
        plan.reason = (f"Reduzir esta taxa para 30 FPS deslocaria quadros em até {plan.max_shift_ms:.3g} ms "
                       f"(limite para descarte: {policy.max_decimation_shift_ms:g} ms).")
        return plan
    if plan.max_shift_ms is not None and plan.max_shift_ms > policy.max_shift_ms:
        plan.code = "UNSUPPORTED_FPS" if plan.unused_source_frames else "UNSUPPORTED_TIMING"
        plan.reason = (f"Deslocamento de até {plan.max_shift_ms:.3g} ms excede o limite de "
                       f"{policy.max_shift_ms:g} ms.")
        return plan

    selected: list[int] = []
    for s in slots:
        selected.append(selected[-1] if s is None else s)  # falha isolada: repete o anterior
    plan.decision, plan.selected, plan.code = "ADAPT", selected, None
    plan.repeated_slots = gaps
    trimmed = plan.trimmed_start_frames + plan.trimmed_end_frames
    parts = ["Cada vaga de 30 Hz recebe um quadro real"]
    if trimmed:
        parts.append(f"{trimmed} quadro(s) cortado(s) nas bordas para não repetir quadro")
    if gaps:
        parts.append(f"{gaps} falha(s) isolada(s) no meio repete(m) o quadro anterior")
    plan.reason = "; ".join(parts) + "."
    return plan
