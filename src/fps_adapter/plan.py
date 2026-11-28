"""Plano de quadros para 30 Hz (EM-14): funções puras, sem FFmpeg, modelo ou E/S.

Recebe os timestamps reais de cada quadro e decide, sem inventar observações:
- PASSTHROUGH: o vídeo já cumpre a regra do motor (RA-03) e segue intacto;
- ADAPT: cada vaga de 30 Hz tem um quadro real exclusivo, deslocado no máximo
  `max_shift_ms`; quadros excedentes (ex.: 60 FPS) podem ser descartados;
- REJECT: seria preciso duplicar, interpolar ou reordenar quadros.

Estratégia B do estudo EM-13 (docs/reports/em13_fps_study_v1.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field

TARGET_FPS = 30.0
# Regras do motor (src/models/video_engine.py): FPS declarado ±0,001 e PTS ±0,5 ms.
ENGINE_FPS_TOLERANCE = 0.001
ENGINE_PTS_TOLERANCE_S = 0.0005
# ffprobe imprime tempos com 6 casas decimais.
PTS_ROUNDING_S = 0.000002


@dataclass(frozen=True)
class AdapterPolicy:
    """Limites do adaptador. Valores iniciais NÃO validados cientificamente (RA-17)."""

    max_shift_ms: float = 3.0
    """Maior deslocamento permitido entre o PTS real de um quadro e sua vaga de 30 Hz."""
    allow_decimation: bool = True
    """Permite descartar quadros excedentes (ex.: 60 FPS → 30). Nunca duplica."""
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
    unused_source_frames: int = 0
    max_shift_ms: float | None = None
    mean_shift_ms: float | None = None
    nominal_fps: float | None = None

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

    period = 1 / TARGET_FPS
    tol = period / 2
    n_slots = int(span * TARGET_FPS + 0.5 + 1e-9) + 1
    selected: list[int] = []
    shifts: list[float] = []
    gaps = 0
    j = 0
    for k in range(n_slots):
        t = pts[0] + k * period
        while j + 1 < n and abs(pts[j + 1] - t) <= abs(pts[j] - t):
            j += 1
        err = pts[j] - t
        if abs(err) <= tol + PTS_ROUNDING_S and (not selected or selected[-1] != j):
            selected.append(j)
            shifts.append(abs(err) * 1000)
        else:
            gaps += 1

    plan.slots, plan.gaps = n_slots, gaps
    plan.unused_source_frames = n - len(set(selected))
    plan.max_shift_ms = round(max(shifts), 3) if shifts else None
    plan.mean_shift_ms = round(sum(shifts) / len(shifts), 3) if shifts else None

    if gaps:
        plan.code = "UNSUPPORTED_FPS"
        plan.reason = (f"{gaps} de {n_slots} vagas de 30 Hz ficariam sem quadro real; "
                       "completar exigiria duplicar quadros.")
        return plan
    if plan.unused_source_frames and not policy.allow_decimation:
        plan.code, plan.reason = "UNSUPPORTED_FPS", "Descarte de quadros desabilitado na política."
        return plan
    if plan.max_shift_ms is not None and plan.max_shift_ms > policy.max_shift_ms:
        plan.code = "UNSUPPORTED_FPS" if plan.unused_source_frames else "UNSUPPORTED_TIMING"
        plan.reason = (f"Deslocamento de até {plan.max_shift_ms:.3g} ms excede o limite de "
                       f"{policy.max_shift_ms:g} ms.")
        return plan

    plan.decision, plan.selected, plan.code = "ADAPT", selected, None
    plan.reason = "Cada vaga de 30 Hz recebe um quadro real exclusivo."
    return plan
