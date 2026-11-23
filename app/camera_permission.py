"""Streamlit app: Carrega o protótipo do MediaPipe Pose Landmarker Web."""

from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components

# Configuração da página do Streamlit
st.set_page_config(
    page_title="Streamlit + MediaPipe Pose",
    layout="wide"
)

st.title("Protótipo — MediaPipe Pose Landmarker Web no Streamlit")
st.caption("A IA e o rastreamento rodam 100% no navegador do usuário. Nenhum vídeo é persistido no servidor.")

# Caminho para o arquivo HTML local
html_path = Path(__file__).parent / "camera_permission.html"

if html_path.exists():
    html_content = html_path.read_text(encoding="utf-8")
    # Renderiza o componente HTML/JS com altura ajustada e permissão de câmera ativada
    components.html(html_content, height=680, scrolling=False)
else:
    st.error("O arquivo `index.html` não foi encontrado na mesma pasta do `app.py`.")
