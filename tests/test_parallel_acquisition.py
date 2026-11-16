"""Transportes pequenos controlados para Range paralelo; sem rede real."""

import hashlib
import json
import threading

import pytest

from src.data.parallel_acquisition import download_parallel


class Client:
    def __init__(self, payload):
        self.payload = payload
        self.requests = []
        self.lock = threading.Lock()
    def request(self, url, *, start, end, total, etag, sink):
        assert total == len(self.payload)
        with self.lock:
            self.requests.append((start, end))
        sink.write(self.payload[start:end + 1]); sink.flush()


def test_parallel_ranges_preserve_serial_prefix_and_verify_md5(tmp_path):
    payload = bytes(range(256)) * 8
    target = tmp_path / "data/raw/tiny.mp4"
    target.parent.mkdir(parents=True)
    part = target.with_name(target.name + ".part")
    part.write_bytes(payload[:333])
    identity = {"url": "https://zenodo.org/tiny", "object_size": len(payload), "range_start": 0,
                "length": len(payload), "etag": '"test"', "expected_md5": hashlib.md5(payload).hexdigest()}
    target.with_name(target.name + ".download.json").write_text(json.dumps({"identity": identity}))
    client = Client(payload)
    r = download_parallel(client, tmp_path, identity["url"], "data/raw/tiny.mp4", object_size=len(payload),
                          etag=identity["etag"], expected_md5=identity["expected_md5"], workers=3, chunk_bytes=211, free_floor=0)
    assert target.read_bytes() == payload and r["serial_prefix_bytes_preserved"] == 333
    received = [i for a, b in client.requests for i in range(a, b + 1)]
    assert sorted(received) == list(range(333, len(payload))) and len(received) == len(set(received))
    assert r["sha256"] == hashlib.sha256(payload).hexdigest()
    assert all(e["complete"] for e in json.loads(target.with_name(target.name + ".parallel.json").read_text())["ranges"])


def test_bad_checksum_never_publishes_an_original(tmp_path):
    client = Client(b"abcdef")
    with pytest.raises(ValueError, match="MD5"):
        download_parallel(client, tmp_path, "https://zenodo.org/tiny", "data/raw/tiny.mp4", object_size=6,
                          etag=None, expected_md5="0" * 32, workers=2, chunk_bytes=3, free_floor=0)
    assert not (tmp_path / "data/raw/tiny.mp4").exists()
    assert (tmp_path / "data/raw/tiny.mp4.part").exists()
