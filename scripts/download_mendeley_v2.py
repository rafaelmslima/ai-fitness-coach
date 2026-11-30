"""Baixa e verifica somente o layout por pessoa do Mendeley v2."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import struct
from tempfile import NamedTemporaryFile
from urllib.parse import urlparse
import zipfile
import zlib

DOI = "10.17632/kgbb3yn47p.2"
ZIP_API = "https://data.mendeley.com/public-api/zip/kgbb3yn47p/download/2"
USER_AGENT = {"User-Agent": "research-downloader/1.0"}
LAYOUT = "Dataset Subject-wise"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def publish(path, content):
    """Publica um arquivo completo e preserva qualquer destino já existente."""
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def publish_json(path, content):
    publish(path, (json.dumps(content, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def checked_path(root, relative):
    parts = PurePosixPath(relative).parts
    if not parts or any(part in ("/", "..") or ":" in part or "\\" in part for part in parts):
        raise ValueError(f"Caminho inválido no catálogo: {relative!r}")
    path = root.joinpath(*parts)
    if path.resolve() != path:
        raise ValueError(f"Caminho redirecionado: {path}")
    return path


def fresh_url():
    import requests

    response = requests.get(ZIP_API, allow_redirects=False, headers=USER_AGENT, timeout=60)
    location = response.headers.get("Location", "")
    parsed = urlparse(location)
    if not response.is_redirect or parsed.scheme != "https" or not parsed.hostname or parsed.username:
        raise ValueError(f"Redirecionamento HTTPS inválido do Mendeley (HTTP {response.status_code}).")
    return location


class Archive(io.RawIOBase):
    def __init__(self):
        self.url = fresh_url()
        self.position = 0
        _, self.size = self.fetch(0, 0)

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self.position = (0, self.position, self.size)[whence] + offset
        return self.position

    def fetch(self, start, end):
        import requests

        for attempt in range(4):
            try:
                response = requests.get(self.url, headers={"Range": f"bytes={start}-{end}"},
                                        timeout=120, stream=True)
                with response:
                    if response.status_code == 403:
                        self.url = fresh_url()
                        continue
                    head, _, total = response.headers.get("Content-Range", "").partition("/")
                    if response.status_code != 206 or head != f"bytes {start}-{end}" or not total.isdigit():
                        raise ValueError(f"Intervalo divergente no ZIP (HTTP {response.status_code}).")
                    content = response.content
                    if len(content) != end - start + 1:
                        raise ValueError("Intervalo incompleto no ZIP.")
                    return content, int(total)
            except requests.RequestException:
                if attempt == 3:
                    break
        raise RuntimeError("Falha de conexão no servidor do ZIP do Mendeley.")

    def read(self, count=-1):
        left = self.size - self.position
        count = left if count < 0 else min(count, left)
        if count <= 0:
            return b""
        content, size = self.fetch(self.position, self.position + count - 1)
        if size != self.size:
            raise ValueError("O tamanho do ZIP mudou durante a leitura.")
        self.position += count
        return content


def entries(archive):
    selected = []
    with zipfile.ZipFile(archive) as zipped:
        for info in zipped.infolist():
            parts = PurePosixPath(info.filename).parts
            if info.is_dir() or len(parts) < 2:
                continue
            relative = "/".join(parts[1:])
            if relative == "README.md" or (parts[1] == LAYOUT and relative.lower().endswith(".mp4")):
                selected.append((relative, info))
    if len({name.casefold() for name, _ in selected}) != len(selected) or len(selected) <= 1:
        raise ValueError("O catálogo do layout por pessoa está vazio ou contém colisões.")
    return sorted(selected)


def catalog_row(relative, info):
    return {"path": relative, "zip_member": info.filename, "size_bytes": info.file_size,
            "crc32": f"{info.CRC:08x}"}


def verified(root, row):
    if not root.is_dir():
        return None
    target = checked_path(root, row["path"])
    receipt = checked_path(root, row["path"] + ".download.json")
    if not target.is_file() or not receipt.is_file():
        return None
    data = json.loads(receipt.read_bytes())
    stamp = datetime.fromisoformat(data.get("downloaded_at_utc", ""))
    if (data.get("url") != ZIP_API or data.get("doi") != DOI or stamp.utcoffset() is None
            or data.get("crc32_verified") is not True
            or any(data.get(field) != row[field] for field in ("zip_member", "size_bytes", "crc32"))
            or target.stat().st_size != row["size_bytes"] or digest(target) != data.get("sha256")):
        raise ValueError(f"Recibo ou conteúdo divergente: {row['path']}")
    return data


def download(archive, root, relative, info):
    row = catalog_row(relative, info)
    if verified(root, row):
        return
    target = checked_path(root, relative)
    receipt = checked_path(root, relative + ".download.json")
    if target.exists() or receipt.exists():
        raise ValueError(f"Par incompleto preservado: {relative}")
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise ValueError(f"Método de compressão inesperado: {relative}")
    offset = info.header_offset
    header, _ = archive.fetch(offset, offset + 29)
    if header[:4] != b"PK\x03\x04":
        raise ValueError(f"Cabeçalho ZIP inválido: {relative}")
    name_size, extra_size = struct.unpack("<HH", header[26:30])
    start = offset + 30 + name_size + extra_size
    compressed, _ = archive.fetch(start, start + info.compress_size - 1)
    data = compressed if info.compress_type == zipfile.ZIP_STORED else zlib.decompress(compressed, -15)
    if len(data) != info.file_size or (zlib.crc32(data) & 0xFFFFFFFF) != info.CRC:
        raise ValueError(f"CRC ou tamanho divergente: {relative}")
    target.parent.mkdir(parents=True, exist_ok=True)
    publish(target, data)
    publish_json(receipt, {
        "url": ZIP_API, **{k: v for k, v in row.items() if k != "path"},
        "sha256": hashlib.sha256(data).hexdigest(), "crc32_verified": True,
        "doi": DOI, "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
    })


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--catalog-only", action="store_true")
    args = parser.parse_args()
    root = args.destination.resolve()
    archive = Archive()
    members = entries(archive)
    catalog = {"doi": DOI, "url": ZIP_API, "archive_bytes": archive.size,
               "files": [catalog_row(name, info) for name, info in members]}
    args.catalog.parent.mkdir(parents=True, exist_ok=True)
    if args.catalog.exists():
        if json.loads(args.catalog.read_bytes()) != catalog:
            raise ValueError("O catálogo remoto difere do catálogo congelado.")
    else:
        publish_json(args.catalog, catalog)
    print(f"{len(members)-1} vídeos no catálogo de {archive.size} bytes", flush=True)
    if args.catalog_only:
        return
    members.sort(key=lambda item: (
        item[0] != "README.md",
        PurePosixPath(item[0]).parts[2:3] not in (("squat",), ("bicep_curl",)),
        item[0],
    ))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for done, _ in enumerate(pool.map(lambda item: download(archive, root, *item), members), 1):
            if done % 100 == 0 or done == len(members):
                print(f"{done}/{len(members)} verificados", flush=True)


if __name__ == "__main__":
    main()
