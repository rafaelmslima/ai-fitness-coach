"""Regressões da geometria temporal, dos denominadores e do isolamento."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from src.experiments.temporal_fps import data
from src.experiments.temporal_fps.representation import (
    SCENARIOS, Variant, calibrate_fixed, observations, pair_mask, sample_indices, schema, timeline, validate_matrix,
    window_targets, windows,
)
from src.experiments.temporal_fps.study import ABSTAIN, metric_slice, weight_training
from src.pose.quality import landmark_masks

ROOT = Path(__file__).resolve().parents[3]


def fake_clip(t, *, detected=True):
    length = len(t)
    landmarks = np.full((length, 33, 5), .5)
    landmarks[..., 3:] = .95
    joints = {11: (.30, .20), 12: (.60, .20), 13: (.27, .31), 14: (.65, .33),
              15: (.25, .43), 16: (.65, .48), 23: (.32, .50), 24: (.58, .50),
              25: (.34, .66), 26: (.64, .64), 27: (.38, .81), 28: (.67, .82)}
    for joint, xy in joints.items():
        landmarks[:, joint, :2] = np.array(xy)[None, :] + np.stack([np.zeros(length), .1 * t], axis=1)
    static = landmark_masks(landmarks, np.full(length, detected, dtype=bool))["valid_landmark"]
    return SimpleNamespace(landmarks=landmarks, static=static, times=t, width=1_000, height=1_000,
                           frames=np.arange(length), group="train")


@pytest.mark.parametrize("pts", [[0, 0, .04], [.1, .09], [0, np.nan], [0, np.inf], [-.001, 0]])
def test_pts_invalidos_recusados(pts):
    with pytest.raises(ValueError, match="PTS"):
        timeline(pts)


def test_subsample_cfr_strictly_preserves_source_and_refuses_upsampling():
    t = np.arange(120) / 30
    for rate in ("5", "10", "15"):
        idx = sample_indices(t, 4., rate, "dev")
        assert len(idx) == int(rate) * 4
        assert np.allclose(np.diff(t[idx]), 1 / int(rate))
    for rate in ("20", "24", "25"):
        idx = sample_indices(t, 4., rate, "dev")
        assert len(idx) == int(rate) * 4 and np.unique(np.diff(idx)).tolist() == [1, 2]
    with pytest.raises(ValueError, match="ultrapassa"):
        sample_indices(np.arange(20)/10, 2., "25", "dev")


def test_variant_and_loss_are_reproducible_and_do_not_create_observations():
    t = np.arange(180) / 30
    for mode in SCENARIOS:
        a = sample_indices(t, 6, mode, "clip1")
        assert np.array_equal(a, sample_indices(t, 6, mode, "clip1"))
        assert (np.diff(a) > 0).all() and ((0 <= a) & (a < len(t))).all()
    base = sample_indices(t, 6, "15", "clip1")
    random = sample_indices(t, 6, "random_loss_15", "clip1")
    burst = sample_indices(t, 6, "burst_loss_15", "clip1")
    assert set(random) < set(base) and set(burst) < set(base)
    assert np.diff(t[burst]).max() > .25
    assert len(np.unique(np.diff(sample_indices(t, 6, "vfr_10_20", "clip1")))) > 1


def test_real_dt_hip_speed_with_genuine_index_gaps():
    c = fake_clip(np.array([0., .1, .27, .46, .8]))
    x, _, t = observations(c, np.arange(len(c.times)), "rolling")
    expected = .1 / np.hypot(.3, .02)
    assert np.allclose(x[1:4, 8], expected)
    assert np.allclose(x[1:4, 7], np.diff(t[:4]) * expected)
    assert np.isnan(x[0, 7:]).all() and np.isnan(x[-1, 7:]).all()


def test_no_pose_does_not_create_features_or_movement():
    c = fake_clip(np.arange(30)/30, detected=False)
    x, motion, t = observations(c, np.arange(30), "history")
    row, = windows(x, motion, t, [(0., 1., 0, 29)], Variant())
    assert np.isnan(row["values"]).all()
    assert row["reasons"] == ["feature_coverage", "movement_unobservable"]


def test_gap_and_sparse_data_are_both_visible_even_with_valid_values():
    t = np.array([0., .1, .8])
    x = np.ones((3, 9))
    row, = windows(x, np.ones(3), t, [(0., 1., 0, 29)], Variant())
    assert {"insufficient_observations", "excessive_gap", "feature_coverage"} <= set(row["reasons"])
    assert row["time_coverage"][0] == pytest.approx(.1)


def test_weighted_statistics_and_window_left_boundary():
    t = np.array([0., .10, .20, .40, .60, .80, .95, 1., 1.20, 1.40, 1.60, 1.80])
    x = np.tile(t[:, None], (1, 9))
    weights = np.r_[0., .10, .10, .20, .20, .20, .15]
    s = [(0., 1., 0, 29), (1., 2., 30, 59)]
    a, b = windows(x, np.ones(len(t)), t, s, Variant(displacement="raw"))
    obs, _ = windows(x, np.ones(len(t)), t, s, Variant(displacement="raw", weights="observation"))
    mean = np.average(t[:7], weights=weights)
    assert a["values"][:4] == pytest.approx([mean,
        np.sqrt(np.average((t[:7]-mean)**2, weights=weights)), 0., .95])
    assert obs["values"][0] == pytest.approx(t[:7].mean())
    assert a["counts"][0] == 7 and b["counts"][0] == 5 and b["values"][2] == 1.


def test_targets_require_complete_reviewed_intervals_and_exclude_partial_tail():
    c = SimpleNamespace(times=np.arange(119)/30, frames=np.arange(119)+100, duration=119/30,
                        approved={100:129,130:159,190:219})
    assert window_targets(c,1.) == [(0.,1.,100,129),(1.,2.,130,159)]
    assert window_targets(c,1.5) == [(0.,1.5,100,144)]
    assert window_targets(c,2.) == [(0.,2.,100,159)]


def test_causal_policies_close_prefix_without_future_leak():
    t = np.arange(21) / 10
    speeds = np.broadcast_to(np.r_[np.full(8,.1), 2., np.full(12,3.)][:,None], (21,33))
    for kind in ("history","rolling","fixed"):
        fixed = np.full(33,1.)
        left = pair_mask(speeds[:9],t[:9],kind,fixed)
        assert np.array_equal(left,pair_mask(speeds,t,kind,fixed)[:9]) and not left[-1].any()
    assert not pair_mask(speeds[:9],t[:9],"batch")[-1].any()
    assert pair_mask(speeds,t,"batch")[8].all()


def test_equivalent_displacement_is_algebraic_copy_of_speed():
    t = np.arange(30)/30
    values = np.column_stack([np.ones((30,8)), np.linspace(-1,2,30)])
    row, = windows(values,np.ones(30),t,[(0.,1.,0,29)],Variant())
    assert np.allclose(row["values"][28:32], row["values"][32:36] / 30)


def test_calibration_rejects_validation():
    c = fake_clip(np.arange(30)/30)
    assert calibrate_fixed([c]).shape == (33,)
    c.group = "validation"
    with pytest.raises(ValueError, match="treino"):
        calibrate_fixed([c])


def test_weighting_per_participant_and_per_base_window():
    rows = [{"group": "train", "segment": s, "first": 0, "last": 29, "participant": p}
            for p, s in ((0, "a"), (0, "a"), (0, "b"), (1, "c"))]
    w = weight_training(rows)
    assert w.tolist() == [0.5, 0.5, 1., 2.]
    rows[2]["group"] = "validation"
    with pytest.raises(ValueError, match="treino"):
        weight_training(rows)


def test_audit_selection_never_reads_held_out_split(monkeypatch):
    groups = {"train": {0}, "validation": {3}, "test": {4,7,9}}
    manifest = {"splits": {group: {"participants": list(people), "window_ids": [f"{group}:0-29"]}
                           for group, people in groups.items()}}
    monkeypatch.setattr(data,"read_json",lambda path: manifest)
    seen = []
    def load(root, group, receipt):
        assert group != "test"
        seen.append(group)
        return {k: np.array([v]) for k, v in {"participant_id": next(iter(groups[group])), "split": group,
               "window_id": f"{group}:0-29", "segment_id": group, "y": "squats",
               "frame_start": 0, "frame_end": 29}.items()}
    monkeypatch.setattr(data,"load_split",load)
    data.approved_windows(Path("."), Path("."))
    assert seen == ["train","validation"]
    manifest["splits"]["validation"]["participants"] = [0]
    with pytest.raises(ValueError, match="sobrepostas"):
        data.approved_windows(Path("."), Path("."))


def test_report_keeps_abstentions_in_confusion_and_inclusive_denominator():
    rows = [{"exercise":"squats","prediction":"squats","reasons":[]},
            {"exercise":"squats","prediction":ABSTAIN,"reasons":["excessive_gap"]},
            {"exercise":"jumping_jacks","prediction":ABSTAIN,"reasons":["feature_coverage"]}]
    report = metric_slice(rows, ("squats","jumping_jacks"))
    assert report["coverage"] == report["inclusive"]["accuracy"] == 1/3
    assert report["eligible_only"]["accuracy"] == 1 and report["confusion_true_by_predicted"][0][3] == 1
    assert report["inclusive"]["per_class"]["squats"]["recall"] == .5


def test_schema_fixed_dimension_experimental_semantics():
    expected = schema(Variant())
    path = ROOT / "docs/experiments/temporal_fps/feature_schema_v1.json"
    assert expected == json.loads(path.read_text(encoding="utf8"))
    X = np.zeros((2,36))
    names = [col["name"] for col in expected["columns"]]
    validate_matrix(X,names,expected)
    with pytest.raises(ValueError, match="schema experimental"):
        validate_matrix(X,names[::-1],expected)


def test_protected_originals_match_real_receipts():
    source = os.environ.get("FPS_DEV_SOURCE")
    if source is None:
        pytest.skip("Requer acervo provisionado via FPS_DEV_SOURCE.")
    receipt = data.protected_hashes(Path(source), ROOT)
    assert receipt["random_forest.joblib"] == "fe74bece36c79d29e397fe7344f0977b40aa88d27f283a41c6991fabfc35e359"
    assert receipt["counter_v2_code"] == "5c5c0e795aa0990881f45235c1e26812dbe80293059803d2a6a0602d990ba12b"
