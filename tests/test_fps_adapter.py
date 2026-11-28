"""EM-14: adaptador de FPS. Regras puras + FFmpeg real com vídeos sintéticos minúsculos.

Os testes com FFmpeg conferem a saída com as funções do próprio motor RA-03
(`inspect_video` e `check_timestamp`), sem carregar modelo nem MediaPipe.
"""

import hashlib
import shutil
import subprocess
from pathlib import Path

import pytest

from src.fps_adapter import AdapterPolicy, adapt_to_30fps, passes_engine_rule, plan_frames
from src.fps_adapter import adapter as adapter_module


def cfr(fps, seconds, start=0.0):
    return [round(start + i / fps, 6) for i in range(int(round(fps * seconds)))]


def jitter(seconds=2.0, amount=0.0012):
    """≈30 FPS com desvio de ~1 ms em parte dos quadros, como o vídeo de celular do estudo."""
    return [round(i / 30 + (amount if i % 3 == 1 else 0.0), 6) for i in range(int(30 * seconds))]


# ---------------------------------------------------------------- regras puras

def test_exact_30_fps_passes_through_untouched():
    plan = plan_frames(cfr(30, 2), 30.0)
    assert plan.decision == "PASSTHROUGH"
    assert plan.selected == list(range(60))


def test_declared_rate_must_also_match_like_the_engine():
    assert passes_engine_rule(cfr(30, 1), 30.0)
    assert not passes_engine_rule(cfr(30, 1), 30.0059)
    assert plan_frames(cfr(30, 1), 30.0059).decision == "ADAPT"


def test_near_30_jitter_is_adapted_one_to_one():
    pts = jitter()
    assert not passes_engine_rule(pts, 30.0)
    plan = plan_frames(pts, 30.0)
    assert plan.decision == "ADAPT"
    assert plan.selected == list(range(len(pts)))
    assert plan.gaps == 0 and plan.unused_source_frames == 0
    assert plan.max_shift_ms == pytest.approx(1.2, abs=0.01)


def test_jitter_above_policy_is_rejected_as_timing():
    assert plan_frames(jitter(amount=0.005), 30.0).decision == "ADAPT"  # 5 ms ≤ 8 ms
    plan = plan_frames(jitter(amount=0.010), 30.0)
    assert plan.decision == "REJECT" and plan.code == "UNSUPPORTED_TIMING"
    assert plan_frames(jitter(amount=0.010), 30.0, AdapterPolicy(max_shift_ms=12)).decision == "ADAPT"


def test_60_fps_is_decimated_without_duplicates():
    plan = plan_frames(cfr(60, 2), 60.0)
    assert plan.decision == "ADAPT"
    assert plan.selected[:4] == [0, 2, 4, 6]
    assert len(plan.selected) == len(set(plan.selected)) == 60
    assert plan.max_shift_ms == pytest.approx(0, abs=0.01)
    assert plan_frames(cfr(60, 2), 60.0, AdapterPolicy(allow_decimation=False)).code == "UNSUPPORTED_FPS"


@pytest.mark.parametrize("fps", [24, 25])
def test_lower_rates_are_rejected_instead_of_duplicating(fps):
    plan = plan_frames(cfr(fps, 2), float(fps))
    assert plan.decision == "REJECT" and plan.code == "UNSUPPORTED_FPS"
    assert plan.gaps / plan.slots > 0.15, "17–20% das vagas: muito acima do limite de 2%"
    assert "falhas isoladas" in plan.reason


def test_single_dropped_frame_repeats_the_previous_one():
    pts = [p for i, p in enumerate(cfr(30, 4)) if i != 40]
    plan = plan_frames(pts, 29.9)
    assert plan.decision == "ADAPT"
    assert plan.repeated_slots == 1 and plan.longest_gap_slots == 1
    assert plan.selected[39:42] == [39, 39, 40], "a vaga do quadro perdido repete o anterior"
    assert len(plan.selected) == plan.slots == 120


def test_gap_near_the_start_is_trimmed_instead_of_repeated():
    pts = [p for i, p in enumerate(cfr(30, 4)) if i != 2]  # câmera perdeu o 3º quadro
    plan = plan_frames(pts, 29.9)
    assert plan.decision == "ADAPT"
    assert plan.repeated_slots == 0 and plan.gaps == 0
    assert plan.trimmed_start_frames == 2 and plan.trimmed_end_frames == 0
    assert plan.selected == list(range(2, len(pts)))
    assert plan.unused_source_frames == 0, "corte de borda não conta como descarte de taxa"


def test_gap_near_the_end_is_trimmed_instead_of_repeated():
    pts = [p for i, p in enumerate(cfr(30, 4)) if i != 115]
    plan = plan_frames(pts, 29.9)
    assert plan.decision == "ADAPT" and plan.repeated_slots == 0
    assert plan.trimmed_end_frames == len(pts) - 115
    assert plan.selected == list(range(115))


def test_edge_trim_and_middle_repeat_combine():
    pts = [p for i, p in enumerate(cfr(30, 4)) if i not in (1, 60)]
    plan = plan_frames(pts, 29.5)
    assert plan.decision == "ADAPT"
    assert plan.trimmed_start_frames == 1 and plan.repeated_slots == 1
    assert plan_frames(pts, 29.5, AdapterPolicy(edge_trim_slots=0)).repeated_slots == 2


@pytest.mark.parametrize(("fps", "kept"), [(30000 / 1001, 1), (60000 / 1001, 2)])
def test_ntsc_rates_are_corrected_by_stretching_the_clock(fps, kept):
    pts = cfr(fps, 29.5)  # 29,97/59,94 FPS: sem ajuste o atraso passaria de 16 ms
    plan = plan_frames(pts, fps)
    assert plan.decision == "ADAPT", plan.reason
    assert plan.time_scale == pytest.approx(1000 / 1001, abs=1e-5)
    assert plan.max_shift_ms < 0.1 and plan.gaps == 0 and plan.repeated_slots == 0
    assert plan.selected[:3] == [0, kept, 2 * kept]


def test_rate_estimate_ignores_jitter_and_dropped_frames():
    import random
    rng = random.Random(7)
    jittered = [round(i / 30 + rng.uniform(-0.005, 0.005), 6) for i in range(300)]
    plan = plan_frames(jittered, 30.0)
    assert plan.decision == "ADAPT" and plan.time_scale == pytest.approx(1, abs=0.001)
    dropped = [p for i, p in enumerate(cfr(30, 10)) if i != 150]
    assert plan_frames(dropped, 29.9).time_scale == pytest.approx(1, abs=1e-6)


def test_rates_outside_the_tolerance_are_not_stretched():
    plan = plan_frames(cfr(29.5, 10), 29.5)  # 1,7% fora
    assert plan.decision == "REJECT" and plan.time_scale == 1.0


def test_consecutive_gaps_are_never_filled():
    pts = [p for i, p in enumerate(cfr(30, 4)) if i not in (40, 41)]
    plan = plan_frames(pts, 29.5)
    assert plan.decision == "REJECT" and plan.longest_gap_slots == 2


def test_too_many_isolated_gaps_are_rejected():
    pts = [p for i, p in enumerate(cfr(30, 4)) if i not in (20, 40, 60, 80)]  # 4 no meio (3,3%)
    plan = plan_frames(pts, 29.0)
    assert plan.decision == "REJECT" and plan.gaps == 4
    assert plan_frames(pts, 29.0, AdapterPolicy(max_repeat_ratio=0.05)).decision == "ADAPT"


def test_repeats_can_be_disabled():
    pts = [p for i, p in enumerate(cfr(30, 4)) if i != 40]
    assert plan_frames(pts, 29.9, AdapterPolicy(max_repeat_ratio=0)).decision == "REJECT"


def test_50_fps_needs_shifts_above_policy():
    plan = plan_frames(cfr(50, 2), 50.0)
    assert plan.decision == "REJECT" and plan.code == "UNSUPPORTED_FPS"
    assert plan.max_shift_ms > 3


def test_stall_is_rejected_not_filled():
    pts = [p for p in cfr(30, 3) if not 1.0 <= p < 1.4]
    plan = plan_frames(pts, 28.5)
    assert plan.decision == "REJECT" and plan.gaps == 12


def test_bad_timestamps_and_length_are_rejected():
    assert plan_frames([0.0, 0.0333, 0.0333, 0.1], 30.0).code == "UNRELIABLE_TIMESTAMPS"
    assert plan_frames([0.0, 0.0333, 0.02, 0.1], 30.0).code == "UNRELIABLE_TIMESTAMPS"
    assert plan_frames([0.0], 30.0).code == "INVALID_VIDEO"
    assert plan_frames(cfr(30, 31), 30.0).code == "VIDEO_TOO_LONG"
    assert plan_frames(cfr(30, 30), 30.0).decision == "PASSTHROUGH"


# ----------------------------------------------------------- FFmpeg real

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                  reason="FFmpeg/ffprobe não instalados")


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def make_video(path: Path, rate: int, seconds: float = 2.0, vf: str | None = None, passthrough=False):
    filters = ["-vf", vf] if vf else []
    # Sem -enc_time_base o encoder herda a base 1/taxa e arredonda os desvios sub-quadro.
    mode = ["-fps_mode", "passthrough", "-enc_time_base:v", "1/90000"] if passthrough else []
    ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=160x120:r={rate}:d={seconds}", *filters, *mode,
           "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
           "-video_track_timescale", "90000", path)
    return path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frame_md5s(path: Path) -> list[str]:
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-pix_fmt", "yuv420p",
                          "-fps_mode", "passthrough", "-f", "framemd5", "-"],
                         check=True, capture_output=True).stdout.decode()
    return [line.rsplit(",", 1)[1].strip() for line in out.splitlines() if line and not line.startswith("#")]


def engine_accepts(path: Path) -> bool:
    """Roda as checagens de FPS e PTS do motor RA-03 sobre o arquivo, via OpenCV."""
    cv2 = pytest.importorskip("cv2")
    engine = pytest.importorskip("src.models.video_engine")
    from scripts.inspect_video import inspect_video, open_video

    info = inspect_video(path)
    if abs(info["fps_reported"] - engine.FPS) > engine.FPS_TOLERANCE:
        return False
    first = previous = None
    with open_video(path) as capture:
        i = 0
        while capture.read()[0]:
            raw = float(capture.get(cv2.CAP_PROP_POS_MSEC))
            try:
                first = engine.check_timestamp(i, raw, first, previous, info["fps_reported"])
            except engine.VideoInputError:
                return False
            previous, i = raw, i + 1
    return i == info["frame_count_reported"]


@needs_ffmpeg
def test_jittered_phone_like_video_becomes_engine_compatible(tmp_path):
    src = make_video(tmp_path / "jitter.mp4", 30,
                     # settb antes: na base 1/30 do gerador, 1,2 ms arredondaria para zero.
                     vf="settb=1/90000,setpts='(N/30+if(eq(mod(N,3),1),0.0012,0))/TB'", passthrough=True)
    before = sha(src)
    assert not engine_accepts(src)

    result = adapt_to_30fps(src, tmp_path / "work")

    assert result.status == "adapted", result.message
    assert sha(src) == before
    assert result.output_path == tmp_path / "work" / "adapted_30fps.mp4"
    assert engine_accepts(result.output_path)
    assert frame_md5s(result.output_path) == frame_md5s(src), "pixels devem ser idênticos"
    assert result.report["plan"]["unused_source_frames"] == 0
    assert result.warning.startswith("[FPS_ADAPTED]") and "sem duplicar nem descartar" in result.warning


@needs_ffmpeg
def test_60_fps_keeps_every_other_frame_with_identical_pixels(tmp_path):
    src = make_video(tmp_path / "v60.mp4", 60)
    result = adapt_to_30fps(src, tmp_path / "work")
    assert result.status == "adapted", result.message
    assert engine_accepts(result.output_path)
    assert frame_md5s(result.output_path) == frame_md5s(src)[::2]
    assert "reduzido para 30 FPS" in result.warning


@needs_ffmpeg
def test_dropped_frame_is_covered_by_repeating_the_previous_one(tmp_path):
    base = make_video(tmp_path / "v30.mp4", 30)
    src = tmp_path / "drop.mp4"
    ffmpeg("-i", base, "-vf", "select='not(eq(n,20))'", "-fps_mode", "passthrough",
           "-enc_time_base:v", "1/90000", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
           "-video_track_timescale", "90000", src)
    assert not engine_accepts(src)
    result = adapt_to_30fps(src, tmp_path / "work")
    assert result.status == "adapted", result.message
    assert engine_accepts(result.output_path)
    source = frame_md5s(src)
    assert frame_md5s(result.output_path) == source[:20] + [source[19]] + source[20:]
    assert result.report["plan"]["repeated_slots"] == 1
    assert "1 quadro repetido" in result.warning
    assert "contagem de repetições pode ficar indisponível" in result.warning


@needs_ffmpeg
def test_dropped_frame_at_the_start_is_trimmed(tmp_path):
    base = make_video(tmp_path / "v30.mp4", 30)
    src = tmp_path / "drop_start.mp4"
    ffmpeg("-i", base, "-vf", "select='not(eq(n,2))'", "-fps_mode", "passthrough",
           "-enc_time_base:v", "1/90000", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
           "-video_track_timescale", "90000", src)
    result = adapt_to_30fps(src, tmp_path / "work")
    assert result.status == "adapted", result.message
    assert engine_accepts(result.output_path)
    assert frame_md5s(result.output_path) == frame_md5s(src)[2:], "sem repetição: só o início cortado"
    assert result.report["plan"]["repeated_slots"] == 0
    assert "2 quadros da borda cortados" in result.warning


@needs_ffmpeg
def test_ntsc_29_97_video_is_accepted_by_the_engine_after_adaptation(tmp_path):
    src = tmp_path / "ntsc.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=160x120:r=30000/1001:d=12", "-c:v", "libx264",
           "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-video_track_timescale", "90000", src)
    assert not engine_accepts(src)
    result = adapt_to_30fps(src, tmp_path / "work")
    assert result.status == "adapted", result.message
    assert engine_accepts(result.output_path)
    assert frame_md5s(result.output_path) == frame_md5s(src)
    assert "ajustado em 0,1%" in result.warning


@needs_ffmpeg
def test_exact_30_is_passthrough_and_writes_nothing(tmp_path):
    src = make_video(tmp_path / "v30.mp4", 30)
    work = tmp_path / "work"
    result = adapt_to_30fps(src, work)
    assert result.status == "passthrough"
    assert result.output_path == src and result.warning is None
    assert not work.exists()


@needs_ffmpeg
@pytest.mark.parametrize("rate", [24, 25])
def test_24_and_25_fps_stay_rejected(tmp_path, rate):
    src = make_video(tmp_path / f"v{rate}.mp4", rate)
    result = adapt_to_30fps(src, tmp_path / "work")
    assert result.status == "rejected" and result.code == "UNSUPPORTED_FPS"
    assert not (tmp_path / "work" / "adapted_30fps.mp4").exists()


@needs_ffmpeg
def test_partial_output_is_removed_when_writing_fails(tmp_path, monkeypatch):
    src = make_video(tmp_path / "v60.mp4", 60)
    work = tmp_path / "work"

    def broken(source, output, info, selected, pix_fmt):
        output.write_bytes(b"incompleto")
        raise adapter_module._Failure("ADAPTER_FAILED", "simulado")

    monkeypatch.setattr(adapter_module, "_write_selected", broken)
    result = adapt_to_30fps(src, work)
    assert result.status == "rejected" and result.code == "ADAPTER_FAILED"
    assert not (work / "adapted_30fps.mp4").exists()


@needs_ffmpeg
def test_non_video_file_is_rejected(tmp_path):
    fake = tmp_path / "fake.mp4"
    fake.write_bytes(b"not a video")
    result = adapt_to_30fps(fake, tmp_path / "work")
    assert result.status == "rejected" and result.code == "INVALID_VIDEO"


def test_missing_ffmpeg_keeps_current_behaviour(tmp_path, monkeypatch):
    monkeypatch.setattr(adapter_module.shutil, "which", lambda _tool: None)
    result = adapt_to_30fps(tmp_path / "x.mp4", tmp_path / "work")
    assert result.status == "rejected" and result.code == "ADAPTER_UNAVAILABLE"
