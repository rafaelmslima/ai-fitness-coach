"""Geometria conhecida, ausência, causalidade, janelas e integridade; não treina modelos."""

from copy import deepcopy
import csv
import json
from pathlib import Path

import numpy as np
import pytest

from src.features.geometry import angle_degrees, to_pixels
from src.features.extraction import FEATURE_NAMES, GeometryPolicy, aggregate_windows, compute_frame_features, feature_schema
from src.features.pipeline import run_features, validate_masks, validate_partial_review, write_table


def skeleton(n=8):
    pixels = np.zeros((n, 33, 2), dtype=float)
    coordinates = {11: (600, 200), 12: (680, 200), 13: (560, 300), 14: (720, 300),
                   15: (520, 400), 16: (760, 400), 23: (610, 400), 24: (670, 400),
                   25: (610, 530), 26: (670, 530), 27: (610, 660), 28: (670, 660)}
    for j, point in coordinates.items(): pixels[:, j] = point
    static = np.ones((n, 33), dtype=bool)
    temporal = static.copy()
    temporal[0] = False
    return pixels / [1280, 720], static, temporal, np.arange(300, 300 + n), np.arange(n) * 1000 / 30


def compute(data, **kwargs):
    return compute_frame_features(*data, 1280, 720, **kwargs)


@pytest.mark.parametrize("a,b,c,expected", [((1, 0), (0, 0), (0, 1), 90), ((1, 0), (0, 0), (-1, 0), 180),
                                                  ((1, 0), (0, 0), (2, 0), 0)])
def test_known_angles(a, b, c, expected):
    values, valid = angle_degrees(np.array([a]), np.array([b]), np.array([c]), np.array([True]), .1)
    assert valid[0] and values[0] == pytest.approx(expected)


def test_aspect_ratio_correction_is_required_for_angles():
    pixel_points = np.array([[200., 200.], [100., 100.], [200., 0.]])
    normalized = pixel_points / [1280, 720]
    correct, _ = angle_degrees(*[to_pixels(p[None], 1280, 720) for p in normalized], np.array([True]))
    wrong, _ = angle_degrees(*[p[None] for p in normalized], np.array([True]), .001)
    assert correct[0] == pytest.approx(90)
    assert abs(wrong[0] - 90) > 20


@pytest.mark.parametrize("case", ["zero_vector", "short_vector", "missing", "masked"])
def test_unstable_or_missing_angle_returns_nan(case):
    a, b, c = np.array([[100., 0.]]), np.array([[0., 0.]]), np.array([[0., 100.]])
    eligible = np.array([True])
    if case == "zero_vector": a[:] = 0
    elif case == "short_vector": a[:] = [.1, 0]
    elif case == "missing": a[:] = np.nan
    else: eligible[:] = False
    values, valid = angle_degrees(a, b, c, eligible)
    assert not valid[0] and np.isnan(values[0])


def test_feature_schema_same_for_all_classes_and_only_numeric_predictors():
    data = skeleton()
    result = compute(data)
    assert result["values"].shape == (8, 9) and result["valid"].shape == (8, 9)
    assert len(FEATURE_NAMES) == len(feature_schema()) == 9
    assert not set(FEATURE_NAMES) & {"exercise", "session", "participant_id", "segment_id", "z", "world_landmarks"}
    np.testing.assert_allclose(result["values"][:, :4], 180)
    assert result["values"][0, 6] == pytest.approx(60 / np.hypot(10, 200))
    assert np.isnan(result["values"][0, 7:]).all()  # primeiro frame não tem deslocamento/velocidade


def test_translation_and_pixel_scale_do_not_change_geometric_features():
    data = skeleton()
    original = compute(data)
    moved = list(data)
    moved[0] = data[0] + [20 / 1280, 10 / 720]
    translated = compute(moved)
    scaled = compute_frame_features(*data, 2560, 1440)
    np.testing.assert_allclose(original["values"], translated["values"], atol=1e-10)
    np.testing.assert_allclose(original["values"], scaled["values"], atol=1e-10)


def test_missing_wrist_masks_only_dependent_elbow_angle():
    data = skeleton()
    data[1][2, 15] = False
    result = compute(data)
    assert not result["valid"][2, 2] and np.isnan(result["values"][2, 2])
    assert result["valid"][2, 4]  # ombro usa quadril/ombro/cotovelo, sem punho
    assert result["valid"][2, 0] and result["valid"][2, 3]


def test_no_torso_reference_does_not_disable_independent_angles():
    data = skeleton()
    data[1][:, 11] = False
    result = compute(data)
    assert result["normalization"]["scale_px"] is None
    assert result["valid"][:, 0].all()
    assert np.isnan(result["values"][:, 6:]).all()


def test_causal_reference_never_backfills_or_uses_future_statistics():
    data = skeleton()
    data[1][0, 11] = False
    original = compute(data)
    assert original["normalization"]["reference_frame"] == 301
    assert np.isnan(original["values"][0, 6:]).all()
    assert np.isnan(original["values"][1, 7:]).all()
    altered = deepcopy(data)
    altered[0][-1, (11, 12), 1] += .1
    changed = compute(altered)
    assert original["normalization"] == changed["normalization"]
    np.testing.assert_array_equal(original["values"][:-1], changed["values"][:-1])


def test_real_zero_distance_is_not_missing_value_imputation():
    data = skeleton()
    data[0][:, 28] = data[0][:, 27]
    result = compute(data)
    assert result["valid"][:, 6].all() and (result["values"][:, 6] == 0).all()


def test_hip_displacement_velocity_use_actual_time_and_fixed_scale():
    data = skeleton(4)
    data[0][:, (23, 24), 1] += np.arange(4)[:, None] * 2 / 720
    data = (*data[:4], np.array([0., 10., 30., 60.]))
    result = compute(data)
    scale = np.hypot(10, 200)
    np.testing.assert_allclose(result["values"][1:, 7], 2 / scale)
    np.testing.assert_allclose(result["values"][1:, 8], (2 / scale) / np.array([.01, .02, .03]))
    assert result["normalization"]["scale_px"] == pytest.approx(scale)


def test_gaps_masks_and_invalid_hip_do_not_create_motion_across_absence():
    data = skeleton()
    data[1][2, 23] = False
    data[2][5, 24] = False
    data[3][6:] += 1
    result = compute(data)
    assert np.isnan(result["values"][[0, 2, 3, 5, 6], 7:]).all()
    assert result["valid"][[1, 4, 7], 7:].all()
    assert result["valid"][5, 0]  # alerta temporal não invalida geometria estática


@pytest.mark.parametrize("case", ["repeated_time", "regressive_time", "missing_time", "negative_time", "repeated_frame", "z_input"])
def test_invalid_sequence_or_xy_shape_rejected(case):
    data = list(skeleton())
    if case == "repeated_time": data[4][2] = data[4][1]
    elif case == "regressive_time": data[4][2] = 0
    elif case == "missing_time": data[4][2] = np.nan
    elif case == "negative_time": data[4][0] = -1
    elif case == "repeated_frame": data[3][2] = data[3][1]
    else: data[0] = np.zeros((8, 33, 3))
    with pytest.raises(ValueError): compute(data)


def test_inputs_preserved_and_policy_rejects_nonpositive_limits():
    data = skeleton()
    before = deepcopy(data)
    compute(data)
    for left, right in zip(data, before): np.testing.assert_array_equal(left, right)
    with pytest.raises(ValueError): GeometryPolicy(min_body_scale_px=0)


def test_window_statistics_coverage_and_missing_values():
    data = skeleton(8)
    features = np.tile(np.arange(8)[:, None], (1, 9)).astype(float)
    valid = np.ones_like(features, dtype=bool)
    valid[:2, 0] = False
    features[:2, 0] = np.nan
    windows = aggregate_windows(features, valid, data[3], data[4], 4, 4, .8)
    first, second = windows["rows"]
    assert first["valid_count"][0] == 2 and first["coverage"][0] == .5
    assert np.isnan(first["values"][:4]).all() and not first["valid"][:4].any()
    np.testing.assert_allclose(first["values"][4:8], [1.5, np.std([0, 1, 2, 3]), 0, 3])
    assert second["values"][0] == 5.5 and second["frame_start"] == 304


def test_overlapping_windows_and_partial_tail_are_explicit():
    data = skeleton(10)
    r = compute(data)
    overlapping = aggregate_windows(r["values"], r["valid"], data[3], data[4], 4, 2)
    assert overlapping["overlapping"] and [r["frame_start"] for r in overlapping["rows"]] == [300, 302, 304, 306]
    disjoint = aggregate_windows(r["values"], r["valid"], data[3], data[4], 4)
    assert not disjoint["overlapping"] and disjoint["uncovered_frames"] == [308, 309]
    assert all(row["frame_count"] == 4 for row in disjoint["rows"])


def test_windows_never_cross_frame_gaps_or_invent_short_windows():
    data = skeleton(8)
    data[3][4:] += 10
    r = compute(data)
    windows = aggregate_windows(r["values"], r["valid"], data[3], data[4], 4, 1)
    assert [(w["frame_start"], w["frame_end"]) for w in windows["rows"]] == [(300, 303), (314, 317)]
    short = aggregate_windows(r["values"][:2], r["valid"][:2], data[3][:2], data[4][:2], 4)
    assert short["rows"] == [] and short["uncovered_frames"] == [300, 301]


@pytest.mark.parametrize("size,stride,coverage", [(0, 1, .8), (4, 0, .8), (True, 1, .8), (4, 4, 0), (4, 4, 1.1)])
def test_invalid_window_parameters_rejected(size, stride, coverage):
    data = skeleton()
    r = compute(data)
    with pytest.raises(ValueError): aggregate_windows(r["values"], r["valid"], data[3], data[4], size, stride, coverage)


def test_window_does_not_accept_fabricated_values_in_missing_slots():
    data = skeleton()
    r = compute(data)
    r["values"][0, 7] = 0
    with pytest.raises(ValueError, match="NaN"):
        aggregate_windows(r["values"], r["valid"], data[3], data[4])


def test_partial_review_preserves_pending_scope_and_exact_three_graphs():
    root = Path(__file__).resolve().parents[1]
    quality_path = root / "data/processed/pose_quality/w16/v2/quality_report.json"
    # A função usa só metadados: fixtures mínimas, sem exigir os dados locais.
    quality = {"segments": [{"segment": {"id": sid}, "plots": plots} for sid, plots in (
        ("w16-row001", ["hip.png", "knee.png", "ankle.png"]), ("w16-row024", ["shoulder.png", "elbow.png", "wrist.png"]),
        ("w16-row031", ["shoulder.png", "wrist.png", "hip.png", "ankle.png"]))]}
    review = json.loads((root / "docs/reports/w16_quality_partial_review_v1.json").read_text(encoding="utf-8"))
    assert validate_partial_review(review, quality, review["quality_report_sha256"]) is None
    review["segments"][0]["status"] = "aprovado"
    with pytest.raises(ValueError, match="parcial"):
        validate_partial_review(review, quality, review["quality_report_sha256"])


def test_mask_integrity_requires_matching_time_and_reasons():
    data = skeleton(4)
    static, pair = data[1], data[2]
    masks = {"frame_index": data[3].copy(), "timestamp_ms": np.round(data[4]).astype(int),
             "reason_bits": np.zeros((4, 33), dtype=np.uint16), "valid_landmark": static.copy(), "valid_world_coordinates": static.copy(),
             "observed_pair": pair.copy(), "candidate_jump_xy": np.zeros_like(pair), "candidate_jump_z": np.zeros_like(pair),
             "valid_temporal_pair_xy": pair.copy(), "valid_temporal_pair": pair.copy()}
    arrays = {"frame_index": data[3], "timestamp_ms": masks["timestamp_ms"].copy()}
    validate_masks(arrays, masks)
    masks["reason_bits"][1, 0] = 32
    with pytest.raises(ValueError, match="motivos"): validate_masks(arrays, masks)
    masks["reason_bits"][1, 0] = 0
    masks["timestamp_ms"][0] += 1
    with pytest.raises(ValueError, match="timestamps"): validate_masks(arrays, masks)


def test_csv_distinguishes_missing_from_real_zero_and_metadata(tmp_path):
    data = skeleton(2)
    r = compute(data)
    n = 2
    table = {"participant_id": np.full(n, 5), "session": np.full(n, "w16"), "segment_id": np.full(n, "test"),
             "exercise": np.full(n, "squats"), "source_csv_record": np.full(n, 1), "frame_index": data[3],
             "timestamp_msec": data[4], "timestamp_ms": np.round(data[4]).astype(int), "values": r["values"], "valid": r["valid"]}
    path = tmp_path / "features.csv"
    write_table(path, table, FEATURE_NAMES)
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert rows[0]["hip_vertical_displacement_body"] == "NaN" and rows[0]["hip_vertical_displacement_body__valid"] == "0"
    assert rows[1]["hip_vertical_displacement_body"] == "0.0" and rows[1]["hip_vertical_displacement_body__valid"] == "1"
    assert rows[0]["participant_id"] == "5"
    with pytest.raises(FileExistsError): write_table(path, table, FEATURE_NAMES)


@pytest.mark.parametrize("output", ["data/raw/new", "docs/new", "data/processed/pose_quality/new", "../outside", "data/processed/features"])
def test_output_cannot_overwrite_input_directories(tmp_path, output):
    with pytest.raises(ValueError): run_features(tmp_path, "not-opened", "not-opened", "not-opened", "not-opened", output)


def test_existing_feature_output_is_preserved(tmp_path):
    output = tmp_path / "data/processed/features/existing"
    output.mkdir(parents=True)
    p = output / "keep.txt"
    p.write_text("preserve")
    with pytest.raises(ValueError, match="NOVA"):
        run_features(tmp_path, "not-opened", "not-opened", "not-opened", "not-opened", "data/processed/features/existing")
    assert p.read_text() == "preserve"
