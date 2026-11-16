"""Validação superficial do upload e ciclo de vida do vídeo temporário."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import PureWindowsPath
from tempfile import NamedTemporaryFile, TemporaryDirectory

MAX_UPLOAD_MIB = 50
MAX_UPLOAD_BYTES = MAX_UPLOAD_MIB * 1024**2


def validate_video_upload(filename: str, size_bytes: int) -> None:
    """Confira extensão e tamanho; a decodificação fica para o backend."""
    if PureWindowsPath(filename).suffix.lower() != ".mp4":
        raise ValueError("Selecione um arquivo com extensão .mp4.")
    if size_bytes <= 0:
        raise ValueError("O arquivo está vazio. Selecione outro vídeo MP4.")
    if size_bytes > MAX_UPLOAD_BYTES:
        raise ValueError(f"O vídeo excede {MAX_UPLOAD_MIB} MiB. Selecione um MP4 menor.")


@contextmanager
def temporary_video(filename: str, data: bytes) -> Iterator[str]:
    """Disponibilize um caminho local para uma chamada síncrona."""
    validate_video_upload(filename, len(data))
    with TemporaryDirectory(prefix="fitness-video-") as directory:
        # No Windows, o consumidor só pode reabrir o MP4 após fechar este handle.
        with NamedTemporaryFile(dir=directory, suffix=".mp4", delete=False) as video:
            video.write(data)
            video_path = video.name
        yield video_path
