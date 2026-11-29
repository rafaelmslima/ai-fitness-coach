"""Testes puros da grade de 30 Hz e do diagnóstico de cadência (sem FFmpeg)."""

import pytest

from fps_study.timing import diagnose_cadence, passes_engine_pts_check, sample_to_grid


def cfr(fps: float, seconds: float, start: float = 0.0) -> list[float]:
    n = int(round(fps * seconds))
    return [round(start + i / fps, 6) for i in range(n)]


@pytest.mark.parametrize(("fps", "kind"), [(30, "CFR_30"), (24, "CFR_OTHER"), (25, "CFR_OTHER"), (60, "CFR_OTHER")])
def test_cadence_classifies_constant_rates(fps, kind):
    report = diagnose_cadence(cfr(fps, 4))
    assert report.kind == kind
    assert report.cfr
    assert report.nominal_fps == pytest.approx(fps, rel=1e-4)


def test_cadence_flags_vfr_and_non_monotonic_without_fixing():
    vfr = [0.0, 0.025, 0.0667, 0.0917, 0.1333, 0.1583, 0.2]
    assert diagnose_cadence(vfr).kind == "VFR"
    backwards = [0.0, 0.0333, 0.0667, 0.05, 0.1, 0.1333]
    report = diagnose_cadence(backwards)
    assert report.kind == "NON_MONOTONIC"
    assert report.regressions == 1
    repeated = [0.0, 0.0333, 0.0333, 0.0667, 0.1]
    assert diagnose_cadence(repeated).repeated_pts == 1
    assert diagnose_cadence([0.0, 0.1]).kind == "TOO_SHORT"


def test_engine_check_matches_documented_rule():
    assert passes_engine_pts_check(cfr(30, 2))
    assert passes_engine_pts_check([0.0, 0.0338, 0.0667])  # 0,47 ms de desvio
    assert not passes_engine_pts_check([0.0, 0.0340, 0.0667])  # 0,67 ms
    assert not passes_engine_pts_check(cfr(25, 2))


def test_30_fps_maps_one_to_one():
    pts = cfr(30, 3)
    grid = sample_to_grid(pts)
    s = grid.summary(len(pts))
    assert s["slots"] == len(pts) == s["genuine"]
    assert s["gaps"] == 0 and s["duplicates"] == 0
    assert s["max_abs_error_ms"] == pytest.approx(0, abs=0.002)


def test_60_fps_keeps_every_other_frame_and_preserves_duration():
    pts = cfr(60, 2)
    grid = sample_to_grid(pts)
    assert grid.gaps == 0
    assert [s.source_index for s in grid.slots[:4]] == [0, 2, 4, 6]
    assert grid.slots[-1].time == pytest.approx(pts[-1], abs=1 / 60)
    assert grid.summary(len(pts))["source_frames_unused"] == len(pts) // 2


@pytest.mark.parametrize("fps", [24, 25])
def test_lower_rates_leave_gaps_instead_of_duplicating(fps):
    pts = cfr(fps, 4)
    grid = sample_to_grid(pts)
    used = [s.source_index for s in grid.slots if s.source_index is not None]
    assert len(used) == len(set(used)), "nenhum quadro pode ocupar duas vagas"
    assert grid.genuine >= len(pts) - 1
    assert grid.gaps == len(grid.slots) - grid.genuine > 0
    assert all(abs(s.error_ms) <= 1000 / 60 + 0.01 for s in grid.slots if s.error_ms is not None)


def test_24_fps_ties_go_to_the_first_slot():
    grid = sample_to_grid(cfr(24, 1))
    assert grid.reuse_blocked > 0
    blocked = next(s for s in grid.slots if s.reuse_blocked)
    previous = grid.slots[blocked.slot - 1]
    assert previous.source_index is not None


def test_stall_becomes_explicit_gap_not_interpolation():
    pts = [p for p in cfr(30, 3) if not 1.0 <= p < 1.4]
    grid = sample_to_grid(pts)
    assert grid.gaps == 12
    assert grid.longest_gap() == 12
    assert all(s.error_ms is None for s in grid.slots if s.source_index is None)


def test_non_monotonic_input_is_rejected_not_reordered():
    grid = sample_to_grid([0.0, 0.0333, 0.0667, 0.05, 0.1])
    assert grid.rejected == "NON_MONOTONIC"
    assert grid.slots == []
    assert sample_to_grid([0.0]).rejected == "TOO_SHORT"


def test_custom_tolerance_is_respected():
    pts = cfr(24, 2)
    strict = sample_to_grid(pts, tolerance_s=0.002)
    assert all(abs(s.error_ms) <= 2.002 for s in strict.slots if s.error_ms is not None)
    assert strict.gaps > sample_to_grid(pts).gaps
