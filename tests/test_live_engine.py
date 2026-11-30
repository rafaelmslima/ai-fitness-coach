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
