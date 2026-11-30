"""Renderiza o protótipo EN-01 sem publicar arquivos de entrada locais."""

from base64 import b64encode
from pathlib import Path

import streamlit as st

APP_DIR = Path(__file__).resolve().parent


def camera_permission_html():
    html = (APP_DIR / "camera_permission.html").read_text(encoding="utf-8")
    module = (APP_DIR / "camera_session.mjs").read_text(encoding="utf-8")
    protocol = (APP_DIR / "camera_protocol.mjs").read_bytes()
    inline_protocol = "data:text/javascript;base64," + b64encode(protocol).decode("ascii")
    module = module.replace('"./camera_protocol.mjs"', f'"{inline_protocol}"')
    return html.replace(
        '<script type="module" src="./camera_session.mjs"></script>',
        f'<script type="module">\n{module}\n</script>',
    )


def main():
    st.set_page_config(page_title="EN-01 — Câmera e pose", layout="wide")
    st.title("Protótipo isolado — câmera e landmarks")
    st.caption("O navegador processa os frames e salva as exportações localmente.")
    st.iframe(camera_permission_html(), height=800, alt="Controles de câmera e ensaio offline EN-01")


if __name__ == "__main__":
    main()
