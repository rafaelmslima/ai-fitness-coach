"""Trava de abertura, paridade com a Etapa 2 e estatística do gate v2."""

from pathlib import Path

import numpy as np
import pytest

from scripts import train_gate_v2 as exp


@pytest.mark.parametrize("phase", ("freeze", "validate"))
@pytest.mark.parametrize("path", (
    Path("data/processed/test_reserved/mendeley/subject_001.npz"), exp.etapa.OUT / "test_windows.npz",
))
def test_reserved_mendeley_is_closed_before_test(tmp_path, phase, path):
    with pytest.raises(PermissionError, match="Somente a fase test"):
        exp.input_file(tmp_path, path, phase)


def test_test_phase_requires_receipt_before_opening_reserved_file(tmp_path):
    with pytest.raises(PermissionError, match="recibo"):
        exp.input_file(tmp_path, "data/processed/test_reserved/mendeley/subject_001.npz", "test")


@pytest.mark.parametrize("path", (
    "data/raw/mm-fit/w13/w13_labels.csv", "data/processed/exercise_gate/landmarks/w18.npz",
    "data/raw/mm-fit/w20/w20_rgb.mp4",
))
def test_reserved_mmfit_remains_closed_in_test(tmp_path, path):
    with pytest.raises(PermissionError, match="MM-Fit reservado"):
        exp.input_file(tmp_path, path, "test")


def test_parity_aligns_window_ids_and_compares_exact_features():
    a, b = np.arange(36, dtype=float), np.arange(36, dtype=float) + 1
    table = {"y": np.asarray([1, 0, 1]), "window_id": np.asarray(["a", "x", "b"]),
             "X": np.stack((a, np.zeros(36), b))}
    baseline = {"source": np.asarray(["mmfit", "mendeley", "mendeley"]),
                "window_id": np.asarray(["z", "b", "a"]), "X": np.stack((a, b, a))}
    assert exp.feature_parity(table, baseline) == {
        "windows": 2, "features": 36, "maximum_absolute_delta": 0.0, "identical": True,
    }
    table["X"][0, 0] = np.nextafter(0., 1.)
    with pytest.raises(ValueError, match="Atributos"):
        exp.feature_parity(table, baseline)


def test_fit_weights_give_each_source_equal_scaler_mass():
    mm = [{"training": [(np.zeros(36), 0), (np.zeros(36), 1)]}]
    external = {"X": np.ones((8, 36)), "y": np.asarray([0, 1]*4)}
    model, receipt = exp.fit_equal(mm, external)
    np.testing.assert_array_equal(model.named_steps["standardscaler"].mean_, np.full(36, .5))
    assert receipt["each_source_weight_sum_before_class_weighting"] == 5


def test_auc_bootstrap_counts_ties_and_cluster_units():
    person = np.asarray(["a", "a", "b", "b"])
    y = np.asarray([0, 1, 0, 1])
    v1 = np.asarray([.1, .1, .1, .1])
    v2 = np.asarray([.05, .8, .05, .8])
    result = exp.bootstrap(person, y, {"v1": v1, "v2": v2}, draws=100)
    assert result["valid_draws"] == 100 and result["people"] == 2
    assert result["auc_delta_v2_minus_v1"]["ci95"] == [.5, .5]
    assert result["positive_p_below_030_delta_v2_minus_v1"]["ci95"] == [-1., -1.]


def test_video_without_eligible_windows_is_counted_separately():
    base = {"subject": "p", "exercise": "squat", "form": "good", "view": "side"}
    rows = [dict(base, video="pos", y=1), dict(base, video="neg", y=0)]
    result = exp.video_metrics(rows, np.asarray([], dtype=str), np.asarray([], dtype=int), .5)
    assert result["positive_no_windows"] == result["negative_no_windows"] == 1
    assert result["positive_pass"] == 0 and result["negative_blocked"] == 1


def test_empty_stratum_has_no_rates_and_zero_confusion_counts():
    empty = np.asarray([], dtype=int)
    result = exp.window_metrics(empty, empty.astype(float), empty)
    assert result["total"] == 0 and result["confusion"] == [[0, 0], [0, 0]]
    assert all(result[key] is None for key in ("auc", "accuracy", "positive_p_below_030"))
