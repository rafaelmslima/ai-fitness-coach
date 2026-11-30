import numpy as np
import pytest

from src.models import cnn_experiment as exp
from src.models.cnn_experiment import (aggregate_sequence, build_overlapping, interpolate_sequence, rebuild_split,
                                       segment_tables)


def synthetic_frames(n_frames=60, seed=0):
    rng = np.random.default_rng(seed)
    values = rng.normal(size=(n_frames, 9))
    valid = np.ones((n_frames, 9), dtype=bool)
    valid[3, 2] = valid[10, 5] = False  # sparse gaps, coverage stays >= 0.8
    values[~valid] = np.nan
    return {"session": np.full(n_frames, "s01"), "segment_id": np.full(n_frames, "s01-row001"),
            "frame_index": np.arange(100, 100 + n_frames), "timestamp_msec": np.arange(n_frames) * 33.3,
            "values": values, "valid": valid}


def test_sequence_aggregation_matches_project_features():
    frames = synthetic_frames()
    segments = segment_tables(frames)
    segment = segments[("s01", "s01-row001")]
    seq = exp.raw_sequence(segment, 0)
    values, valid = aggregate_sequence(seq)
    assert values.shape == (36,) and valid.all()
    # mean/std/min/max over valid frames only
    col = seq[:, 0]
    assert np.allclose(values[:4], [col.mean(), col.std(), col.min(), col.max()])
    col = seq[:, 2][~np.isnan(seq[:, 2])]
    assert np.allclose(values[8:12], [col.mean(), col.std(), col.min(), col.max()])


def test_rebuild_split_proves_consistency_and_overlap_includes_originals():
    frames = synthetic_frames()
    segments = segment_tables(frames)
    segment = segments[("s01", "s01-row001")]
    ids, X = [], []
    for first in (0, 30):
        values, _ = aggregate_sequence(exp.raw_sequence(segment, first))
        X.append(values)
        ids.append(f"s01-row001:{100 + first}-{129 + first}")
    table = {"window_id": np.asarray(ids), "session": np.full(2, "s01"), "segment_id": np.full(2, "s01-row001"),
             "X": np.stack(X), "y": np.full(2, "squats"), "participant_id": np.zeros(2, dtype=int)}
    sequences, proof = rebuild_split(table, segments)
    assert sequences.shape == (2, 30, 9) and proof["max_abs_diff"] <= 1e-12 and not proof["exceptions"]
    all_windows = {"session": np.asarray(["s01"]), "segment_id": np.asarray(["s01-row001"]),
                   "label_status": np.asarray(["needs_review"]), "frame_start": np.asarray([130]), "frame_end": np.asarray([159])}
    overlap, stats = build_overlapping(table, all_windows, segments, 5)
    assert stats["originals_included"] == 1 and stats["dropped_overlaps_needs_review"] > 0
    assert set(table["window_id"][:1]) <= set(overlap["window_id"].tolist())
    assert overlap["sequences"].shape[1:] == (30, 9)


def test_interpolation_fills_nan_linearly():
    seq = np.tile(np.arange(30.0)[:, None], (1, 9))
    seq[5:7, 0] = np.nan
    seq[0, 1] = np.nan
    out = interpolate_sequence(seq)
    assert not np.isnan(out).any() and np.allclose(out[5:7, 0], [5, 6]) and out[0, 1] == 1


try:
    import torch
except ImportError:  # torch absent (.venv-api)
    torch = None
needs_torch = pytest.mark.skipif(torch is None, reason="torch ausente")


@needs_torch
def test_network_forward_shape_and_parameter_count():
    model = exp.make_network()
    out = model(torch.zeros(4, 9, 30))
    assert out.shape == (4, 3)
    assert exp.parameter_count(model) == 6851


@needs_torch
def test_augmentation_keeps_shape_and_train_one_runs():
    g = torch.Generator().manual_seed(0)
    x = torch.randn(8, 9, 30)
    assert exp.augment(x, g).shape == x.shape
    rng = np.random.default_rng(0)
    xs = rng.normal(size=(20, 9, 30)).astype(np.float32)
    ys = np.arange(20) % 3
    model, seconds, loss = exp.train_one(xs, ys, seed=0, epochs=2)
    assert exp.predict(model, xs).shape == (20,) and np.isfinite(loss)


@needs_torch
def test_phases_refuse_without_freeze_and_twice(tmp_path):
    with pytest.raises(FileNotFoundError):
        exp.final_test(tmp_path)
    with pytest.raises(FileNotFoundError):
        exp.train_validate(tmp_path)
    data = tmp_path / exp.DATA
    data.mkdir(parents=True)
    (data / "test_started.json").write_text("{}")
    with pytest.raises(FileExistsError):
        exp.final_test(tmp_path)
    with pytest.raises(FileExistsError):
        exp.freeze(tmp_path)
