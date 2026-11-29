"""Utilitários do modo demonstração e servir o React na mesma porta da API."""

import os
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
