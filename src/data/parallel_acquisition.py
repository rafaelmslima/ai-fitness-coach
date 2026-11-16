"""Retomada de MP4 por intervalos paralelos, usando o mesmo contador HTTP."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import shutil
import threading
import time
from urllib.error import URLError

from src.data.acquisition import checked_target, digest, save_json, utcnow


def download_parallel(client, root, url, relative_target, *, object_size, etag, expected_md5,
                      workers=3, chunk_bytes=64 * 1024 * 1024, free_floor=8_000_000_000):
    """Prealoca apenas o .part; tamanho não indica progresso. Só publica após MD5."""
    if type(workers) is not int or workers < 1 or type(chunk_bytes) is not int or chunk_bytes <= 0:
        raise ValueError("Paralelismo/tamanho de intervalo inválidos.")
    target = checked_target(root, relative_target)
    identity = {"url": url, "object_size": object_size, "range_start": 0, "length": object_size,
                "etag": etag, "expected_md5": expected_md5}
    if target.exists():
        if target.stat().st_size != object_size or digest(target, "md5") != expected_md5:
            raise ValueError("Original existente diverge; não sobrescrever.")
        return {"path": target.relative_to(Path(root).resolve()).as_posix(), "size_bytes": object_size,
                "md5": expected_md5, "sha256": digest(target), "reused": True, "url": url}
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    state_path = target.with_name(target.name + ".download.json")
    journal_path = target.with_name(target.name + ".parallel.json")
    if journal_path.exists():
        journal = json.loads(journal_path.read_text(encoding="utf-8"))
        if journal["identity"] != identity or not part.exists() or part.stat().st_size != object_size:
            raise ValueError("Estado paralelo não corresponde ao arquivo parcial.")
    else:
        if part.exists():
            if not state_path.exists() or json.loads(state_path.read_text(encoding="utf-8"))["identity"] != identity:
                raise ValueError("Parcial sem origem compatível; não continuar.")
            prefix = part.stat().st_size
        else:
            prefix = 0
        if not 0 <= prefix <= object_size or shutil.disk_usage(root).free < object_size - prefix + free_floor:
            raise ValueError("Parcial/espaço livre inválido.")
        journal = {"identity": identity, "created_at_utc": utcnow(), "serial_prefix_bytes_preserved": prefix,
                   "preallocated_bytes": object_size, "note": "Use committed range bytes, not file length, for progress.",
                   "ranges": [{"start": start, "end": min(start + chunk_bytes, object_size) - 1,
                               "written_bytes": 0, "complete": False}
                              for start in range(prefix, object_size, chunk_bytes)]}
        save_json(journal_path, journal, exclusive=True)
        with part.open("r+b" if part.exists() else "xb") as stream:
            stream.truncate(object_size)
    lock = threading.RLock()

    def one(entry):
        if entry["complete"]:
            return
        for attempt in range(4):
            try:
                position = entry["start"] + entry["written_bytes"]
                if position > entry["end"]:
                    entry["complete"] = True
                    break
                with part.open("r+b", buffering=0) as stream:
                    stream.seek(position)
                    class Sink:
                        def write(self, block):
                            if stream.tell() + len(block) > entry["end"] + 1:
                                raise ValueError("Bloco ultrapassa o Range reservado.")
                            written = stream.write(block)
                            if written != len(block):
                                raise OSError("Gravação parcial no disco.")
                        def flush(self):
                            stream.flush()
                            with lock:
                                entry["written_bytes"] = stream.tell() - entry["start"]
                                save_json(journal_path, journal)
                    sink = Sink()
                    try:
                        client.request(url, start=position, end=entry["end"], total=object_size, etag=etag, sink=sink)
                    finally:
                        sink.flush()
                with lock:
                    entry["complete"] = entry["written_bytes"] == entry["end"] - entry["start"] + 1
                    save_json(journal_path, journal)
                return
            except (OSError, URLError) as error:
                with lock:
                    entry.setdefault("errors", []).append({"at_utc": utcnow(), "error": f"{type(error).__name__}: {error}"})
                    save_json(journal_path, journal)
                if attempt == 3:
                    raise
                time.sleep(min(2 ** attempt, 8))
        with lock:
            save_json(journal_path, journal)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, entry) for entry in journal["ranges"]]
        for future in as_completed(futures):
            future.result()
    if not all(e["complete"] for e in journal["ranges"]):
        raise ValueError("Ranges incompletos; preservar arquivo e estado.")
    if digest(part, "md5") != expected_md5:
        raise ValueError("MD5 divergente; parcial preservado, sem publicação.")
    sha = digest(part)
    if target.exists():
        raise FileExistsError(target)
    part.rename(target)
    receipt = {"path": target.relative_to(Path(root).resolve()).as_posix(), "url": url,
               "size_bytes": object_size, "md5": expected_md5, "expected_md5": expected_md5,
               "sha256": sha, "md5_publisher_verified": True, "etag": etag,
               "completed_at_utc": utcnow(), "reused": False, "transfer_mode": "parallel_ranges",
               "serial_prefix_bytes_preserved": journal["serial_prefix_bytes_preserved"], "workers": workers}
    save_json(state_path, {"identity": identity, "status": "verified_complete", "receipt": receipt})
    return receipt
