import numpy as np
import pytest

from src.models import rf_overlap_experiment as exp


def test_mcnemar_exact_known_case():
    # 5 janelas só A acerta, 1 só B acerta, 4 ambas: p = 2*P(X<=1 | n=6) = 2*7/64 = 0.21875
    a = np.array([1] * 5 + [0] + [1] * 4, bool)
    b = np.array([0] * 5 + [1] + [1] * 4, bool)
    r = exp.mcnemar_exact(a, b)
    assert (r["only_a_correct"], r["only_b_correct"]) == (5, 1)
    assert r["p_value"] == pytest.approx(0.21875)
    assert exp.mcnemar_exact(a, a)["p_value"] == 1.0


def test_bootstrap_identical_predictions_gives_zero_difference():
    y = np.array(["squats", "bicep_curls", "jumping_jacks"] * 4)
    seg = np.repeat(["s1", "s2", "s3"], 4)
    r = exp.segment_bootstrap(y, y, y, seg, reps=200)
    assert r["macro_f1_diff"]["ci95"] == [0.0, 0.0] and r["accuracy_diff"]["observed"] == 0.0


def test_majority_vote_and_tie_break():
    votes = [np.array(["a", "b", "a"]), np.array(["b", "b", "b"]), np.array(["a", "a", "b"])]
    assert exp.majority_vote(votes).tolist() == ["a", "b", "b"]
    assert exp.majority_vote([np.array(["b"]), np.array(["a"])]).tolist() == ["b"]  # empate -> linha 0


def test_test_phase_refuses_before_freeze_and_twice(tmp_path):
    with pytest.raises(FileNotFoundError):
        exp.final_test(tmp_path)
    data = tmp_path / exp.DATA
    data.mkdir(parents=True)
    (data / "test_started.json").write_text("{}")
    with pytest.raises(FileExistsError):
        exp.final_test(tmp_path)
