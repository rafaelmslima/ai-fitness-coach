"""Testes com FFmpeg real e vídeos sintéticos minúsculos; pulados se o FFmpeg faltar."""

import hashlib
import shutil

import pytest

from fps_study import media
from fps_study.study import _strategy_a, _strategy_b, run_clip
from fps_study.timing import diagnose_cadence, passes_engine_pts_check

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                reason="FFmpeg/ffprobe não instalados")


@pytest.fixture(scope="module")
def master(tmp_path_factory):
    return media.make_coded_master(tmp_path_factory.mktemp("m") / "master.mp4", seconds=2.0)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_master_codes_and_timestamps_are_exact(master):
    codes = media.read_codes(master)
    assert codes == list(range(240))
    pts = media.frame_pts(master)
    assert diagnose_cadence(pts).nominal_fps == pytest.approx(120, rel=1e-4)


@pytest.mark.parametrize("fps", [24, 25, 30, 60])
def test_cfr_variants_preserve_duration(master, tmp_path, fps):
    out = media.make_cfr_variant(master, tmp_path / f"v{fps}.mp4", fps)
    info = media.probe_stream(out)
    assert info["avg_frame_rate"] == pytest.approx(fps)
    assert info["duration"] == pytest.approx(2.0, abs=1 / fps)
    assert diagnose_cadence(media.frame_pts(out)).cfr


def test_vfr_variant_keeps_original_irregular_timestamps(master, tmp_path):
    out = media.make_vfr_variant(master, tmp_path / "vfr.mp4", "eq(mod(n,8),0)+eq(mod(n,8),3)")
    pts = media.frame_pts(out)
    assert diagnose_cadence(pts).kind == "VFR"
    assert media.read_codes(out)[:4] == [0, 3, 8, 11]
    assert not passes_engine_pts_check(pts)


def test_strategies_never_touch_the_source(master, tmp_path):
    src = media.make_cfr_variant(master, tmp_path / "v25.mp4", 25)
    before = sha(src)
    a = _strategy_a(src, tmp_path / "a.mp4")
    b = _strategy_b(src)
    assert sha(src) == before
    assert a["passes_engine_pts_check"]
    assert a["duplicates"] > 0, "A completa 25→30 FPS duplicando quadros"
    assert b["duplicates"] == 0 and b["gaps"] > 0, "B deixa lacunas explícitas"
    assert a["genuine"] == b["genuine"] == 50


def test_strategy_a_hides_a_stall_that_b_exposes(master, tmp_path):
    base = media.make_cfr_variant(master, tmp_path / "v30.mp4", 30)
    gap = media.make_vfr_variant(base, tmp_path / "gap.mp4", "not(between(t,1,1.4))")
    assert not passes_engine_pts_check(media.frame_pts(gap))
    a = _strategy_a(gap, tmp_path / "a.mp4")
    b = _strategy_b(gap)
    assert a["passes_engine_pts_check"], "depois de A o motor aceitaria o vídeo"
    assert a["max_abs_error_vs_source_pts_ms"] > 300
    assert b["gaps"] == 12 and b["longest_gap_slots"] == 12


def test_missing_tool_is_reported(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _tool: None)
    with pytest.raises(media.MediaError):
        media.require_ffmpeg()


def test_clip_mode_runs_on_an_uncoded_video_without_changing_it(tmp_path):
    clip = tmp_path / "clip.mp4"
    media._run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x120:r=30:d=2",
                *media._encode_args(clip)])
    before = sha(clip)
    entry = run_clip(clip, tmp_path / "out")
    assert sha(clip) == before and entry["original_unchanged"]
    assert entry["cadence"]["kind"] == "CFR_30" and entry["accepted_by_engine_today"]
    v24 = entry["variants"]["cfr_24"]
    assert not v24["accepted_by_engine_today"]
    assert v24["strategy_a_ffmpeg_cfr"]["duplicates"] > 0
    assert v24["strategy_b_timestamp_grid"]["duplicates"] == 0
    assert v24["strategy_a_ffmpeg_cfr"]["genuine"] == v24["strategy_b_timestamp_grid"]["genuine"]
