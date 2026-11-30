"""Testes sintéticos das travas, paridade de features, votos e estatística."""

from pathlib import Path

import numpy as np
import pytest

from src.models import cnn_experiment as cnn
from src.models import etapa2_experiment as exp
from src.features.extraction import aggregate_windows


@pytest.mark.parametrize("phase", ("freeze", "train", "validate"))
@pytest.mark.parametrize("relative", (
    Path("data/processed/test_reserved/mendeley/person.npz"),
    Path("data/raw/mm-fit/w13/w13_labels.csv"),
    exp.HISTORICAL, cnn.RF_DATA / "test.npz",
))
def test_reserved_paths_are_rejected_before_access(tmp_path, relative, phase):
    with pytest.raises(PermissionError, match="reservados"):
        exp.readonly_path(tmp_path, relative, phase)


def test_test_build_refuses_to_read_without_open_receipt(tmp_path):
    with pytest.raises(PermissionError, match="recibo"):
        exp.video_jobs(tmp_path, "test")


def test_rebuilt_features_match_shared_aggregator_with_missing_frames():
    values = np.random.default_rng(0).normal(size=(30, 9))
    valid = np.ones_like(values, dtype=bool)
    valid[3, 1] = valid[7, 7] = False
    values[~valid] = np.nan
    old_row = aggregate_windows(values, valid, np.arange(30), np.arange(30)*1000/30)["rows"][0]
    seq = cnn.raw_sequence({"values": values, "valid": valid}, 0)
    result, complete = cnn.aggregate_sequence(seq)
    assert complete.all()
    np.testing.assert_array_equal(result, old_row["values"])


def test_mendeley_15fps_uses_product_interpolation_only_for_valid_pairs():
    poses = {"pose_detected": np.asarray([True, True, False]),
             "landmarks": np.ones((3, 33, 5)), "world_landmarks": np.ones((3, 33, 5))}
    result = exp.grid(poses, np.arange(3)*1000/15)
    assert result["slot_kind"].tolist() == ["snap", "interp", "snap", "empty", "snap"]


def test_group_tie_breaks_by_mean_among_vote_leaders():
    table = {"y": np.asarray(["squats", "squats"]), "person": np.asarray(["p1", "p1"]),
             "unit": np.asarray(["v1", "v1"])}
    probs = np.asarray([[.51, .49, .0], [.2, .75, .05]])
    group, decision = exp.grouped_vote(table, probs)
    assert len(group["y"]) == 1
    assert decision.tolist() == [1]


def test_t3_penalizes_jumping_jacks_without_averaging_a_third_class():
    y = np.asarray(["squats", "squats", "bicep_curls"])
    result = exp.score_metrics(y, np.asarray([0, 2, 1]), t3=True)
    assert result["macro_f1"] == pytest.approx(5/6)
    assert result["accuracy"] == pytest.approx(2/3)
    assert result["false_jumping_jacks"] == 1


def test_bootstrap_identical_predictions_have_zero_interval():
    table = {"y": np.asarray(["squats", "bicep_curls", "squats", "bicep_curls"]),
             "person": np.asarray(["a", "a", "b", "b"]), "unit": np.asarray(["1", "2", "3", "4"])}
    values = {k: np.asarray([0, 1, 0, 1]) for k in exp.MODEL_ORDER}
    result = exp.paired_analysis(table, values, t3=True, bootstrap=True, draws=20)
    assert all(r["ci95"] == [0.0, 0.0] and r["crosses_zero"] and r["mcnemar_exact_p"] == 1 for r in result.values())
