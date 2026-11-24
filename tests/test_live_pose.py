"""Contrato, temporização e comparação offline de RA-13."""

from copy import deepcopy
import json

import numpy as np
import pytest

pytest.importorskip("jsonschema", reason="Instale requirements-api-dev.txt para os testes do protocolo.")
from jsonschema import Draft202012Validator

from scripts.live_pose_parity import write_new_json
from src.live_pose import (
    DEFAULT_FIXTURE, SCHEMA, _derive, compare_records, development_fixture, frozen_predictor, prefix_check, read_json,
    validate_record,
)
from src.models.inference import make_schema

HASH = "a" * 64
POSE_HASH = "b" * 64
POINTS = {11: (.34, .30), 12: (.58, .31), 13: (.30, .38), 14: (.60, .38),
          15: (.27, .44), 16: (.64, .46), 23: (.37, .50), 24: (.55, .50),
          25: (.36, .63), 26: (.57, .65), 27: (.35, .75), 28: (.59, .77)}


@pytest.fixture
def record():
    samples = []
    for i in range(60):
        dy = .025 * np.sin(i * .4)
        landmarks = [[x, y + dy, .01, .95, .95] for x, y in (POINTS.get(j, (.5, .5)) for j in range(33))]
        samples.append({"frame_index": i, "timestamp_ms": i * 1000 / 30, "state": "pose", "landmarks": landmarks,
                        "rgb_sha256": "c" * 64})
    return {"header": {"protocol": "live-pose/1", "source_sha256": HASH, "width": 1280, "height": 720,
                       "pose_model_sha256": POSE_HASH, "runtime": {"kind": "python", "sdk_version": "1.2.3", "delegate": "CPU"}},
            "samples": samples}


class CheckedClassifier:
    def predict(self, X, *, feature_names):
        assert X.ndim == 2 and X.shape[1] == 36 and np.isfinite(X).all()
        assert feature_names == [c["name"] for c in make_schema()["columns"]]
        return np.repeat("squats", len(X))


def pair(record, candidate):
    fixture = {"video_sha256": HASH, "source_frames": [10, 69]}
    return compare_records(record, candidate, fixture, CheckedClassifier(), pose_hash=POSE_HASH)


def test_schema_and_development_scope(tmp_path):
    Draft202012Validator.check_schema(read_json(SCHEMA))
    assert development_fixture()["participant"] == 3
    fixture = read_json(DEFAULT_FIXTURE)
    fixture["participant"], fixture["group"] = 4, "test"
    candidate = tmp_path / "reserved.json"
    write_new_json(candidate, fixture)
    with pytest.raises(ValueError, match="desenvolvimento"):
        development_fixture(candidate)


@pytest.mark.parametrize(("field", "value"), [("frame_index", True), ("timestamp_ms", 30_000), ("state", "rest"),
                                                ("landmarks", [[0] * 5] * 32), ("rgb_sha256", "c" * 64 + "\n")])
def test_schema_rejects_invalid_sample(record, field, value):
    record["samples"][0][field] = value
    with pytest.raises(ValueError, match="Esquema"):
        validate_record(record)


def test_unknown_protocol_and_forbidden_extra_field(record):
    record["header"]["protocol"] = "live-pose/2"
    with pytest.raises(ValueError, match="Esquema"):
        validate_record(record)
    record["header"]["protocol"] = "live-pose/1"
    record["samples"][0]["participant"] = "should-stay-out"
    with pytest.raises(ValueError, match="Esquema"):
        validate_record(record)


@pytest.mark.parametrize("bad", [float("inf"), float("nan"), 1e100])
def test_bad_landmark_numbers_rejected(record, bad):
    record["samples"][0]["landmarks"][11][0] = bad
    with pytest.raises(ValueError, match="NONFINITE_LANDMARK"):
        validate_record(record)


@pytest.mark.parametrize(("field", "value", "reason"), [("frame_index", 1, "FRAME_ORDER"), ("frame_index", 0, "FRAME_ORDER"),
                         ("timestamp_ms", 1000 / 30, "TIMESTAMP_ORDER"), ("timestamp_ms", 10., "TIMESTAMP_ORDER")])
def test_duplicate_or_regressing_sample_keeps_arrival_order(record, field, value, reason):
    record["samples"][2][field] = value
    with pytest.raises(ValueError, match=reason):
        validate_record(record)


def test_vfr_loss_and_no_pose_are_distinct(record):
    no_pose = record["samples"][5]
    no_pose.update(state="no_pose", landmarks=None)
    arrays, timing = validate_record(record)
    assert timing["no_pose_frames"] == 1 and timing["eligible"]
    masks, features, _, _ = _derive(arrays, 1280, 720)
    assert not masks["valid_temporal_pair_xy"][5:7].any()
    assert np.isnan(features["values"][5]).all()
    assert np.isnan(features["values"][6, -2:]).all()
    lost = record["samples"][20]
    lost.update(state="frame_lost")
    with pytest.raises(ValueError, match="Esquema"):
        validate_record(record)
    lost.update(landmarks=None)
    del lost["rgb_sha256"]
    _, timing = validate_record(record)
    assert timing["reasons"] == ["FRAME_GAP"]
    assert timing["marked_lost_frames"] == 1
    del record["samples"][20]
    record["samples"][5]["timestamp_ms"] += 2
    _, timing = validate_record(record)
    assert timing["reasons"] == ["FRAME_GAP", "UNSUPPORTED_CADENCE"]
    assert timing["omitted_frames"] == 1


def test_strict_json_and_exclusive_output(tmp_path):
    file = tmp_path / "data.json"
    file.write_text('{"points":[NaN]}', encoding="utf8")
    with pytest.raises(ValueError, match="NaN"):
        read_json(file)
    with pytest.raises(FileExistsError):
        write_new_json(file, {})
    file.write_text('{"samples":[],"samples":null}', encoding="utf8")
    with pytest.raises(ValueError, match="duplicada"):
        read_json(file)


def test_self_control_replays_complete_identical_windows(record):
    assert json.loads(json.dumps(record)) == record
    report = pair(record, deepcopy(record))
    assert json.loads(json.dumps(report, allow_nan=False)) == report
    assert report["kind"] == "python_control" and report["pair_passes"]
    assert report["common_eligible"] == 2 and report["prediction_agreement"] == 1.
    assert report["reference_prefix"]["changed"] == []
    assert all(column["mae"] == 0 for column in report["window_features"].values())


def test_web_absent_presence_reduces_coverage_instead_of_fabricating(record):
    candidate = deepcopy(record)
    candidate["header"]["runtime"].update(kind="web", sdk_version="test-fixture")
    for sample in candidate["samples"]:
        for point in sample["landmarks"]:
            point[4] = None
    report = pair(record, candidate)
    assert report["kind"] == "web_candidate" and report["detection_agreement"] == 1.
    assert report["common_eligible"] == 0 and report["prediction_agreement"] is None
    assert not report["pair_passes"]
    assert report["joints"]["11"]["scores"]["presence"]["reference_missing_in_candidate"] == 60
    assert report["frame_features"]["left_knee_angle_deg"]["candidate_coverage"] == 0.


@pytest.mark.parametrize(("mutate", "match"), [("rgb_sha256", "RGB"), ("timestamp_ms", "timestamps")])
def test_pair_rejects_unproved_frame_identity(record, mutate, match):
    candidate = deepcopy(record)
    candidate["samples"][3][mutate] = "d" * 64 if mutate == "rgb_sha256" else 100.25
    with pytest.raises(ValueError, match=match):
        pair(record, candidate)


def test_prefix_exposes_future_dependence_in_current_xy_mask(record):
    arrays, _ = validate_record(record)
    arrays = {key: np.concatenate([value, value], axis=0) for key, value in arrays.items()}
    arrays["frame_index"] = np.arange(120)
    arrays["timestamp_msec_raw"] = arrays["frame_index"] * 1000 / 30
    arrays["timestamp_ms"] = np.rint(arrays["timestamp_msec_raw"]).astype(np.int64)
    base = arrays["landmarks"][0, :, 1].copy()
    jumps = np.r_[np.zeros(10), .11, np.zeros(19), np.resize([0, .04, -.15, .12, -.07, .15, 0, -.11], 90)]
    arrays["landmarks"][:, :, 1] = base + jumps[:, None]
    _, _, full, _ = _derive(arrays, 1000, 1000)
    result = prefix_check(arrays, 1000, 1000, full)
    assert result["windows"] == 4
    first = next(change for change in result["changed"] if change["frame_end"] == 29)
    assert first["coverage_changed"] and first["values_changed"]


def test_diagnostic_status_keeps_machine_code_separate():
    definition = read_json(SCHEMA)["$defs"]["status"]
    validator = Draft202012Validator(definition)
    assert validator.is_valid({"code": "INSUFFICIENT_OBSERVABILITY", "frame_index": 29})
    assert not validator.is_valid({"code": "rest"})
    assert not validator.is_valid({"code": "FRAME_GAP", "landmarks": []})


def test_frozen_bundle_hash_rejected_before_joblib(tmp_path, monkeypatch):
    from src import live_pose

    (tmp_path / "artifact_receipt.json").write_text("{}", encoding="utf8")
    monkeypatch.setattr(live_pose, "load_classifier", lambda path: pytest.fail("Joblib não deve ser chamado."))
    with pytest.raises(ValueError, match="SHA-256 congelado"):
        frozen_predictor(tmp_path)



def test_contexts_report_restart_boundary_without_calling_it_future_dependence(record):
    from src.live_pose_causality import analyze_contexts

    class SchemaClassifier(CheckedClassifier):
        schema = make_schema()

    arrays, _ = validate_record(record)
    report = analyze_contexts(arrays, 1280, 720, SchemaClassifier())
    prefix, closed_30, closed_60 = (report["modes"][mode] for mode in ("growing_prefix", "closed_30", "closed_60"))
    assert prefix["windows_with_feature_changes"] == closed_60["windows_with_feature_changes"] == 0
    assert closed_30["windows_with_static_mask_change"] == 0
    assert closed_30["details"][1]["landmark_mask_disagreements"]["valid_temporal_pair_xy"] == 33
    assert closed_30["details"][1]["valid_count_changes"]["hip_vertical_velocity_body_per_s"] == {"offline": 30, "limited": 29}
    assert closed_30["details"][1]["context_anchor"]["reference_frame"] == 30
    assert closed_30["windows_with_prediction_change"] == 0
    assert json.loads(json.dumps(report, allow_nan=False))["offline_anchor"]["reference_landmarks"] == [11, 12, 23, 24]


def test_contexts_separate_feature_variation_from_an_eligibility_change(record):
    from src.live_pose_causality import analyze_contexts

    class SchemaClassifier(CheckedClassifier):
        schema = make_schema()

    for sample in record["samples"][30:36]:
        sample.update(state="no_pose", landmarks=None)
    arrays, _ = validate_record(record)
    report = analyze_contexts(arrays, 1280, 720, SchemaClassifier())
    second = report["modes"]["closed_30"]["details"][1]
    # Both contexts need two adjacent valid samples before the first speed.
    assert second["valid_count_changes"] == {}
    assert "incomplete_features" in second["reasons"]["offline"]
    assert not second["eligible_changed"] and not second["prediction_changed"]
