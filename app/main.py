"""Interface local do AI Fitness Coach."""

import logging
from pathlib import Path
import sys

import streamlit as st

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
# O comando `streamlit run app/main.py` inclui app/ no caminho de importação.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.video_upload import MAX_UPLOAD_MIB, temporary_video, validate_video_upload
from app.video_preview import prepare_video_preview
from src.pipeline import AnalysisResult, analyze_video
from src.pipeline.demo import analyze_video_demo

SCENARIOS = {
    "success": "Sucesso",
    "error": "Vídeo inválido",
    "low_quality": "Baixa qualidade",
}
EXERCISES = {
    "squats": "Agachamento",
    "bicep_curls": "Rosca bíceps",
    "jumping_jacks": "Polichinelo",
}


@st.cache_data(show_spinner=False, max_entries=3)
def cached_video_preview(data: bytes) -> tuple[bytes, str, bool]:
    return prepare_video_preview(data)


def show_result(result: AnalysisResult, *, demo_mode: bool) -> None:
    heading = "Resultado da demonstração" if demo_mode else "Resultado da análise"
    st.subheader(heading, anchor=False)
    if result.status == "error":
        st.error(result.message)
    else:
        st.success(result.message)
        st.markdown(f"**Exercício** · {EXERCISES[result.exercise]}")
        repetitions = "Indisponível" if result.repetitions is None else str(result.repetitions)
        confidence = "Indisponível" if result.confidence is None else f"{result.confidence:.0%}"
        st.markdown(f"**Repetições** · {repetitions}")
        st.markdown(f"**Confiança da classificação** · {confidence}")

    for warning in result.warnings:
        st.warning(warning)


st.set_page_config(page_title="AI Fitness Coach", layout="wide")
st.html(APP_DIR / "home.html")

with st.container(key="video_upload", gap="small"):
    st.header("Análise do vídeo", anchor=False)
    demo_mode = st.checkbox("Usar demonstração")
    if demo_mode:
        st.info("**DEMONSTRAÇÃO** · Os resultados são simulados. O vídeo serve para prévia.")

    upload = st.file_uploader(
        f"Selecione um vídeo MP4 de até {MAX_UPLOAD_MIB} MiB",
        type=["mp4"],
        max_upload_size=MAX_UPLOAD_MIB,
        key="exercise_video",
    )
    video = None
    if upload is not None:
        data = upload.getvalue()
        try:
            validate_video_upload(upload.name, len(data))
        except ValueError as error:
            st.error(str(error))
        else:
            video = data
            try:
                with st.spinner("Preparando a prévia do vídeo…"):
                    preview, mime, converted = cached_video_preview(video)
            except (ImportError, OSError, ValueError) as error:
                logging.getLogger(__name__).warning("Prévia indisponível: %s", error)
                st.warning("Não foi possível preparar a prévia. A análise do arquivo original continua disponível.")
            else:
                st.video(preview, format=mime, width=640)
                if converted:
                    st.caption("Prévia compatível com o navegador, sem áudio. A análise utiliza o MP4 original.")

    scenario = None
    if demo_mode:
        scenario = st.radio(
            "Cenário da demonstração",
            options=list(SCENARIOS),
            format_func=SCENARIOS.__getitem__,
            horizontal=True,
        )
    selection = (upload.file_id, demo_mode, scenario) if video is not None else None
    state = st.session_state
    if state.get("analysis_selection") != selection:
        state.analysis_selection = selection
        state.pop("analysis_result", None)
    result = state.get("analysis_result")

    action = st.empty()
    pressed = action.button(
        "Analisar", key=f"analyze-{selection}", type="primary",
        disabled=selection is None or result is not None,
    )
    if pressed and selection is not None and result is None:
        action.button("Analisar", key="analyze-busy", type="primary", disabled=True)
        progress = "Executando a demonstração…" if demo_mode else "Analisando o vídeo…"
        with st.spinner(progress):
            try:
                with temporary_video(upload.name, video) as video_path:
                    if scenario is not None:
                        result = analyze_video_demo(video_path, scenario=scenario)
                    else:
                        result = analyze_video(video_path)
            except Exception:
                logging.getLogger(__name__).exception("Falha ao executar a análise")
                result = AnalysisResult(
                    status="error",
                    message="Não foi possível concluir a análise. Selecione o vídeo novamente para tentar de novo.",
                )
        state.analysis_result = result
        st.rerun()

    if result is not None:
        show_result(result, demo_mode=demo_mode)

st.html(APP_DIR / "recording_guide.html")
