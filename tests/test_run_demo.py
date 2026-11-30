"""Utilitários do modo demonstração e servir o React na mesma porta da API."""

import os
import pytest
from pathlib import Path
import sys

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_demo  # noqa: E402
from src.api.main import create_app  # noqa: E402
from src.api.settings import Settings  # noqa: E402


def test_pick_lan_ip_prefers_route_and_ignores_public_or_link_local():
    assert run_demo.pick_lan_ip("192.168.0.20", ["10.0.0.5"]) == "192.168.0.20"
    assert run_demo.pick_lan_ip("8.8.8.8", ["169.254.1.1", "172.20.0.1", "192.168.1.7"]) == "192.168.1.7"
    assert run_demo.pick_lan_ip(None, ["169.254.1.1", "127.0.0.1"]) is None


def test_needs_build_when_dist_is_missing_or_older(tmp_path):
    frontend = tmp_path / "frontend"
    (frontend / "src").mkdir(parents=True)
    source = frontend / "src" / "main.tsx"
    source.write_text("x")
    dist = frontend / "dist"
    assert run_demo.needs_build(frontend, dist)
    dist.mkdir()
    index = dist / "index.html"
    index.write_text("<html></html>")
    os.utime(source, (index.stat().st_mtime - 10,) * 2)
    assert not run_demo.needs_build(frontend, dist)
    os.utime(source, (index.stat().st_mtime + 10,) * 2)
    assert run_demo.needs_build(frontend, dist)


def test_api_serves_frontend_and_keeps_api_routes(tmp_path):
    (tmp_path / "index.html").write_text("<html>app</html>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "a.js").write_text("console.log(1)")
    client = TestClient(create_app(Settings(mode="demo", static_dir=str(tmp_path))))
    assert "app" in client.get("/").text
    assert client.get("/assets/a.js").status_code == 200
    assert client.get("/api/v1/health").json()["analysis_mode"] == "demo"
    missing = client.get("/api/v1/inexistente")
    assert missing.status_code == 404 and missing.json()["status"] == "error"


def test_without_static_dir_root_is_not_served():
    assert TestClient(create_app(Settings(mode="demo"))).get("/").status_code == 404


def _openssl_text(cert):
    import subprocess

    openssl = run_demo.find_openssl()
    return subprocess.run([openssl, "x509", "-in", str(cert), "-noout", "-text"],
                          capture_output=True, text=True, check=True).stdout


@pytest.mark.skipif(run_demo.find_openssl() is None, reason="openssl não disponível")
def test_generate_self_signed_includes_lan_ip_and_localhost(tmp_path):
    cert, key = run_demo.generate_self_signed(tmp_path, ["192.168.0.20", "127.0.0.1", "localhost"])
    text = _openssl_text(cert)
    assert "IP Address:192.168.0.20" in text and "IP Address:127.0.0.1" in text and "DNS:localhost" in text
    assert key.is_file()
    # certificado ainda válido e com os mesmos hosts: reaproveitado (mesmos bytes)
    before = cert.read_bytes()
    cert2, _ = run_demo.generate_self_signed(tmp_path, ["192.168.0.20", "127.0.0.1", "localhost"])
    assert cert2.read_bytes() == before
    # IP novo na rede: regenera com o novo IP
    cert3, _ = run_demo.generate_self_signed(tmp_path, ["192.168.1.9", "127.0.0.1", "localhost"])
    assert "IP Address:192.168.1.9" in _openssl_text(cert3)


def test_parse_tunnel_url():
    line = "2026-11-30T12:00:00Z INF |  https://random-words-here-1234.trycloudflare.com                          |"
    assert run_demo.parse_tunnel_url(line) == "https://random-words-here-1234.trycloudflare.com"
    assert run_demo.parse_tunnel_url("INF Requesting new quick Tunnel on trycloudflare.com...") is None


def test_tunnel_missing_prints_install_hint(monkeypatch, capsys):
    monkeypatch.setattr(run_demo, "find_cloudflared", lambda: None)
    assert run_demo.main(["--tunnel"]) == 3
    assert "winget install --id Cloudflare.cloudflared" in capsys.readouterr().err
