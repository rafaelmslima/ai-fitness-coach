"""Dicas públicas selecionadas por evidências e controles de celular pré-F."""

from dataclasses import asdict
import json
import logging
from pathlib import Path

import numpy as np
import pytest

from src.api import analysis_logging
from src.counting.counter_v2 import AdaptiveConfig, RefinedCountResult
from src.models.video_engine import VideoClassification
from src.pipeline.contract import AnalysisResult
from src.pipeline.real_analysis import AnalysisDiagnostics
from src.pipeline.user_messages import friendly_error, friendly_warnings


PHONE_FIXTURE = Path(__file__).parent / "fixtures" / "v2_phone_diagnostics.json"


def sample(exercise="squats", *, repetitions=2):
    return VideoClassification(AnalysisResult(
        status="success", message="Interno", exercise=exercise,
        duration_seconds=6.0, processed_frames=180,
    )), RefinedCountResult(
        exercise=exercise, status="ok", repetitions=repetitions,
        observed_complete_cycles=2, events=[], warnings=[],
        config=asdict(AdaptiveConfig()), diagnostics={"summary": {"baseline_seen": True}},
    )


def codes(warnings):
    assert len(warnings) <= 3
    assert all(warning.startswith(("[TIP_", "[INFO_")) for warning in warnings)
    assert not any(term in warning.partition("]")[2].casefold() for warning in warnings
                   for term in ("fps", "janelas", "votos", "máscaras", "quantis", "preliminar", "interpolação"))
    return [warning.partition("]")[0][1:] for warning in warnings]


@pytest.mark.parametrize(("index", "expected_count", "expected_code"), [
    (0, None, "TIP_CURL_SIDE_VIEW"), (1, 3, "TIP_UNPAIRED_CURL"), (2, 4, None),
])
def test_phone_diagnostics(index, expected_count, expected_code):
    record = json.loads(PHONE_FIXTURE.read_text(encoding="utf-8"))["cases"][index]
    classification = VideoClassification(AnalysisResult(**record["classification_result"]),
        metadata=record["metadata"], windows=record["windows"], votes=record["votes"])
    data = record["count"]
    data["diagnostics"]["activation"] = np.asarray(data["diagnostics"]["activation"])
    count = RefinedCountResult(**data, observed_complete_cycles=len(data["events"]))
    messages = friendly_warnings(classification, count, short_curl_forearm=record["short_curl_forearm"])
    tokens = codes(messages)
    assert count.repetitions == expected_count
    if expected_code:
        assert expected_code in tokens
    elif expected_count is not None:
        assert "TIP_COUNT_UNAVAILABLE" not in tokens and "TIP_UNPAIRED_CURL" not in tokens
    if count.repetitions is None:
        assert tokens[:2] == ["TIP_CURL_SIDE_VIEW", "TIP_COUNT_UNAVAILABLE"]
    if expected_code == "TIP_UNPAIRED_CURL":
        assert any("braço esquerdo, perto de 6 s" in message for message in messages)


def test_success_without_observed_limitations_has_no_tips():
    classification, count = sample()
    assert not friendly_warnings(classification, count)


@pytest.mark.parametrize(("exercise", "phrase"), [
    ("squats", "descida"), ("bicep_curls", "flexionar"), ("jumping_jacks", "Abra e feche"),
])
def test_range_tip_needs_short_range_and_unmatched_extreme(exercise, phrase):
    classification, count = sample(exercise)
    count.diagnostics["summary"].update(
        inconclusive_reasons=["insufficient_excursion_or_partial_observation"],
        adaptive_ranges=[{"dynamic_range_sufficient": False}],
    )
    assert not friendly_warnings(classification, count)
    count.diagnostics["summary"]["extrema_candidates"] = [{"kind": "target_valley", "frame_index": 20}]
    warnings = friendly_warnings(classification, count)
    assert codes(warnings) == ["TIP_RANGE_OF_MOTION"] and phrase in warnings[0]
    count.events.append({"start_frame": 10, "end_frame": 35})
    assert not friendly_warnings(classification, count)


def test_visibility_and_different_exercise_are_distinct_from_inactivity():
    classification, count = sample()
    classification.windows = [{"eligible": False, "reasons": ["low_motion_candidate_not_confirmed_pause"]}] * 2
    assert not friendly_warnings(classification, count)
    classification.windows.append({"eligible": False, "reasons": ["insufficient_motion_observability"]})
    classification.metadata["frames_with_pose"] = 150
    classification.votes = {"squats": 2, "jumping_jacks": 1}
    assert codes(friendly_warnings(classification, count)) == ["TIP_VISIBILITY", "TIP_ONE_EXERCISE"]


@pytest.mark.parametrize(("initial_activity", "end_state"), [(0.6, "returning"), (0.2, "baseline")])
def test_boundary_tip_needs_observed_incomplete_motion(initial_activity, end_state):
    classification, count = sample()
    classification.result.warnings.append("[PARTIAL_TAIL] Janelas")
    assert not friendly_warnings(classification, count)
    count.diagnostics.update(activation=np.asarray([initial_activity, .5]), state=["unarmed", end_state])
    assert codes(friendly_warnings(classification, count)) == ["TIP_VIDEO_BOUNDARIES"]


def test_priority_caps_three_tips_without_hiding_unavailable_count():
    classification, count = sample("bicep_curls", repetitions=None)
    classification.metadata["frames_with_pose"] = 100
    classification.votes = {"squats": 1, "bicep_curls": 2}
    assert codes(friendly_warnings(classification, count, short_curl_forearm=True)) == [
        "TIP_CURL_SIDE_VIEW", "TIP_COUNT_UNAVAILABLE", "TIP_VISIBILITY"
    ]


def test_error_uses_friendly_text_without_losing_code():
    grid = friendly_error("[UNSUPPORTED_FPS] measured fps=12.3")
    strict = friendly_error("[UNSUPPORTED_FPS] measured fps=24", temporal_mode="strict")
    assert grid.startswith("[UNSUPPORTED_FPS] Este vídeo tem poucas imagens")
    assert strict.startswith("[UNSUPPORTED_FPS] Este vídeo não é compatível")
    assert friendly_error("[INSUFFICIENT_POSE] Worker error").endswith("corpo inteiro visível e boa luz.")
    assert friendly_error("[TIED_VOTES] Votes").endswith("de frente ou de lado.")


def test_jsonl_rotation_keeps_one_backup_and_preserves_record(tmp_path, monkeypatch):
    classification, count = sample()
    count.diagnostics["summary"]["inconclusive_reasons"] = []
    details = AnalysisDiagnostics(classification.result, classification, count, {"total": .4},
                                  technical_warnings=["[PARTIAL_TAIL]"])
    path = tmp_path / "logs" / "analyses.jsonl"
    monkeypatch.setattr(analysis_logging, "LOG_PATH", path)
    logger = logging.getLogger(__name__)
    analysis_logging.record_analysis(details, logger=logger)
    first = path.read_bytes()
    monkeypatch.setattr(analysis_logging, "MAX_LOG_BYTES", len(first) + 1)
    analysis_logging.record_analysis(details, logger=logger)
    assert path.with_suffix(".jsonl.1").read_bytes() == first
    line, = path.read_text(encoding="utf-8").splitlines()
    assert json.loads(line)["technical_warnings"] == ["[PARTIAL_TAIL]"]
