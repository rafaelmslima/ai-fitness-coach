"""Validação de transporte e vídeo, independente de MediaPipe e do classificador."""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
import math
from pathlib import Path, PureWindowsPath
from statistics import median
from tempfile import TemporaryDirectory

import cv2
from anyio import CancelScope
from python_multipart.multipart import parse_options_header
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect, Request

CHUNK_BYTES = 64 * 1024
MULTIPART_OVERHEAD_BYTES = CHUNK_BYTES
MP4_BRANDS = {
    b"isom", b"iso2", b"iso3", b"iso4", b"iso5", b"iso6", b"iso7", b"iso8", b"iso9",
    b"mp41", b"mp42", b"avc1", b"M4V ", b"MSNV", b"dash", b"cmfc", b"cmfs",
}


class UploadError(Exception):
    def __init__(self, http_status: int, code: str, message: str):
        super().__init__(f"[{code}] {message}")
        self.http_status = http_status


def oversized() -> UploadError:
    return UploadError(413, "FILE_TOO_LARGE", "O upload excede o limite de bytes.")


def invalid_request() -> UploadError:
    return UploadError(422, "INVALID_REQUEST", "Envie um único arquivo no campo multipart file.")


@asynccontextmanager
async def uploaded_file(request: Request, max_bytes: int) -> AsyncIterator[UploadFile]:
    media_type, params = parse_options_header(request.headers.get("content-type"))
    if media_type != b"multipart/form-data":
        raise UploadError(415, "UNSUPPORTED_FORMAT", "Use multipart/form-data para enviar o MP4.")
    if not 1 <= len(params.get(b"boundary", b"")) <= 70:
        raise invalid_request()

    request_limit = max_bytes + MULTIPART_OVERHEAD_BYTES
    declared = request.headers.get("content-length")
    if declared is not None:
        if not declared.isascii() or not declared.isdecimal():
            raise invalid_request()
        try:
            declared_size = int(declared)
        except ValueError:
            raise invalid_request() from None
        if declared_size > request_limit:
            raise oversized()

    async def bounded_stream() -> AsyncIterator[bytes]:
        received = 0
        async for chunk in request.stream():
            received += len(chunk)
            if received > request_limit:
                raise oversized()
            yield chunk

    try:
        form = await MultiPartParser(
            request.headers, bounded_stream(), max_files=1, max_fields=0,
        ).parse()
    except (MultiPartException, ClientDisconnect):
        raise invalid_request() from None

    try:
        file = form.get("file")
        if len(form) != 1 or not isinstance(file, UploadFile):
            raise invalid_request()
        yield file
    finally:
        with CancelScope(shield=True):
            await form.close()


@contextmanager
def temporary_mp4(upload: UploadFile, max_bytes: int) -> Iterator[Path]:
    name = upload.filename or ""
    if (
        not name or len(name) > 255 or name != PureWindowsPath(name).name
        or ":" in name or any(ord(char) < 32 or ord(char) == 127 for char in name)
        or PureWindowsPath(name).suffix.lower() != ".mp4"
    ):
        raise UploadError(415, "UNSUPPORTED_FORMAT", "Selecione um arquivo MP4 com nome válido.")
    content_type, _ = parse_options_header(upload.content_type)
    if content_type not in {b"", b"video/mp4", b"application/octet-stream"}:
        raise UploadError(415, "UNSUPPORTED_FORMAT", "O tipo de arquivo informado não é MP4.")
    if upload.size is not None and upload.size > max_bytes:
        raise oversized()

    with TemporaryDirectory(prefix="fitness-api-") as directory:
        path = Path(directory) / "video.mp4"
        written = 0
        with path.open("xb") as target:
            while chunk := upload.file.read(CHUNK_BYTES):
                written += len(chunk)
                if written > max_bytes:
                    raise oversized()
                target.write(chunk)
        if written == 0:
            raise UploadError(400, "EMPTY_UPLOAD", "O arquivo enviado está vazio.")
        yield path


def check_mp4_container(path: Path) -> None:
    with path.open("rb") as stream:
        header = stream.read(8)
        size = int.from_bytes(header[:4], "big")
        if header[4:] == b"ftyp" and 16 <= size <= CHUNK_BYTES and size % 4 == 0:
            brands = stream.read(size - 8)
            if len(brands) != size - 8:
                raise UploadError(422, "INVALID_VIDEO", "O cabeçalho do MP4 está truncado.")
            if brands[:4] != b"qt  " and (
                brands[:4] in MP4_BRANDS
                or any(brands[index:index + 4] in MP4_BRANDS for index in range(8, len(brands), 4))
            ):
                return
    raise UploadError(415, "UNSUPPORTED_FORMAT", "O conteúdo não identifica um contêiner MP4 suportado.")


def check_video(path: Path, max_seconds: int, *, measured: bool = False) -> None:
    check_mp4_container(path)
    invalid = UploadError(422, "INVALID_VIDEO", "O MP4 não pôde ser decodificado por completo com duração verificável.")
    unreliable = UploadError(422, "UNRELIABLE_TIMESTAMPS", "PTS ausente, negativo, repetido ou regressivo.") if measured else invalid
    too_long = UploadError(422, "VIDEO_TOO_LONG", f"O vídeo deve ter até {max_seconds} segundos.")
    try:
        capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
        try:
            if not capture.isOpened():
                raise invalid
            fps = capture.get(cv2.CAP_PROP_FPS)
            expected = capture.get(cv2.CAP_PROP_FRAME_COUNT)
            if not measured:
                if not expected.is_integer() or expected < 1 or not math.isfinite(fps) or fps <= 0:
                    raise invalid
                if expected / fps > max_seconds:
                    raise too_long

            count = 0
            first = previous = None
            intervals = []
            # grab decodifica sem materializar uma matriz BGR para cada imagem.
            while capture.grab():
                count += 1
                timestamp = capture.get(cv2.CAP_PROP_POS_MSEC)
                if not measured and count > expected:
                    raise invalid
                if not math.isfinite(timestamp) or timestamp < 0:
                    raise unreliable
                if previous is not None and timestamp <= previous:
                    raise unreliable
                if first is None:
                    first = timestamp
                if measured and previous is not None:
                    intervals.append(timestamp - previous)
                tail = 0 if measured else 1 / fps
                if (timestamp - first) / 1000 + tail > max_seconds + 1e-9:
                    raise too_long
                previous = timestamp
            if not count or (not measured and count != expected):
                raise invalid
            if intervals and (previous - first + median(intervals)) / 1000 > max_seconds + 1e-9:
                raise too_long
        finally:
            capture.release()
    except cv2.error:
        raise invalid from None
