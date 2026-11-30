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
