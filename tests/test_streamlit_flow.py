"""Tela integrada: upload, modo real explícito e demonstração separada."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit", reason="Instale requirements-frontend.txt para verificar o protótipo.")
from streamlit.testing.v1 import AppTest

from src.pipeline.contract import AnalysisResult

ROOT=Path(__file__).resolve().parents[1]


def test_initial_frontend_has_upload_and_analysis_disabled_without_video():
    app=AppTest.from_file(ROOT/"app/main.py").run()
    assert not app.exception
    assert len(app.file_uploader)==1 and app.button[0].disabled
    assert not app.checkbox[0].value


def test_frontend_real_mode_calls_public_facade_and_cleans_temporary(monkeypatch):
    import src.pipeline
    paths=[]
    def backend(path):
        paths.append(Path(path));assert Path(path).read_bytes()==b"unit upload"
        return AnalysisResult(status="success",exercise="squats",repetitions=2,confidence=None,
            message="Integração unitária",warnings=["[PRELIMINARY] teste"])
    monkeypatch.setattr(src.pipeline,"analyze_video",backend)
    app=AppTest.from_file(ROOT/"app/main.py").run()
    app.file_uploader[0].set_value(("video.mp4",b"unit upload","video/mp4")).run()
    assert not app.button[0].disabled
    app.button[0].click().run()
    assert not app.exception and len(paths)==1
    assert not paths[0].exists()
    assert app.session_state["analysis_result"].repetitions==2
    assert any("Indisponível" in element.value for element in app.markdown)
    assert app.button[0].disabled


def test_frontend_demo_remains_opt_in_and_labelled():
    app=AppTest.from_file(ROOT/"app/main.py").run()
    app.checkbox[0].set_value(True).run()
    app.file_uploader[0].set_value(("demo.mp4",b"preview only","video/mp4")).run()
    app.button[0].click().run()
    assert not app.exception
    result=app.session_state["analysis_result"]
    assert "DEMONSTRAÇÃO" in result.message and result.repetitions==5


def test_converted_preview_is_cached_and_analysis_receives_original(monkeypatch):
    import streamlit as st
    import app.video_preview
    import src.pipeline

    st.cache_data.clear()
    original = b"original mp4 upload"
    preview_calls, displayed, analyzed = [], [], []

    def prepare(data):
        preview_calls.append(data)
        return b"compatible webm", "video/webm", True

    def backend(path):
        analyzed.append(Path(path).read_bytes())
        return AnalysisResult(status="success", exercise="squats", repetitions=2,
                              confidence=None, message="Análise do original")

    monkeypatch.setattr(app.video_preview, "prepare_video_preview", prepare)
    monkeypatch.setattr(st, "video", lambda data, **kwargs: displayed.append((data, kwargs["format"])))
    monkeypatch.setattr(src.pipeline, "analyze_video", backend)
    app = AppTest.from_file(ROOT / "app/main.py").run()
    app.file_uploader[0].set_value(("video.mp4", original, "video/mp4")).run()
    app.button[0].click().run()

    assert not app.exception
    assert preview_calls == [original]
    assert displayed and all(item == (b"compatible webm", "video/webm") for item in displayed)
    assert analyzed == [original]
    assert any("sem áudio" in item.value for item in app.caption)
    st.cache_data.clear()


def test_preview_failure_is_visible_and_does_not_disable_analysis(monkeypatch):
    import streamlit as st
    import app.video_preview

    st.cache_data.clear()
    def fail(data):
        raise ValueError("codec inválido")
    monkeypatch.setattr(app.video_preview, "prepare_video_preview", fail)
    app = AppTest.from_file(ROOT / "app/main.py").run()
    app.file_uploader[0].set_value(("video.mp4", b"failed preview", "video/mp4")).run()
    assert not app.exception and not app.button[0].disabled
    assert any("Não foi possível preparar a prévia" in item.value for item in app.warning)
    st.cache_data.clear()
