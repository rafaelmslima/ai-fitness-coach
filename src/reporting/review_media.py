"""Prévias VP8/WebM e HTML local; nunca altera rótulos ou aprova segmentos."""

from html import escape
import math
import os
from pathlib import Path
from urllib.parse import quote

import cv2


def browser_writer(path, fps, size):
    path = Path(path)
    if path.exists():
        raise FileExistsError(path)
    if path.suffix.lower() != ".webm" or not math.isfinite(fps) or fps <= 0:
        raise ValueError("A prévia exige WebM e FPS positivo finito.")
    if len(size) != 2 or any(v <= 0 or v % 2 for v in size):
        raise ValueError("Dimensões da prévia devem ser positivas e pares.")
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"VP80"), fps, size)
    if not writer.isOpened():
        writer.release()
        raise ValueError("Codificador VP8/WebM indisponível no OpenCV local.")
    return writer


def inspect_preview(path):
    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise ValueError(f"Não foi possível decodificar a prévia: {path}")
        code = int(capture.get(cv2.CAP_PROP_FOURCC))
        result = {"codec": "".join(chr((code >> (8 * i)) & 255) for i in range(4)),
                  "fps": capture.get(cv2.CAP_PROP_FPS),
                  "width": int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)),
                  "height": int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)), "frames_decoded": 0}
        while capture.read()[0]:
            result["frames_decoded"] += 1
        return result
    finally:
        capture.release()


def transcode_preview(source, target, poster):
    """Converte somente o clipe derivado, sem recortar ou mudar sua cadência."""
    source, target, poster = Path(source), Path(target), Path(poster)
    if target.exists() or poster.exists():
        raise FileExistsError("A prévia/poster já existe; não será sobrescrita.")
    capture = cv2.VideoCapture(str(source))
    writer = None
    count = 0
    try:
        if not capture.isOpened():
            raise ValueError(f"Clipe fonte ilegível: {source}")
        fps = capture.get(cv2.CAP_PROP_FPS)
        size = (int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        writer = browser_writer(target, fps, size)
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if count == 0:
                ok, encoded = cv2.imencode(".jpg", frame)
                if not ok:
                    raise ValueError("Falha ao gerar poster da prévia.")
                with poster.open("xb") as stream:
                    stream.write(encoded.tobytes())
            writer.write(frame)
            count += 1
    finally:
        if writer is not None:
            writer.release()
        capture.release()
    metadata = inspect_preview(target)
    if (count == 0 or metadata["frames_decoded"] != count or metadata["codec"] != "VP80"
            or (metadata["width"], metadata["height"]) != size
            or not math.isclose(metadata["fps"], fps, rel_tol=1e-4)):
        raise ValueError("A prévia WebM falhou na verificação de codec/frames/dimensões/FPS.")
    return metadata


def render_review_index(states, root, output):
    def link(path):
        return escape(quote(Path(os.path.relpath(Path(root) / path, output)).as_posix(), safe="/."), quote=True)

    parts = ["<!doctype html><html lang='pt-BR'><meta charset='utf-8'>",
             "<meta name='viewport' content='width=device-width, initial-scale=1'>",
             "<title>MM-Fit — fila de revisão</title>",
             "<style>body{font:16px system-ui;max-width:1050px;margin:32px auto;padding:20px}"
             "video{display:block;width:640px;max-width:100%;height:auto;background:#222}"
             ".note{background:#fff2cc;padding:16px}.links{margin-top:8px;margin-bottom:28px}</style>",
             "<h1>Etapa 4.1 — revisão de novos dados</h1>",
             "<p class='note'>Todos os novos trechos estão PENDENTES. O rótulo do CSV é hipótese de localização. "
             "Confira movimento, enquadramento e fronteiras; não há offset/escala calibrados. "
             "Nenhum trecho novo foi incluído no dataset aprovado.</p>",
             "<p>Prévias WebM/VP8. Clique em reproduzir. Se o player falhar, use o link “Abrir clipe”. "
             "A imagem parada é apenas o primeiro quadro, não uma aprovação do trecho.</p>"]
    for state in states:
        parts.append(f"<h2>{escape(state['session'])} — participante {state.get('participant_id', '?')}</h2>")
        if state.get("report_path"):
            parts.append(f"<p><a href='{link(state['report_path'])}'>Fronteiras e séries: relatório completo</a></p>")
        for clip in state.get("priority_clips", []):
            if Path(clip["path"]).suffix.lower() != ".webm":
                raise ValueError("O player HTML exige prévias WebM/VP8.")
            poster = f" poster='{link(clip['poster_path'])}'" if clip.get("poster_path") else ""
            parts.append(f"<p>{escape(clip['segment_id'])} — hipótese CSV: "
                         f"{escape(clip['exercise_hypothesis_from_csv'])}; frames "
                         f"{clip['frames']['start']}–{clip['frames']['end']}; PENDENTE.</p>"
                         f"<video controls playsinline preload='metadata'{poster}>"
                         f"<source src='{link(clip['path'])}' type='video/webm; codecs=&quot;vp8&quot;'>"
                         "Seu navegador não conseguiu abrir a prévia.</video>"
                         f"<p class='links'><a href='{link(clip['path'])}'>Abrir clipe</a> · "
                         f"<a href='{link(clip['path'])}' download>Salvar clipe</a></p>")
    return "\n".join(parts) + "</html>\n"
