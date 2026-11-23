"""Testes isolados do protótipo de permissão de câmera."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit", reason="Instale requirements-frontend.txt para verificar o protótipo.")
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_camera_permission_app_renders_without_touching_react():
    app = AppTest.from_file(ROOT / "app" / "camera_permission.py").run()

    assert not app.exception
    assert app.title[0].value == "Protótipo isolado — câmera e landmarks"
    assert "st.components.v1.html" not in (ROOT / "app" / "camera_permission.py").read_text(encoding="utf-8")


def test_camera_permission_html_has_start_stop_and_cleanup_guards():
    source = (ROOT / "app" / "camera_permission.py").read_text(encoding="utf-8")

    assert "st.iframe(camera_permission_html(), height=720)" in source
    assert "navigator.mediaDevices.getUserMedia" in source
    assert 'videoConstraints.facingMode = { ideal: "environment" }' in source
    assert 'PoseLandmarker.createFromOptions' in source
    assert 'detectForVideo' in source
    assert 'pose-diagnostic-' in source
    assert 'noVideoPersisted: true' in source
    assert 'frameCount' in source
    assert 'track.stop();' in source
    assert 'beforeunload' in source
    assert 'visibilitychange' in source
    assert 'orientationchange' in source
    assert "Nenhum vídeo ou frame é enviado ao servidor" in source
