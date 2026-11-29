"""Prévia compatível com navegador, separada do MP4 utilizado na análise."""

from pathlib import Path
from tempfile import TemporaryDirectory

from app.video_upload import validate_video_upload


def prepare_video_preview(data: bytes) -> tuple[bytes, str, bool]:
    """Retorne mídia, MIME e indicação de conversão; nunca altere o upload.

    H.264 permanece no MP4 original, incluindo seu áudio. Outros codecs são
    convertidos para VP8/WebM pelo conversor já utilizado nas revisões locais.
    Essa cópia de exibição não contém áudio e nunca alimenta a inferência.
    Os imports opcionais preservam o uso isolado da demonstração do frontend.
    """
    validate_video_upload("upload.mp4", len(data))
    import cv2
    from src.reporting.review_media import transcode_preview

    with TemporaryDirectory(prefix="fitness-preview-") as directory:
        source = Path(directory) / "original.mp4"
        source.write_bytes(data)
        capture = cv2.VideoCapture(str(source))
        try:
            if not capture.isOpened():
                raise ValueError("Não foi possível decodificar o vídeo para a prévia.")
            code = int(capture.get(cv2.CAP_PROP_FOURCC))
            codec = "".join(chr((code >> (8 * i)) & 255) for i in range(4)).lower()
        finally:
            capture.release()
        if codec in {"h264", "avc1"}:
            return data, "video/mp4", False
        target = Path(directory) / "preview.webm"
        try:
            transcode_preview(source, target, Path(directory) / "poster.jpg")
        except cv2.error as error:
            raise ValueError("Não foi possível converter a prévia para WebM.") from error
        return target.read_bytes(), "video/webm", True
