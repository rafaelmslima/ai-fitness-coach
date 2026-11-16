"""Entrada executável de preparação; a interface de produto pertence a EM-01 a EM-05."""

from pathlib import Path
import sys

import streamlit as st

# Permite importar a fachada src.pipeline ao executar streamlit run app/main.py.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

st.title("AI Fitness Coach")
st.info("Workspace preparado para desenvolvimento. Interface: Emersom (EM-01 a EM-05).")
st.warning("O classificador e o pipeline de análise ainda estão em desenvolvimento.")
st.caption("Entrada provisória: upload, processamento e resultados serão implementados nos tickets.")
