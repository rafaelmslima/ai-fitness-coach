"""Invariantes do contrato público e isolamento da demonstração."""

from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys

import pytest

from src.pipeline import AnalysisResult, analyze_video
from src.pipeline.demo import analyze_video_demo


@pytest.mark.parametrize('scenario', ['success', 'error', 'low_quality'])
def test_demo_serializes_without_inventing_confidence_or_reading_video(scenario):
    result = analyze_video_demo('arquivo-inexistente.mp4', scenario=scenario)
    payload = asdict(result)
    assert set(payload) == {'status', 'exercise', 'repetitions', 'confidence', 'warnings',
                            'message', 'duration_seconds', 'processed_frames'}
    assert result.confidence is result.duration_seconds is result.processed_frames is None
    assert 'DEMONSTRAÇÃO' in result.message
    assert any('DEMONSTRAÇÃO' in warning for warning in result.warnings)
    assert json.loads(json.dumps(payload, allow_nan=False)) == payload


def test_low_quality_can_have_class_without_count_and_error_has_no_prediction():
    low = analyze_video_demo('x.mp4', scenario='low_quality')
    error = analyze_video_demo('x.mp4', scenario='error')
    assert low.exercise == 'jumping_jacks' and low.repetitions is None
    assert error.status == 'error' and error.exercise is error.repetitions is None


def test_demo_does_not_share_warnings_between_calls():
    first = analyze_video_demo('x.mp4')
    first.warnings.append('mudança local')
    assert 'mudança local' not in analyze_video_demo('x.mp4').warnings


def test_real_entrypoint_does_not_fall_back_to_demo_or_change_input(tmp_path):
    video = tmp_path / 'original.mp4'
    video.write_bytes(b'not a real video')
    result = analyze_video(str(video))
    assert result.status == 'error' and '[BACKEND_NOT_READY]' in result.message
    assert result.exercise is result.repetitions is result.confidence is None
    assert result.warnings == [] and video.read_bytes() == b'not a real video'


def test_programming_errors_and_expected_empty_path_are_distinct():
    with pytest.raises(TypeError):
        analyze_video(None)
    with pytest.raises(ValueError):
        analyze_video_demo('x.mp4', scenario='unknown')
    assert '[INVALID_PATH]' in analyze_video('  ').message


@pytest.mark.parametrize('update', [
    {'status': 'pending'}, {'exercise': 'unknown'}, {'message': ''},
    {'repetitions': -1}, {'repetitions': True}, {'repetitions': 1.0},
    {'processed_frames': -1}, {'processed_frames': False},
    {'confidence': float('nan')}, {'confidence': float('inf')},
    {'confidence': -.1}, {'confidence': 1.1}, {'confidence': True},
    {'duration_seconds': float('nan')}, {'duration_seconds': -1.0},
    {'warnings': 'aviso'}, {'warnings': [None]}, {'warnings': ['']},
    {'exercise': None}, {'status': 'error'},
])
def test_contract_rejects_ambiguous_or_non_json_results(update):
    values = dict(status='success', exercise='squats', message='Exemplo de contrato')
    with pytest.raises(ValueError):
        AnalysisResult(**(values | update))


def test_zero_is_distinct_from_unknown_and_metrics_are_optional():
    result = AnalysisResult(status='success', exercise='bicep_curls', message='Exemplo',
                            repetitions=0, confidence=0.0, duration_seconds=0.0, processed_frames=0)
    assert asdict(result)['repetitions'] == 0


def test_public_import_and_demo_work_without_third_party_packages():
    root = Path(__file__).resolve().parents[1]
    code = ('import sys; from src.pipeline import analyze_video; '
            'from src.pipeline.demo import analyze_video_demo; '
            'assert analyze_video("x.mp4").status == "error"; '
            'assert analyze_video_demo("x.mp4").confidence is None; '
            'assert not {"numpy", "cv2", "mediapipe", "sklearn", "streamlit"} & set(sys.modules)')
    subprocess.run([sys.executable, '-S', '-c', code], cwd=root, check=True, capture_output=True)
