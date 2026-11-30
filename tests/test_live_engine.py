"""Motor ao vivo: o refactor do pós-pose não pode mudar o resultado do upload."""

import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

from src.models import video_engine as engine
from test_video_engine import fake_runtime, small_video  # noqa: F401  (fixture e gerador de vídeo)

# Digests calculados ANTES do refactor (classify_video original, detector falso).
GOLDEN = {
    "default60": "cbc9c15ebf18f2458e80b2b0004e1a130f44b11bc98025711eb2819d912bf908",
    "default90": "833ddaaf6d30942d879ebe21a6ae9c14e1d2f617c78232845359b048f3b35bd7",
    "no_pose": "6c86118cfcb1de11980ca75078dda391f8f255c1a732a94c79bd36d5e540fd3f",
    "missing_wrist": "d3049db7b1f0f2abff62a21fcf3de8c014b05022e2bfdd053f3382d394b83792",
}


def classification_digest(analysis):
    """Resumo estável de result, janelas, votos e todos os arrays (metadados com tempos ficam fora)."""
    h = hashlib.sha256()
    h.update(json.dumps(asdict(analysis.result), sort_keys=True, default=str).encode())
    h.update(json.dumps(analysis.windows, sort_keys=True, default=str).encode())
    h.update(json.dumps(analysis.votes, sort_keys=True).encode())
    h.update(repr(analysis.agreement).encode())
    for name in sorted(analysis.arrays):
        arr = np.asarray(analysis.arrays[name])
        h.update(name.encode() + str(arr.dtype).encode() + str(arr.shape).encode() + arr.tobytes())
    return h.hexdigest()


@pytest.mark.parametrize("case,frames,options", [
    ("default60", 60, {}),
    ("default90", 90, {}),
    ("no_pose", 60, {"no_pose": True}),
    ("missing_wrist", 90, {"missing_wrist": True}),
])
def test_classify_video_unchanged_after_refactor(tmp_path, fake_runtime, case, frames, options):  # noqa: F811
    folder, _, _, install_detector = fake_runtime
    install_detector(**options)
    analysis = engine.classify_video(str(small_video(tmp_path, frames=frames)), model_dir=folder)
    assert classification_digest(analysis) == GOLDEN[case]


MAIN_REPO = Path(__file__).resolve().parents[1].parents[2]  # worktree em <repo>/.local/worktrees/<nome>
W12 = MAIN_REPO / ".local" / "ra03_functional" / "v1" / "w12_reviewed_squat.mp4"


def extract_frame_poses(path, side=960):
    """Pose quadro a quadro com o detector real, em JPEG q=60 de lado maior 960, como o navegador envia."""
    import cv2
    from src.data.processing_run import check_model
    from src.pose.extraction import mediapipe_detector, result_arrays, to_rgb

    root = Path(__file__).resolve().parents[1]
    _, model = check_model(root)
    capture = cv2.VideoCapture(str(path))
    times, poses, shape = [], [], None
    with mediapipe_detector(model) as detect:
        while capture.grab():
            raw = capture.get(cv2.CAP_PROP_POS_MSEC)
            _, bgr = capture.retrieve()
            height, width = bgr.shape[:2]
            scale = side / max(height, width)
            if scale < 1:
                bgr = cv2.resize(bgr, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
            _, buffer = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 60])
            bgr = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
            shape = bgr.shape[:2]
            times.append(raw)
            poses.append(result_arrays(detect(to_rgb(bgr), int(round(raw - times[0])))))
    capture.release()
    return np.asarray(times), poses, shape[1], shape[0]


@pytest.mark.skipif(not W12.is_file(), reason="Requer o recorte w12 local.")
def test_pose_sequence_matches_upload():
    from src.live.engine import analyze_pose_sequence
    from src.models.inference import load_classifier

    times, poses, width, height = extract_frame_poses(W12)
    predictor = load_classifier(Path(__file__).resolve().parents[1] / "models/stage5_1/rf_v1")
    result = analyze_pose_sequence(times, poses, width, height, predictor)
    assert result.exercise == "squats"
    assert result.repetitions == 2
    assert result.eligible_windows > 0


def pose_at(value, detected=True):
    landmarks = np.full((33, 5), np.nan)
    landmarks[:] = value
    return detected, landmarks, landmarks.copy()


def test_bridge_gaps_interpolates_short_gaps_on_the_linear_segment():
    from src.live.engine import bridge_gaps

    times = np.array([0.0, 50.0, 150.0, 200.0])  # um quadro perdido entre 50 e 150
    new_times, new_poses = bridge_gaps(times, [pose_at(0.0), pose_at(10.0), pose_at(30.0), pose_at(40.0)])
    assert list(new_times) == [0.0, 50.0, 100.0, 150.0, 200.0]
    assert new_poses[2][0] and new_poses[2][1][0, 0] == pytest.approx(20.0) and new_poses[2][2][5, 1] == pytest.approx(20.0)


def test_bridge_gaps_leaves_regular_long_and_undetected_gaps_alone():
    from src.live.engine import bridge_gaps

    regular = np.arange(0.0, 1000.0, 50.0)
    same, _ = bridge_gaps(regular, [pose_at(1.0)] * len(regular))
    assert same is regular
    long_gap = np.array([0.0, 50.0, 400.0])  # 350 ms: câmera travou, fica vazia
    assert bridge_gaps(long_gap, [pose_at(1.0)] * 3)[0] is long_gap
    times = np.array([0.0, 100.0])
    _, poses = bridge_gaps(times, [pose_at(1.0), pose_at(np.nan, detected=False)])
    assert [p[0] for p in poses] == [True, False, False]


def test_bridged_jitter_and_losses_leave_few_empty_slots_at_15_and_20_fps():
    from src.live.engine import bridge_gaps
    from src.models.temporal_grid import plan_grid

    rng = np.random.default_rng(1)
    for fps in (20, 15):
        nominal = 1000 + np.arange(0, 8000, 1000 / fps)
        times = nominal + rng.uniform(-15, 15, len(nominal))
        times = times[rng.random(len(times)) > 0.03]
        new_times, _ = bridge_gaps(times, [pose_at(1.0)] * len(times))
        plan = plan_grid(new_times)
        assert plan.counts["empty"] == 0, (fps, plan.counts)
        assert plan.measured_fps >= 15


def test_display_exercise_requires_two_windows_and_two_thirds():
    from src.live.engine import LiveAnalysis, display_exercise_for

    assert display_exercise_for("curl", {"curl": 1, "squats": 0}, 1) is None
    assert display_exercise_for("squats", {"squats": 2, "curl": 1}, 3) == "squats"
    assert display_exercise_for("squats", {"squats": 3, "curl": 2}, 5) is None
    assert display_exercise_for("squats", {"squats": 2, "curl": 0}, 2) == "squats"
    assert display_exercise_for(None, {"squats": 1, "curl": 1}, 2) is None
    assert LiveAnalysis("squats", 1, 5, None).display_exercise == "squats"


def test_live_analysis_features_default_and_not_compared():
    from src.live.engine import LiveAnalysis

    a = LiveAnalysis("squats", 1, 5, None)
    b = LiveAnalysis("squats", 1, 5, None, features=np.zeros((5, 36)))
    assert a.features is None and a == b


def test_observed_repetitions_when_counter_abstains():
    from types import SimpleNamespace

    from src.live.engine import observed_repetitions

    ev = lambda t: {"target_timestamp_msec": t, "start_timestamp_msec": t - 400, "completion_timestamp_msec": t + 400,
                    "start_frame": 0, "end_frame": 1}
    curls = SimpleNamespace(exercise="bicep_curls", events=[],
                            per_arm={"left": {"events": [ev(1000), ev(3000)]}, "right": {"events": [ev(1010), ev(3005)]}})
    assert observed_repetitions(curls) == 2
    squats = SimpleNamespace(exercise="squats", events=[{}, {}, {}], per_arm={})
    assert observed_repetitions(squats) == 3
    assert observed_repetitions(SimpleNamespace(exercise="squats", events=[], per_arm={})) is None
