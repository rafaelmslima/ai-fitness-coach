import json

import numpy as np

from src.live.rest_detector import RestConfig, load_config, motion_score


def standing(n=30, jitter=0.0, seed=0):
    """Pose sintética de pé: ombros y=0.3, quadris y=0.6, membros abaixo; visibilidade alta."""
    rng = np.random.default_rng(seed)
    pts = np.full((n, 33, 5), np.nan)
    base = {11: (.45, .30), 12: (.55, .30), 13: (.43, .45), 14: (.57, .45), 15: (.42, .58), 16: (.58, .58),
            23: (.47, .60), 24: (.53, .60), 25: (.47, .78), 26: (.53, .78), 27: (.47, .95), 28: (.53, .95)}
    for j, (x, y) in base.items():
        pts[:, j, 0] = x + rng.normal(0, jitter, n)
        pts[:, j, 1] = y + rng.normal(0, jitter, n)
        pts[:, j, 2] = 0
        pts[:, j, 3:] = .9
    return pts


def test_still_person_scores_low_and_curl_scores_high():
    still = motion_score(standing(jitter=.001), 720, 1280)
    curl = standing(jitter=.001)
    phase = np.sin(np.linspace(0, 2 * np.pi, 30))
    curl[:, 15, 1] -= .12 * (1 + phase)  # só os punhos sobem e descem
    curl[:, 16, 1] -= .12 * (1 + phase)
    moving = motion_score(curl, 720, 1280)
    assert still is not None and still < RestConfig().threshold
    assert moving is not None and moving > RestConfig().threshold


def test_single_noisy_joint_does_not_count_as_movement():
    pts = standing(jitter=.001)
    pts[:, 15, 0] += np.random.default_rng(1).normal(0, .1, 30)
    assert motion_score(pts, 720, 1280) < RestConfig().threshold


def test_no_pose_is_unknown_not_rest():
    assert motion_score(np.full((30, 33, 5), np.nan), 720, 1280) is None
    low_vis = standing()
    low_vis[..., 3] = .1
    assert motion_score(low_vis, 720, 1280) is None


def test_load_config_reads_known_fields_and_falls_back(tmp_path):
    assert load_config(tmp_path / "missing.json") == RestConfig()
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps({"threshold": .08, "calibration": {"note": "ignored"}}), encoding="utf-8")
    assert load_config(path).threshold == .08
