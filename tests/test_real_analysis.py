"""Integração local: uma extração, contador v2 e contrato público preservado."""
from types import SimpleNamespace
from dataclasses import asdict
import json

import numpy as np
import pytest

from src.pipeline.contract import AnalysisResult
from src.pipeline import real_analysis
from src.pipeline import analyze_video
from src.models.video_engine import VideoClassification


def fake_analysis():
    return VideoClassification(result=AnalysisResult(status="success", exercise="bicep_curls", message="real",
        duration_seconds=2., processed_frames=60, warnings=["[CLOSED_SET] três classes"]),
        arrays={"frame_features":np.ones((60,9)),"frame_features_valid":np.ones((60,9),bool),
            "timestamp_msec_raw":np.arange(60)*1000/30,"frame_index":np.arange(60),
            "mask_valid_temporal_pair_xy":np.ones((60,33),bool)})


def test_real_pipeline_reuses_one_extraction_and_v2_features(monkeypatch):
    analysis=fake_analysis();calls=[]
    def classify(path, *, temporal_mode):calls.append((path, temporal_mode));return analysis
    def counter(exercise,values,times,valid,**kwargs):
        assert exercise=="bicep_curls" and values is analysis.arrays["frame_features"]
        assert kwargs["temporal_valid"].shape==(60,9)
        return SimpleNamespace(status="ok", repetitions=3, motion_mode="alternating",
                               warnings=["[PRELIMINARY] contador"], diagnostics={}, per_arm={}, events=[])
    monkeypatch.setattr(real_analysis,"classify_video",classify)
    monkeypatch.setattr(real_analysis,"count_repetitions_v2",counter)
    details=real_analysis.analyze_video_detailed("a.mp4")
    result=details.result
    assert calls==[("a.mp4", "grid30")] and result.repetitions==3 and result.exercise=="bicep_curls"
    assert result.confidence is None and result.duration_seconds==2.
    assert not result.warnings
    assert any(w.startswith("[CURL_MODE]") and "alternada" in w for w in details.technical_warnings)
    assert "[PRELIMINARY] contador" in details.technical_warnings
    assert json.loads(json.dumps(asdict(result),allow_nan=False))["repetitions"]==3
    assert details.classification is analysis and details.counting.repetitions == 3
    assert details.timings_seconds.keys() == {"classification", "counting", "total"}
    assert all(seconds >= 0 for seconds in details.timings_seconds.values())


@pytest.mark.parametrize("code", ["UNSUPPORTED_FPS", "TIED_VOTES", "NO_STRICT_MAJORITY", "NO_ELIGIBLE_WINDOWS"])
def test_classification_error_never_forces_a_counter_or_demo(monkeypatch, code):
    failed=AnalysisResult(status="error",message=f"[{code}] Análise inconclusiva.")
    monkeypatch.setattr(real_analysis,"classify_video",lambda path, **kwargs:SimpleNamespace(result=failed, metadata={}))
    monkeypatch.setattr(real_analysis,"count_repetitions_v2",lambda *a,**k:pytest.fail("contador não deve executar"))
    observed = real_analysis.analyze_video_detailed("a.mp4")
    assert observed.classification.result is failed
    assert observed.result.message.startswith(f"[{code}]")
    assert observed.result.message != failed.message


def test_absence_of_pose_is_distinguished_from_insufficient_feature_coverage(monkeypatch):
    result = AnalysisResult(status="error", message="[NO_ELIGIBLE_WINDOWS] Inconclusivo.", processed_frames=60)
    classified = SimpleNamespace(result=result, metadata={"frames_with_pose": 0})
    monkeypatch.setattr(real_analysis, "classify_video", lambda path, **kwargs: classified)
    monkeypatch.setattr(real_analysis, "count_repetitions_v2", lambda *a, **k: pytest.fail("Contador chamado sem pose"))
    details = real_analysis.analyze_video_detailed("black.mp4")
    assert details.result.message.startswith("[INSUFFICIENT_POSE]")
    assert details.result.processed_frames == 60 and details.counting is None
    assert details.classification.result is result


def test_counting_inconclusive_keeps_class_and_never_invents_zero(monkeypatch):
    monkeypatch.setattr(real_analysis,"classify_video",lambda path, **kwargs:fake_analysis())
    monkeypatch.setattr(real_analysis,"count_repetitions_v2",lambda *a,**k:SimpleNamespace(status="inconclusive",repetitions=None,
        motion_mode="mixed", warnings=["[INCONCLUSIVE] qualidade insuficiente"], diagnostics={}, per_arm={}, events=[]))
    r=real_analysis.analyze_video_impl("a.mp4")
    assert r.status=="success" and r.exercise=="bicep_curls" and r.repetitions is None
    assert any(w.startswith("[TIP_COUNT_UNAVAILABLE]") for w in r.warnings)


def test_valid_observed_zero_is_preserved(monkeypatch):
    monkeypatch.setattr(real_analysis,"classify_video",lambda path, **kwargs:fake_analysis())
    monkeypatch.setattr(real_analysis,"count_repetitions_v2",lambda *a,**k:SimpleNamespace(status="ok",repetitions=0,
        motion_mode="no_complete_cycle", warnings=[], diagnostics={}, per_arm={}, events=[]))
    assert real_analysis.analyze_video_impl("a.mp4").repetitions==0


def test_public_service_reports_internal_errors_without_leaking_details(tmp_path, monkeypatch, caplog):
    path = tmp_path / "local.mp4"
    path.write_bytes(b"unchanged upload")

    def fail(video_path, *, temporal_mode):
        raise RuntimeError(f"private detail: {video_path}")

    monkeypatch.setattr(real_analysis, "analyze_video_impl", fail)
    result = analyze_video(str(path))
    assert result.status == "error" and result.message.startswith("[INTERNAL_ERROR]")
    assert result.exercise is result.repetitions is result.confidence is None
    assert str(path) not in result.message and result.warnings == []
    assert "private detail" in caplog.text
    assert path.read_bytes() == b"unchanged upload"
