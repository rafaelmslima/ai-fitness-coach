"""Aquisição HTTP limitada por orçamento persistente, retomável e sem sobrescrita de dados.

Contabiliza corpos HTTP efetivamente lidos. Reservas não concluídas ficam cobradas
conservadoramente após falha; margem separada cobre cabeçalhos/protocolo.
"""

from datetime import datetime, UTC
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import time
import threading
from functools import wraps
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, urljoin
from urllib.request import Request, build_opener, HTTPRedirectHandler
import zipfile
import zlib


def utcnow():
    return datetime.now(UTC).isoformat()


def digest(path, algorithm="sha256"):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def save_json(path, value, exclusive=False):
    path = Path(path)
    if exclusive:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
    else:
        temporary = path.with_name(path.name + ".checkpoint")
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        # Leitores/antivírus no Windows podem bloquear brevemente a substituição.
        # Mantém o checkpoint completo e o estado anterior até a troca ser possível.
        for attempt in range(8):
            try:
                os.replace(temporary, path)  # Apenas estado gerado pela ferramenta.
                break
            except PermissionError:
                if attempt == 7: raise
                time.sleep(min(.05 * 2 ** attempt, .8))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def synchronized(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return call


class BudgetHTTP:
    ALLOWED_HOSTS = {"zenodo.org", "s3.eu-west-2.amazonaws.com", "raw.githubusercontent.com"}

    def __init__(self, folder, limit=10_000_000_000, margin=100_000_000, opener=None):
        self.lock = threading.RLock()
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "budget.json"
        self.opener = opener  # Um opener novo por requisição real, sem handlers compartilhados.
        self._guard = (self.folder / "budget.lock").open("a+b")
        self._locked = False
        if self._guard.seek(0, 2) == 0:
            self._guard.write(b"0")
            self._guard.flush()
        self._guard.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(self._guard.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(self._guard.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        self._locked = True
        if self.path.exists():
            self.state = json.loads(self.path.read_text(encoding="utf-8"))
            if self.state["limit_bytes"] != limit or self.state["protocol_margin_bytes"] != margin:
                raise ValueError("Não alterar o orçamento durante a retomada.")
        else:
            self.state = {"schema_version": 1, "created_at_utc": utcnow(), "limit_bytes": limit,
                          "protocol_margin_bytes": margin, "charged_body_bytes": 0, "observed_body_bytes": 0,
                          "requests": [], "errors": []}
            self.checkpoint()

    def close(self):
        if getattr(self, "_guard", None) is not None:
            if getattr(self, "_locked", False):
                self._guard.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(self._guard.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self._guard.fileno(), fcntl.LOCK_UN)
            self._guard.close()
            self._guard = None

    def __del__(self):
        try: self.close()
        except Exception: pass

    @synchronized
    def checkpoint(self):
        save_json(self.path, self.state)

    @synchronized
    def reserve(self, url, amount, method, byte_range=None):
        if type(amount) is not int or amount < 0:
            raise ValueError("Reserva inválida.")
        if self.state["charged_body_bytes"] + amount + self.state["protocol_margin_bytes"] > self.state["limit_bytes"]:
            raise ValueError("Orçamento insuficiente; nenhum GET foi iniciado.")
        item = {"id": len(self.state["requests"]) + 1, "url": url, "method": method,
                "range": byte_range, "reserved_bytes": amount, "observed_bytes": 0,
                "started_at_utc": utcnow(), "status": "reserved"}
        self.state["charged_body_bytes"] += amount
        self.state["requests"].append(item)
        self.checkpoint()
        return item

    def _open(self, url, method, headers, item):
        for _ in range(5):
            parsed = urlparse(url)
            if parsed.scheme != "https" or parsed.hostname not in self.ALLOWED_HOSTS:
                raise ValueError("Destino fora das fontes oficiais permitidas.")
            try:
                opener = self.opener or build_opener(NoRedirect())
                return opener.open(Request(url, method=method, headers=headers), timeout=45)
            except HTTPError as error:
                if error.code not in (301, 302, 303, 307, 308):
                    error.close()
                    raise
                location = error.headers.get("Location")
                error.close()  # Não consumir corpos de redirecionamento fora da contabilidade.
                if not location:
                    raise ValueError("Redirecionamento sem destino.")
                url = urljoin(url, location)
                with self.lock:
                    item.setdefault("redirects", []).append(url)
        raise ValueError("Redirecionamentos excessivos.")

    def request(self, url, *, method="GET", max_bytes=0, start=None, end=None, total=None, etag=None, sink=None):
        if start is not None:
            if not all(type(v) is int for v in (start, end, total)) or not 0 <= start <= end < total:
                raise ValueError("Range inválido.")
            max_bytes = end - start + 1
        item = self.reserve(url, max_bytes, method, None if start is None else [start, end])
        headers = {"Accept-Encoding": "identity", "User-Agent": "AI-Fitness-Coach-academic-audit/4.1"}
        if start is not None: headers["Range"] = f"bytes={start}-{end}"
        if etag: headers["If-Match"] = etag
        data, since_checkpoint = bytearray(), 0
        try:
            with self._open(url, method, headers, item) as response:
                with self.lock:
                    item["http_status"] = response.status
                    item["response_headers"] = dict(response.headers)
                    for name in ("Content-Length", "ETag", "Last-Modified", "Accept-Ranges"):
                        if response.headers.get(name) is not None:
                            item["response_headers"][name] = response.headers.get(name)
                    item["final_url"] = response.url
                if method == "HEAD":
                    if response.status != 200: raise ValueError("HEAD inesperado.")
                elif start is not None:
                    expected = f"bytes {start}-{end}/{total}"
                    if response.status != 206 or response.headers.get("Content-Range") != expected:
                        raise ValueError("Servidor não respeitou Range; corpo integral recusado.")
                    if int(response.headers.get("Content-Length", -1)) != max_bytes:
                        raise ValueError("Content-Length do Range divergente.")
                    if etag and response.headers.get("ETag") not in (None, etag):
                        raise ValueError("ETag mudou durante a aquisição.")
                elif response.status != 200:
                    raise ValueError("Resposta de metadados inesperada.")
                if method != "HEAD":
                    if response.headers.get("Content-Encoding", "identity") != "identity":
                        raise ValueError("Não aceitar compressão HTTP implícita na contagem.")
                    length = int(response.headers.get("Content-Length", 0))
                    if length > max_bytes:
                        raise ValueError("Resposta excede o limite reservado.")
                    while item["observed_bytes"] < max_bytes:
                        block = response.read(min(256 * 1024, max_bytes - item["observed_bytes"]))
                        if not block: break
                        if sink is None: data.extend(block)
                        else: sink.write(block)
                        with self.lock:
                            item["observed_bytes"] += len(block)
                            self.state["observed_body_bytes"] += len(block)
                        since_checkpoint += len(block)
                        if since_checkpoint >= 8 * 1024 * 1024:
                            if sink is not None: sink.flush()
                            self.checkpoint()
                            since_checkpoint = 0
                    if start is not None and item["observed_bytes"] != max_bytes:
                        raise OSError("Resposta Range incompleta; os bytes recebidos foram preservados.")
                    if length and item["observed_bytes"] != length:
                        raise OSError("Resposta HTTP incompleta.")
                    if not length and start is None and item["observed_bytes"] == max_bytes:
                        raise ValueError("Metadado atingiu o teto sem tamanho publicado; recusar truncamento.")
            with self.lock:
                self.state["charged_body_bytes"] -= max_bytes - item["observed_bytes"]
                item["status"] = "complete"
                item["completed_at_utc"] = utcnow()
                self.checkpoint()
            return bytes(data), item
        except Exception as error:
            with self.lock:
                item["status"] = "failed_reserved_conservatively"
                item["error"] = f"{type(error).__name__}: {error}"
                self.state["errors"].append({"request_id": item["id"], "at_utc": utcnow(), "error": item["error"]})
                self.checkpoint()
            raise

    def head(self, url):
        _, item = self.request(url, method="HEAD")
        return item["response_headers"]

    def small_get(self, url, limit=2_000_000):
        data, _ = self.request(url, max_bytes=limit)
        return data


def checked_target(root, relative):
    root = Path(root).resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root / "data/raw") or target.is_symlink():
        raise ValueError("Aquisição deve ficar em data/raw dentro do projeto.")
    return target


def download_interval(client, root, url, relative_target, *, object_size, start=0, length=None, etag=None,
                      expected_md5=None, chunk_bytes=64 * 1024 * 1024, free_floor=8_000_000_000):
    """Retoma no tamanho atual do .part; valida checksum antes de promover o arquivo."""
    target = checked_target(root, relative_target)
    length = object_size - start if length is None else length
    if length <= 0 or not 0 <= start < object_size or start + length > object_size:
        raise ValueError("Intervalo de aquisição inválido.")
    if target.exists():
        if not target.is_file() or target.stat().st_size != length or (expected_md5 and digest(target, "md5") != expected_md5):
            raise ValueError("Arquivo existente diverge; preservar e investigar.")
        return {"path": target.relative_to(Path(root).resolve()).as_posix(), "size_bytes": length,
                "sha256": digest(target), "md5": digest(target, "md5"), "reused": True, "url": url}
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    state_path = target.with_name(target.name + ".download.json")
    identity = {"url": url, "object_size": object_size, "range_start": start, "length": length,
                "etag": etag, "expected_md5": expected_md5}
    if state_path.exists():
        old = json.loads(state_path.read_text(encoding="utf-8"))
        if old["identity"] != identity: raise ValueError("Estado parcial pertence a outra origem.")
    elif part.exists():
        raise ValueError("Parcial sem estado de origem; não anexar bytes.")
    state = {"identity": identity, "target": target.relative_to(Path(root).resolve()).as_posix(), "status": "downloading"}
    save_json(state_path, state)
    for attempt in range(4):
        offset = part.stat().st_size if part.exists() else 0
        if offset > length: raise ValueError("Parcial maior que o tamanho esperado.")
        try:
            while offset < length:
                if shutil.disk_usage(root).free < (length - offset) + free_floor:
                    raise ValueError("Espaço livre insuficiente para manter a reserva.")
                count = min(chunk_bytes, length - offset)
                with part.open("ab" if part.exists() else "xb") as sink:
                    client.request(url, max_bytes=count, start=start + offset, end=start + offset + count - 1,
                                   total=object_size, etag=etag, sink=sink)
                offset = part.stat().st_size
                state.update(bytes_local=offset, updated_at_utc=utcnow())
                save_json(state_path, state)
                print(f'{target.name}: {offset}/{length} bytes; network={client.state["observed_body_bytes"]}', flush=True)
            break
        except (OSError, URLError) as error:
            state.update(last_error=f"{type(error).__name__}: {error}", bytes_local=part.stat().st_size if part.exists() else 0)
            save_json(state_path, state)
            if attempt == 3: raise
            time.sleep(min(2 ** attempt, 8))
    if not part.exists() or part.stat().st_size != length:
        raise ValueError("Download não foi completado.")
    observed_md5, observed_sha = digest(part, "md5"), digest(part)
    if expected_md5 and observed_md5 != expected_md5:
        state.update(status="checksum_failed", observed_md5=observed_md5)
        save_json(state_path, state)
        raise ValueError("MD5 divergente; arquivo parcial preservado e não aceito.")
    # Paths resolvidos no workspace; Windows rename recusa um destino existente.
    if target.exists(): raise ValueError("Destino apareceu durante o download; não sobrescrever.")
    part.rename(target)
    receipt = {"path": target.relative_to(Path(root).resolve()).as_posix(), "url": url, "size_bytes": length,
               "md5": observed_md5, "sha256": observed_sha, "expected_md5": expected_md5,
               "md5_publisher_verified": expected_md5 is not None, "etag": etag, "completed_at_utc": utcnow(), "reused": False}
    state.update(status="verified_complete", receipt=receipt)
    save_json(state_path, state)
    return receipt


class RemoteZip(io.RawIOBase):
    def __init__(self, client, url, size, etag):
        self.client, self.url, self.size, self.etag, self.position = client, url, size, etag, 0

    def seek(self, offset, whence=0):
        position = offset + (self.position if whence == 1 else self.size if whence == 2 else 0)
        if not 0 <= position <= self.size: raise ValueError("Seek remoto inválido.")
        self.position = position
        return position

    def tell(self): return self.position
    def seekable(self): return True
    def readable(self): return True

    def read(self, count=-1):
        count = self.size - self.position if count < 0 else min(count, self.size - self.position)
        if count > 1024 * 1024: raise ValueError("Leitura de índice remota excessiva.")
        if count == 0: return b""
        data, _ = self.client.request(self.url, start=self.position, end=self.position + count - 1,
                                      total=self.size, etag=self.etag)
        self.position += len(data)
        return data


def zip_catalog(client, url):
    headers = client.head(url)
    size, etag = int(headers["Content-Length"]), headers.get("ETag")
    if not etag: raise ValueError("ZIP sem identificador de versão HTTP.")
    with zipfile.ZipFile(RemoteZip(client, url, size, etag)) as archive:
        entries = [{"name": e.filename, "size_bytes": e.file_size, "compressed_bytes": e.compress_size,
                    "crc32": f"{e.CRC:08x}", "compression": e.compress_type, "header_offset": e.header_offset,
                    "flag_bits": e.flag_bits} for e in archive.infolist()]
    return {"source_url": url, "source_size_bytes": size, "etag": etag, "headers": headers,
            "retrieved_at_utc": utcnow(), "entries": entries}


def acquire_npy_member(client, root, catalog, name, compressed_relative):
    entry = next(e for e in catalog["entries"] if e["name"] == name)
    if entry["compression"] not in (0, 8) or entry["flag_bits"] & 1 or entry["size_bytes"] > 100_000_000:
        raise ValueError("Membro NPY não suportado/maior que a inspeção autorizada.")
    start = entry["header_offset"]
    header, _ = client.request(catalog["source_url"], start=start, end=start + 29,
                               total=catalog["source_size_bytes"], etag=catalog["etag"])
    fields = struct.unpack("<4s5H3I2H", header)
    if fields[0] != b"PK\x03\x04": raise ValueError("Cabeçalho ZIP inválido.")
    name_len, extra_len = fields[-2:]
    remote_name, _ = client.request(catalog["source_url"], start=start + 30, end=start + 29 + name_len,
                                    total=catalog["source_size_bytes"], etag=catalog["etag"])
    if remote_name.decode("utf-8" if fields[2] & 2048 else "cp437") != name:
        raise ValueError("Nome do membro diverge do índice.")
    payload_start = start + 30 + name_len + extra_len
    compressed = download_interval(client, root, catalog["source_url"], compressed_relative,
                                   object_size=catalog["source_size_bytes"], start=payload_start,
                                   length=entry["compressed_bytes"], etag=catalog["etag"])
    target = checked_target(root, "data/raw/" + name)
    if target.exists():
        if target.stat().st_size != entry["size_bytes"]: raise ValueError("NPY existente divergente.")
        raw = target.read_bytes()
        if f"{zlib.crc32(raw) & 0xffffffff:08x}" != entry["crc32"]: raise ValueError("CRC do NPY existente diverge.")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(target.name + ".inflate.part")
        if temp.exists(): raise ValueError("Descompressão parcial existente; preservar e investigar.")
        inflater = zlib.decompressobj(-15) if entry["compression"] == 8 else None
        count, crc = 0, 0
        with (Path(root) / compressed["path"]).open("rb") as source, temp.open("xb") as sink:
            for block in iter(lambda: source.read(256 * 1024), b""):
                data = inflater.decompress(block, entry["size_bytes"] - count + 1) if inflater else block
                count += len(data)
                if count > entry["size_bytes"]: raise ValueError("Membro excedeu o tamanho declarado.")
                crc = zlib.crc32(data, crc)
                sink.write(data)
            if inflater and (not inflater.eof or inflater.unused_data): raise ValueError("Deflate incompleto/excedente.")
        if count != entry["size_bytes"] or f"{crc & 0xffffffff:08x}" != entry["crc32"]:
            raise ValueError("Tamanho/CRC NPY divergente; parcial preservado.")
        if target.exists(): raise ValueError("Destino NPY apareceu; não sobrescrever.")
        temp.rename(target)
    return {"path": target.relative_to(Path(root).resolve()).as_posix(), "size_bytes": target.stat().st_size,
            "sha256": digest(target), "crc32_verified": entry["crc32"], "zip_entry": entry,
            "source_url": catalog["source_url"], "etag": catalog["etag"], "compressed_receipt": compressed}
