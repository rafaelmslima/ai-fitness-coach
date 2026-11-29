"""Diagnóstico de cadência e grade de 30 Hz por timestamps (EM-13).

Funções puras, sem FFmpeg, modelo ou dados: recebem tempos de apresentação (s)
na ordem de decodificação e devolvem estatísticas auditáveis.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from statistics import median

TARGET_FPS = 30.0
# Tolerância do motor RA-03: |pts_i - i*1000/30| <= 0,5 ms.
ENGINE_PTS_TOLERANCE_S = 0.0005
# ffprobe imprime tempos com 6 casas decimais.
PTS_ROUNDING_S = 0.000002


@dataclass(frozen=True)
class CadenceReport:
    frames: int
    first_pts: float | None
    last_pts: float | None
    span_seconds: float | None
    median_interval_ms: float | None
    min_interval_ms: float | None
    max_interval_ms: float | None
    nominal_fps: float | None
    monotonic: bool
    repeated_pts: int
    regressions: int
    cfr: bool
    kind: str
    """CFR_30, CFR_OTHER, VFR, NON_MONOTONIC ou TOO_SHORT."""

    def to_dict(self) -> dict:
        return asdict(self)


def diagnose_cadence(pts: list[float], cfr_tolerance_s: float = ENGINE_PTS_TOLERANCE_S) -> CadenceReport:
    """Classifica a cadência sem reordenar nem corrigir timestamps."""
    n = len(pts)
    if n < 3:
        return CadenceReport(n, pts[0] if pts else None, pts[-1] if pts else None, None,
                             None, None, None, None, True, 0, 0, False, "TOO_SHORT")
    deltas = [b - a for a, b in zip(pts, pts[1:])]
    repeated = sum(1 for d in deltas if d == 0)
    regressions = sum(1 for d in deltas if d < 0)
    monotonic = repeated == 0 and regressions == 0
    positive = [d for d in deltas if d > 0]
    med = median(positive) if positive else None
    nominal = (1.0 / med) if med else None
    cfr = False
    if monotonic and med:
        # CFR: cada quadro cai na grade t0 + i*med dentro da tolerância.
        cfr = all(abs((p - pts[0]) - i * med) <= cfr_tolerance_s for i, p in enumerate(pts))
    if not monotonic:
        kind = "NON_MONOTONIC"
    elif not cfr:
        kind = "VFR"
    elif nominal is not None and abs(nominal - TARGET_FPS) < 1e-3:
        kind = "CFR_30"
    else:
        kind = "CFR_OTHER"
    return CadenceReport(
        frames=n, first_pts=pts[0], last_pts=pts[-1], span_seconds=pts[-1] - pts[0],
        median_interval_ms=med * 1000 if med else None,
        min_interval_ms=min(deltas) * 1000, max_interval_ms=max(deltas) * 1000,
        nominal_fps=nominal, monotonic=monotonic, repeated_pts=repeated, regressions=regressions,
        cfr=cfr, kind=kind,
    )


def passes_engine_pts_check(pts: list[float], fps: float = TARGET_FPS,
                            tolerance_s: float = ENGINE_PTS_TOLERANCE_S) -> bool:
    """Reproduz a regra documentada do motor: quadro i em i/fps a partir de zero, ±0,5 ms."""
    if not pts:
        return False
    t0 = pts[0]
    return all(abs((p - t0) - i / fps) <= tolerance_s for i, p in enumerate(pts))


@dataclass
class GridSlot:
    slot: int
    time: float
    source_index: int | None
    error_ms: float | None
    reuse_blocked: bool = False
    """Vaga vazia porque o único quadro próximo já serviu à vaga anterior."""


@dataclass
class GridResult:
    """Resultado da amostragem: cada vaga de 30 Hz aponta para um quadro real ou fica vazia."""

    target_fps: float
    tolerance_ms: float
    slots: list[GridSlot] = field(default_factory=list)
    rejected: str | None = None

    @property
    def filled(self) -> int:
        return sum(1 for s in self.slots if s.source_index is not None)

    @property
    def gaps(self) -> int:
        return sum(1 for s in self.slots if s.source_index is None)

    @property
    def reuse_blocked(self) -> int:
        return sum(1 for s in self.slots if s.reuse_blocked)

    @property
    def duplicates(self) -> int:
        """Sempre zero: a estratégia B nunca repete um quadro."""
        return 0

    @property
    def genuine(self) -> int:
        return self.filled

    def longest_gap(self) -> int:
        best = run = 0
        for s in self.slots:
            run = run + 1 if s.source_index is None else 0
            best = max(best, run)
        return best

    def summary(self, source_frames: int) -> dict:
        errors = [abs(s.error_ms) for s in self.slots if s.error_ms is not None]
        used = {s.source_index for s in self.slots if s.source_index is not None}
        return {
            "rejected": self.rejected,
            "target_fps": self.target_fps,
            "tolerance_ms": self.tolerance_ms,
            "slots": len(self.slots),
            "filled": self.filled,
            "genuine": self.genuine,
            "duplicates": self.duplicates,
            "gaps": self.gaps,
            "gaps_from_blocked_reuse": self.reuse_blocked,
            "longest_gap_slots": self.longest_gap(),
            "source_frames": source_frames,
            "source_frames_unused": source_frames - len(used),
            "max_abs_error_ms": round(max(errors), 3) if errors else None,
            "mean_abs_error_ms": round(sum(errors) / len(errors), 3) if errors else None,
        }


def sample_to_grid(pts: list[float], target_fps: float = TARGET_FPS,
                   tolerance_s: float | None = None) -> GridResult:
    """Estratégia B: para cada instante k/30 escolhe o quadro real mais próximo.

    - Timestamps não monotônicos: recusa (não reordena nem corrige).
    - Sem quadro dentro da tolerância: vaga vazia (não interpola).
    - Quadro já usado pela vaga anterior: a vaga fica vazia (nunca duplica). Num empate
      exato entre duas vagas, o quadro fica com a primeira.
    A duração é preservada: a grade cobre de pts[0] até pts[-1].
    """
    period = 1.0 / target_fps
    tol = period / 2 if tolerance_s is None else tolerance_s
    result = GridResult(target_fps=target_fps, tolerance_ms=tol * 1000)
    if len(pts) < 2:
        result.rejected = "TOO_SHORT"
        return result
    if any(b <= a for a, b in zip(pts, pts[1:])):
        result.rejected = "NON_MONOTONIC"
        return result

    t0, t_end = pts[0], pts[-1]
    # Arredonda ao meio período: a última vaga fica a no máximo meio período do último quadro.
    n_slots = int((t_end - t0) * target_fps + 0.5 + 1e-9) + 1
    j = 0
    last_used: int | None = None
    for k in range(n_slots):
        t = t0 + k * period
        while j + 1 < len(pts) and abs(pts[j + 1] - t) <= abs(pts[j] - t):
            j += 1
        err = pts[j] - t
        # Folga para o arredondamento de 1 µs do ffprobe.
        if abs(err) <= tol + PTS_ROUNDING_S:
            if last_used == j:
                result.slots.append(GridSlot(k, t, None, None, reuse_blocked=True))
                continue
            result.slots.append(GridSlot(k, t, j, err * 1000))
            last_used = j
        else:
            result.slots.append(GridSlot(k, t, None, None))
    return result
