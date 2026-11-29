"""RA-03: vídeos pequenos, detectores explícitos de teste e artefatos preservados."""

from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from shutil import which
from types import SimpleNamespace
import json
import os
import subprocess

import cv2
import numpy as np
import pytest

from src.data.acquisition import digest
from src.models import video_engine as engine
from src.models.inference import make_schema


def small_video(tmp_path, *, frames=60, fps=30, size=(320, 240)):
    path = tmp_path / f"small-{frames}-{fps}.mp4"
    width, height = size
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    assert writer.isOpened()
    frame = np.full((height, width, 3), [30, 80, 150], dtype=np.uint8)
    for _ in range(frames):
        writer.write(frame)
    writer.release()
    return path


def pose_result(index, *, no_pose=False, missing_wrist=False):
    if no_pose:
        return SimpleNamespace(pose_landmarks=[], pose_world_landmarks=[])
    lm = np.full((33, 5), .5)
    lm[:, 2] = 0
    lm[:, 3:] = .99
    xy = {11: (.4, .3), 12: (.6, .3), 23: (.4, .6), 24: (.6, .6),
          25: (.4, .75), 26: (.6, .75), 27: (.4, .9), 28: (.6, .9),
          13: (.3, .3), 14: (.7, .3), 15: (.3, .5), 16: (.7, .5)}
    for j, point in xy.items():
        lm[j, :2] = point
    lm[:, 0] += .03 * np.sin(index * .3)
    if missing_wrist and index < 30:
        lm[15, 1] = -.05
    landmarks = [SimpleNamespace(**dict(zip(("x", "y", "z", "visibility", "presence"), row))) for row in lm]
    return SimpleNamespace(pose_landmarks=[landmarks], pose_world_landmarks=[landmarks])


@pytest.fixture
def fake_runtime(tmp_path, monkeypatch):
    """Substitutos somente para testes; não criam um modelo científico fictício."""
    folder = tmp_path / "server_model"
    folder.mkdir()
    (folder / "random_forest.joblib").write_bytes(b"unit test stub, never deserialized")
    (folder / "feature_schema.json").write_text(json.dumps(make_schema()))
    calls, submitted = [], []
    predictor = SimpleNamespace()
    def predict(X, *, feature_names):
        assert np.isfinite(X).all() and X.shape[1] == 36
        assert list(feature_names) == [c["name"] for c in make_schema()["columns"]]
        calls.append(X.copy())
        return np.full(len(X), "squats")
    predictor.predict = predict
    monkeypatch.setattr(engine, "load_assets", lambda p: (predictor, {"sha256": "a" * 64}, Path("unused-test-model.task")))
    def install_detector(**options):
        @contextmanager
        def factory(path):
            index = 0
            def detect(rgb, timestamp):
                nonlocal index
                assert rgb.flags.c_contiguous and rgb.dtype == np.uint8
                assert rgb[100, 100, 0] > rgb[100, 100, 2]  # BGR -> RGB, após codec.
                submitted.append(timestamp)
                result = pose_result(index, **options)
                index += 1
                return result
            yield detect
        original = engine.read_poses
        # Não encadear wrappers quando o teste muda o detector.
        if hasattr(original, "unwrapped"):
            original = original.unwrapped
        def reader(path, metadata, model):
            return original(path, metadata, model, detector_factory=factory)
        reader.unwrapped = original
        monkeypatch.setattr(engine, "read_poses", reader)
        monkeypatch.setattr(engine, "mediapipe_detector", factory)
    install_detector()
    return folder, calls, submitted, install_detector


@pytest.mark.parametrize("votes,winner,reason", [
    ([], None, "NO_ELIGIBLE_WINDOWS"),
    (["squats"], "squats", None),
    (["squats", "bicep_curls"], None, "TIED_VOTES"),
    (["squats", "squats", "bicep_curls", "jumping_jacks"], None, "NO_STRICT_MAJORITY"),
    (["squats", "squats", "bicep_curls"], "squats", None),
])
def test_vote_never_breaks_ties_arbitrarily_or_invents_a_confidence(votes, winner, reason):
    result = engine.majority_vote(votes)
    assert result["exercise"] == winner and result["reason"] == reason
    assert result["agreement"] == (max(result["votes"].values()) / len(votes) if votes else None)


def test_vote_rejects_unknown_class():
    with pytest.raises(ValueError):
        engine.majority_vote(["rest"])


@pytest.mark.parametrize("raw,previous", [(float("nan"), 0), (0, 0), (20, 33), (-1, None), (100, 33)])
def test_repeated_regressive_missing_or_vfr_timestamps_are_rejected(raw, previous):
    with pytest.raises(engine.VideoInputError):
        engine.check_timestamp(2, raw, 0, previous, 30)


def test_timestamp_origin_shift_preserves_real_elapsed_time():
    first = engine.check_timestamp(0, 1000, None, None, 30)
    assert first == 1000
    assert engine.check_timestamp(1, 1000 + 1000 / 30, first, 1000, 30) == 1000


@pytest.mark.parametrize("value,code", [("", "INVALID_PATH"), ("https://example.com/a.mp4", "INVALID_PATH"),
                                        ("missing.mp4", "INVALID_VIDEO"), ("a.avi", "INVALID_VIDEO")])
def test_invalid_paths_do_not_produce_predictions(value, code):
    out = engine.classify_video(value)
    assert out.result.status == "error" and f"[{code}]" in out.result.message
    assert out.result.exercise is out.result.confidence is out.result.repetitions is None


def test_invalid_type_and_broken_mp4(tmp_path):
    with pytest.raises(TypeError):
        engine.classify_video(None)
    p = tmp_path / "broken.mp4"
    p.write_bytes(b"broken video")
    before = digest(p)
    assert "[INVALID_VIDEO]" in engine.classify_video(str(p)).result.message
    assert digest(p) == before


@pytest.mark.parametrize("fps", [25, 29.97, 60])
def test_non_training_fps_is_rejected_without_silent_resampling(tmp_path, fps):
    out = engine.classify_video(str(small_video(tmp_path, fps=fps)), temporal_mode="strict")
    assert "[UNSUPPORTED_FPS]" in out.result.message
    assert out.result.processed_frames == 0


def assert_identity(strict, grid):
    assert strict.result == grid.result
    assert strict.windows == grid.windows
    assert strict.votes == grid.votes
    for name, original in strict.arrays.items():
        updated = grid.arrays[name]
        assert original.dtype == updated.dtype and original.shape == updated.shape, name
        assert original.tobytes() == updated.tobytes(), name


def test_cfr_grid_preserves_original_result_and_arrays(tmp_path, fake_runtime):
    folder, _, _, _ = fake_runtime
    path = str(small_video(tmp_path))
    assert_identity(engine.classify_video(path, model_dir=folder, temporal_mode="strict"),
                    engine.classify_video(path, model_dir=folder))


@pytest.mark.parametrize("size", [(1920, 1080), (3840, 2160)])
def test_pose_and_features_share_reduced_dimensions(tmp_path, fake_runtime, monkeypatch, size):
    path = str(small_video(tmp_path, frames=30, size=size))
    folder, _, _, _ = fake_runtime
    to_rgb = engine.to_rgb
    build_features = engine.build_features

    def rgb(bgr):
        assert bgr.shape[:2] == (720, 1280)
        return to_rgb(bgr)

    def features(arrays, width, height):
        assert (width, height) == (1280, 720)
        return build_features(arrays, width, height)

    monkeypatch.setattr(engine, "to_rgb", rgb)
    monkeypatch.setattr(engine, "build_features", features)
    for mode in ("grid30", "strict"):
        out = engine.classify_video(path, model_dir=folder, temporal_mode=mode)
        assert out.result.status == "success", out.result.message
        assert (out.metadata["video"]["pose_input_width"], out.metadata["video"]["pose_input_height"]) == (1280, 720)


def test_real_w12_grid_preserves_original_classification_and_count():
    from src.pipeline.real_analysis import analyze_video_detailed

    path = os.environ.get("RA08_W12_REFERENCE_CLIP")
    if path is None:
        pytest.skip("Requer o recorte w12 e o bundle científico local.")
    assert digest(Path(path)) == "86774536a06ddd83390a374a0520497f8954b482a1049495dd9e000eac7ce75c"
    strict = analyze_video_detailed(path, temporal_mode="strict")
    grid = analyze_video_detailed(path)
    assert strict.result.status == "success" and strict.result.exercise == "squats"
    assert_identity(strict.classification, grid.classification)
    assert strict.result == grid.result


def ffmpeg_video(tmp_path, source, *, rotate=False):
    ffmpeg = which("ffmpeg")
    if not ffmpeg:
        pytest.skip("Requer FFmpeg somente para gerar vídeo de teste.")
    dest = tmp_path / ("rotated.mp4" if rotate else "vfr.mp4")
    args = (["-display_rotation", "90", "-i", str(source), "-c:v", "copy"] if rotate else
            ["-i", str(source), "-vf", r"settb=1/30000,setpts=N*1000+150*mod(N\,2),select=not(eq(mod(n\,50)\,29))",
             "-enc_time_base", "1:30000", "-fps_mode", "vfr", "-c:v", "mpeg4"])
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", *args, str(dest)], check=True)
    return dest


@pytest.mark.parametrize("fps", [24, 25, 60, "vfr"])
def test_grid_classifies_adjusted_fps_through_real_api(tmp_path, fake_runtime, monkeypatch, fps):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx2")
    from fastapi.testclient import TestClient
    from src.api import main

    path = small_video(tmp_path, frames=120, fps=30 if fps == "vfr" else fps)
    if fps == "vfr":
        path = ffmpeg_video(tmp_path, path)
    folder, _, submitted, _ = fake_runtime
    monkeypatch.setattr(engine, "digest", lambda p: digest(folder / p.name))
    out = engine.classify_video(str(path), model_dir=folder)
    meta = out.metadata["resampling"]
    assert out.result.status == "success"
    assert np.all(np.diff(submitted) > 0)
    assert meta["detector_frames"] == len(submitted)
    if fps == 60:
        assert meta["detector_frames"] == 60
    else:
        assert meta["slots"]["interp"] > 0
        assert any(w.startswith("[FPS_RESAMPLED]") for w in out.result.warnings)
    if fps == "vfr":
        assert not meta["constant"]
    monkeypatch.setattr(main, "check_real_engine", lambda: True)
    with TestClient(main.create_app(main.Settings())) as client:
        response = client.post("/api/v1/analyze", files={"file": (path.name, path.read_bytes(), "video/mp4")})
    assert response.status_code == 200, response.text
    assert response.json()["exercise"] == "squats" and len(response.json()) == 8
    if fps == 25:
        with TestClient(main.create_app(main.Settings(temporal_mode="strict"))) as client:
            response = client.post("/api/v1/analyze", files={"file": (path.name, path.read_bytes(), "video/mp4")})
        assert response.status_code == 422 and response.json()["message"].startswith("[UNSUPPORTED_FPS]")


def test_grid_uses_decoded_orientation(tmp_path, fake_runtime):
    folder, _, _, _ = fake_runtime
    path = ffmpeg_video(tmp_path, small_video(tmp_path), rotate=True)
    out = engine.classify_video(str(path), model_dir=folder)
    assert out.result.status == "success", out.result.message
    assert (out.metadata["video"]["decoded_width"], out.metadata["video"]["decoded_height"]) == (240, 320)


def test_fragmented_vfr_uses_video_count_with_longer_audio(tmp_path, fake_runtime, monkeypatch, caplog):
    ffmpeg, ffprobe = which("ffmpeg"), which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("Requer FFmpeg e ffprobe somente para o MP4 fragmentado de teste.")
    path = tmp_path / "fragmented.mp4"
    subprocess.run([
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=c=0x96501e:s=320x240:r=30:d=2",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=4",
        "-vf", "select='not(eq(mod(n,5),1))'", "-c:v", "libx264", "-bf", "0", "-g", "12",
        "-c:a", "aac", "-fps_mode", "vfr", "-movflags", "frag_keyframe+empty_moov", str(path),
    ], check=True)
    streams = json.loads(subprocess.check_output([
        ffprobe, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=nb_frames", "-of", "json", str(path),
    ]))["streams"]
    assert streams[0].get("nb_frames") in (None, "N/A")
    folder, _, _, _ = fake_runtime
    out = engine.classify_video(str(path), model_dir=folder)
    counts = out.metadata["video"]
    assert counts["frame_count_decoded"] == 48
    assert counts["frame_count_reported"] != counts["frame_count_decoded"]
    assert out.metadata["resampling"]["constant"] is False
    assert out.result.status == "success", out.result.message
    assert "Contagem de quadros divergente" in caplog.text
    assert not any("Contagem de quadros divergente" in warning for warning in out.result.warnings)

    pytest.importorskip("fastapi")
    pytest.importorskip("httpx2")
    from fastapi.testclient import TestClient
    from src.api import main

    monkeypatch.setattr(main, "check_real_engine", lambda: True)
    files = {"file": (path.name, path.read_bytes(), "video/mp4")}
    with TestClient(main.create_app(main.Settings(max_video_seconds=3))) as client:
        response = client.post("/api/v1/analyze", files=files)
    assert response.status_code == 200 and response.json()["exercise"] == "squats", response.text
    with TestClient(main.create_app(main.Settings(temporal_mode="strict"))) as client:
        response = client.post("/api/v1/analyze", files=files)
    assert response.status_code == 422 and response.json()["message"].startswith("[INVALID_VIDEO]")


def test_grid_checks_the_same_pts_on_both_passes(tmp_path, fake_runtime):
    path = small_video(tmp_path)
    pts = engine.scan_pts(path)
    pts[6] += .1
    with pytest.raises(engine.VideoInputError, match="PTS mudou") as error:
        engine.read_grid_poses(path, pts, engine.plan_grid(pts), Path("unused-test-model.task"))
    assert error.value.code == "INVALID_VIDEO"
    assert error.value.processed_frames == 6


def test_missing_model_reports_error_without_changing_input(tmp_path):
    p = small_video(tmp_path)
    before = digest(p)
    out = engine.classify_video(str(p), model_dir=tmp_path / "absent")
    assert "[MODEL_UNAVAILABLE]" in out.result.message
    assert digest(p) == before


def test_pipeline_reuses_geometry_windows_rgb_and_preserves_artifacts(tmp_path, fake_runtime):
    folder, calls, submitted, _ = fake_runtime
    p = small_video(tmp_path)
    before = {path: digest(path) for path in [p, *folder.iterdir()]}
    out = engine.classify_video(str(p), model_dir=folder)
    assert out.result.status == "success" and out.result.exercise == "squats"
    assert out.result.processed_frames == 60 and out.result.duration_seconds == pytest.approx(2)
    assert len(out.windows) == 2 and all(w["eligible"] for w in out.windows)
    assert calls[0].shape == (2, 36)
    assert np.all(np.diff(submitted) > 0)
    assert out.windows[0]["observed_span_seconds"] == pytest.approx(29 / 30)
    assert out.windows[0]["nominal_duration_seconds"] == 1
    assert out.result.confidence is out.result.repetitions is None
    assert out.agreement == 1
    assert json.loads(json.dumps(out.to_dict(), allow_nan=False))["result"]["exercise"] == "squats"
    assert len(asdict(out.result)) == 8
    assert all(digest(path) == sha for path, sha in before.items())


def test_absent_pose_is_inconclusive_and_raw_nan_is_retained(tmp_path, fake_runtime):
    folder, calls, _, install = fake_runtime
    install(no_pose=True)
    out = engine.classify_video(str(small_video(tmp_path)), model_dir=folder)
    assert out.result.status == "error" and "[NO_ELIGIBLE_WINDOWS]" in out.result.message
    assert not calls and out.metadata["frames_with_pose"] == 0
    assert len(out.windows) == 2 and all(w["prediction"] is None for w in out.windows)
    assert np.isnan(out.arrays["landmarks"]).all()
    assert np.isnan(out.arrays["window_features"]).all()
    json.dumps(out.to_dict(), allow_nan=False)


def test_one_bad_window_does_not_discard_the_whole_video(tmp_path, fake_runtime):
    folder, calls, _, install = fake_runtime
    install(missing_wrist=True)
    out = engine.classify_video(str(small_video(tmp_path)), model_dir=folder)
    assert not out.windows[0]["eligible"] and out.windows[0]["prediction"] is None
    assert "incomplete_features" in out.windows[0]["reasons"]
    assert out.windows[1]["eligible"] and out.result.status == "success"
    assert calls[0].shape == (1, 36)
    assert np.isnan(out.arrays["frame_features"][:30, 2]).all()
    assert np.all(out.arrays["landmarks"][:30, 15, 1] < 0)
    assert out.windows[0]["features"][8] is None


def test_partial_tail_and_single_window_are_explicit(tmp_path, fake_runtime):
    folder, calls, _, _ = fake_runtime
    out = engine.classify_video(str(small_video(tmp_path, frames=35)), model_dir=folder)
    assert out.result.status == "success" and len(out.windows) == 1
    assert out.metadata["uncovered_frames"] == list(range(30, 35))
    assert any("SINGLE_WINDOW" in w for w in out.result.warnings)
    assert any("PARTIAL_TAIL" in w for w in out.result.warnings)


def test_less_than_one_window_is_inconclusive(tmp_path, fake_runtime):
    folder, calls, _, _ = fake_runtime
    out = engine.classify_video(str(small_video(tmp_path, frames=29)), model_dir=folder)
    assert out.result.status == "error" and out.result.exercise is None
    assert out.windows == [] and not calls


def test_tied_video_votes_are_inconclusive_in_public_contract(tmp_path, fake_runtime, monkeypatch):
    folder, calls, _, _ = fake_runtime
    original = engine.load_assets
    def assets(path):
        predictor, receipt, model = original(path)
        predictor.predict = lambda X, feature_names: np.array(["squats", "bicep_curls"])
        return predictor, receipt, model
    monkeypatch.setattr(engine, "load_assets", assets)
    out = engine.classify_video(str(small_video(tmp_path)), model_dir=folder)
    assert out.result.status == "error" and out.result.exercise is None
    assert "[TIED_VOTES]" in out.result.message and out.agreement == .5
    assert [w["prediction"] for w in out.windows] == ["squats", "bicep_curls"]
    assert any("DIVERGENT_VOTES" in w for w in out.result.warnings)


def test_video_features_equal_existing_training_formulas_without_label_inputs(tmp_path, fake_runtime):
    from src.data.supervised_processing import derive_features
    folder, _, _, _ = fake_runtime
    out = engine.classify_video(str(small_video(tmp_path)), model_dir=folder)
    # Somente teste de paridade: o adaptador histórico exige IDs; o motor não os recebe.
    plan = {"segment": {"id": "parity", "session": "test", "exercise": "squats"},
            "participant_id": 0, "source_csv_record": 1}
    old = derive_features(out.arrays, 320, 240, plan)
    assert np.array_equal(out.arrays["frame_features"], old["frames"]["values"], equal_nan=True)
    assert np.array_equal(out.arrays["window_features"], old["windows"]["values"], equal_nan=True)
    assert np.array_equal(out.arrays["window_features_valid"], old["windows"]["valid"])


def test_actual_classifier_and_pose_assets_load_without_mutation():
    if not (engine.DEFAULT_MODEL / "random_forest.joblib").exists():
        pytest.skip("Requer bundle científico local; não usa dados do teste reservado.")
    before = {p: digest(p) for p in engine.DEFAULT_MODEL.iterdir() if p.is_file()}
    predictor, receipt, path = engine.load_assets(engine.DEFAULT_MODEL)
    assert predictor.schema == make_schema()
    assert digest(path) == receipt["sha256"]
    assert all(digest(p) == sha for p, sha in before.items())
