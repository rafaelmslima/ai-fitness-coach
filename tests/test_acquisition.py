"""HTTP simulado: orçamento, Range, retomada, checksums e preservação sem internet."""

from email.message import Message
import hashlib
import io
import json
import zipfile

import numpy as np
import pytest

from src.data.acquisition import BudgetHTTP, acquire_npy_member, checked_target, download_interval, save_json, zip_catalog

URL = "https://s3.eu-west-2.amazonaws.com/vradu.uk/test.zip"


class Response(io.BytesIO):
    def __init__(self, body, status, headers, url=URL, short=False):
        super().__init__(body)
        self.status, self.url, self.headers, self.short, self.reads = status, url, Message(), short, 0
        for key, value in headers.items(): self.headers[key] = str(value)

    def read(self, count=-1):
        self.reads += 1
        if self.short:
            return super().read(min(3, count)) if self.reads == 1 else b""
        return super().read(count)


class Opener:
    def __init__(self, data, *, ignore_range=False, short_once=False):
        self.data, self.calls, self.ignore_range, self.short_once = data, [], ignore_range, short_once

    def open(self, request, timeout):
        self.calls.append(request)
        if request.method == "HEAD":
            return Response(b"", 200, {"content-length": len(self.data), "etag": '"test-version"'})
        byte_range = request.get_header("Range")
        if byte_range and not self.ignore_range:
            start, end = map(int, byte_range.removeprefix("bytes=").split("-"))
            short, self.short_once = self.short_once, False
            return Response(self.data[start:end+1], 206,
                            {"Content-Length": end-start+1, "Content-Range": f"bytes {start}-{end}/{len(self.data)}", "ETag": '"test-version"'}, short=short)
        return Response(self.data, 200, {"Content-Length": len(self.data)})


def test_small_metadata_counts_only_observed_bytes_and_persists_budget(tmp_path):
    client = BudgetHTTP(tmp_path, limit=1000, margin=100, opener=Opener(b"hello"))
    assert client.small_get(URL, 100) == b"hello"
    assert client.state["observed_body_bytes"] == client.state["charged_body_bytes"] == 5
    client.close()
    resumed = BudgetHTTP(tmp_path, limit=1000, margin=100, opener=Opener(b"hello"))
    assert resumed.state["observed_body_bytes"] == 5
    assert resumed.head(URL)["Content-Length"] == "5"


def test_budget_refuses_request_before_network_and_cannot_be_reset(tmp_path):
    opener = Opener(b"hello")
    client = BudgetHTTP(tmp_path, limit=100, margin=10, opener=opener)
    with pytest.raises(ValueError, match="Orçamento"):
        client.small_get(URL, 91)
    assert not opener.calls
    client.close()
    with pytest.raises(ValueError, match="orçamento"):
        BudgetHTTP(tmp_path, limit=200, margin=10)


def test_concurrent_requests_share_one_locked_budget(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    opener = Opener(b"abcde")
    client = BudgetHTTP(tmp_path, limit=1000, margin=100, opener=opener)
    with pytest.raises(OSError): BudgetHTTP(tmp_path, limit=1000, margin=100)
    with ThreadPoolExecutor(max_workers=3) as executor:
        results = list(executor.map(lambda _: client.small_get(URL, 5), range(10)))
    assert results == [b"abcde"] * 10
    assert client.state["observed_body_bytes"] == client.state["charged_body_bytes"] == 50
    ids = [r["id"] for r in client.state["requests"]]
    assert len(set(ids)) == len(ids) == 10
    persisted = json.loads((tmp_path / "budget.json").read_text())
    assert persisted["observed_body_bytes"] == 50


def test_full_response_to_range_is_rejected_without_reading_body(tmp_path):
    client = BudgetHTTP(tmp_path, limit=1000, margin=100, opener=Opener(b"a" * 200, ignore_range=True))
    with pytest.raises(ValueError, match="Range"):
        client.request(URL, start=0, end=9, total=200)
    assert client.state["observed_body_bytes"] == 0
    assert client.state["charged_body_bytes"] == 10  # conserva reserva após falha


def test_resumable_download_and_existing_file_not_downloaded_twice(tmp_path, monkeypatch):
    monkeypatch.setattr("src.data.acquisition.time.sleep", lambda _: None)
    payload = b"0123456789abcdefghij"
    opener = Opener(payload, short_once=True)
    client = BudgetHTTP(tmp_path / "ledger", limit=2000, margin=100, opener=opener)
    receipt = download_interval(client, tmp_path, URL, "data/raw/sample.bin", object_size=len(payload),
                                expected_md5=hashlib.md5(payload).hexdigest(), chunk_bytes=10, free_floor=0)
    target = tmp_path / "data/raw/sample.bin"
    assert target.read_bytes() == payload and receipt["md5_publisher_verified"]
    assert client.state["observed_body_bytes"] == len(payload)
    assert client.state["charged_body_bytes"] > len(payload)
    assert any(req.get_header("Range").startswith("bytes=3-") for req in opener.calls)
    count = len(opener.calls)
    reused = download_interval(client, tmp_path, URL, "data/raw/sample.bin", object_size=len(payload),
                               expected_md5=hashlib.md5(payload).hexdigest(), free_floor=0)
    assert reused["reused"] and len(opener.calls) == count
    target.write_bytes(b"preserve different content")
    with pytest.raises(ValueError, match="existente"):
        download_interval(client, tmp_path, URL, "data/raw/sample.bin", object_size=len(payload), free_floor=0)
    assert target.read_bytes() == b"preserve different content"


def test_checksum_failure_keeps_partial_and_never_accepts_target(tmp_path):
    client = BudgetHTTP(tmp_path / "ledger", limit=1000, margin=100, opener=Opener(b"abc"))
    with pytest.raises(ValueError, match="MD5"):
        download_interval(client, tmp_path, URL, "data/raw/f.bin", object_size=3, expected_md5="0"*32, free_floor=0)
    assert not (tmp_path / "data/raw/f.bin").exists()
    assert (tmp_path / "data/raw/f.bin.part").read_bytes() == b"abc"


@pytest.mark.parametrize("path", ["../outside", "docs/file", "data/processed/file"])
def test_download_target_stays_in_raw(tmp_path, path):
    with pytest.raises(ValueError): checked_target(tmp_path, path)


def test_insufficient_disk_space_prevents_get(tmp_path, monkeypatch):
    opener = Opener(b"abc")
    client = BudgetHTTP(tmp_path / "ledger", limit=1000, margin=100, opener=opener)
    from collections import namedtuple
    Usage = namedtuple("Usage", "free")
    monkeypatch.setattr("src.data.acquisition.shutil.disk_usage", lambda _: Usage(1))
    with pytest.raises(ValueError, match="Espaço"):
        download_interval(client, tmp_path, URL, "data/raw/f.bin", object_size=3, free_floor=100)
    assert not opener.calls


def test_transient_windows_checkpoint_lock_retries_without_losing_state(tmp_path, monkeypatch):
    import os
    real_replace = os.replace
    calls = []
    def locked_once(source, target):
        calls.append((source, target))
        if len(calls) == 1: raise PermissionError("simulated reader lock")
        real_replace(source, target)
    monkeypatch.setattr("src.data.acquisition.os.replace", locked_once)
    monkeypatch.setattr("src.data.acquisition.time.sleep", lambda _: None)
    path = tmp_path / "state.json"
    path.write_text('{"old": true}')
    save_json(path, {"new": True})
    assert json.loads(path.read_text()) == {"new": True} and len(calls) == 2
    assert not path.with_name("state.json.checkpoint").exists()


def test_permanent_checkpoint_lock_preserves_previous_and_pending_state(tmp_path, monkeypatch):
    def always_locked(source, target): raise PermissionError("simulated permanent lock")
    monkeypatch.setattr("src.data.acquisition.os.replace", always_locked)
    monkeypatch.setattr("src.data.acquisition.time.sleep", lambda _: None)
    path = tmp_path / "state.json"
    path.write_text('{"old": true}')
    with pytest.raises(PermissionError): save_json(path, {"new": True})
    assert json.loads(path.read_text()) == {"old": True}
    assert json.loads(path.with_name("state.json.checkpoint").read_text()) == {"new": True}


def test_real_small_zip_member_is_range_extracted_crc_checked_and_not_overwritten(tmp_path):
    npy = io.BytesIO()
    np.save(npy, np.arange(12, dtype=float).reshape(2, 2, 3))
    name = "mm-fit/w16/w16_pose_2d.npy"
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(name, npy.getvalue())
    client = BudgetHTTP(tmp_path / "ledger", limit=100000, margin=100, opener=Opener(zipped.getvalue()))
    catalog = zip_catalog(client, URL)
    receipt = acquire_npy_member(client, tmp_path, catalog, name, "data/raw/receipt/compressed.deflate")
    original = tmp_path / receipt["path"]
    assert original.read_bytes() == npy.getvalue()
    with original.open("rb") as f: np.testing.assert_array_equal(np.load(f, allow_pickle=False), np.arange(12).reshape(2,2,3))
    assert receipt["crc32_verified"]
    again = acquire_npy_member(client, tmp_path, catalog, name, "data/raw/receipt/compressed.deflate")
    assert receipt["sha256"] == again["sha256"]
