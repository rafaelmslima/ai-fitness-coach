"""Testes da renderização Streamlit e do contrato oficial quando disponível."""

import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest

pytest.importorskip("streamlit", reason="Instale requirements-frontend.txt para verificar o protótipo.")
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_camera_permission_app_renders_actual_iframe():
    app = AppTest.from_file(ROOT / "app" / "camera_permission.py").run()
    assert not app.exception
    assert app.title[0].value == "Protótipo isolado — câmera e landmarks"
    iframe, = app.get("iframe")
    src = iframe.proto.srcdoc
    assert 'id="btn-start"' in src and 'id="btn-stop"' in src and 'id="btn-offline"' in src
    assert 'src="./camera_session.mjs"' not in src
    assert "navigator.mediaDevices.getUserMedia" in src
    assert "requestVideoFrameCallback" in src
    encoded = re.search(r'data:text/javascript;base64,([a-zA-Z0-9+/=]+)', src).group(1)
    assert base64.b64decode(encoded) == (ROOT / "app/camera_protocol.mjs").read_bytes()


def test_node_contract_and_camera_logic():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js indisponível para execução da lógica Web.")
    result = subprocess.run([node, "--test", "tests/test_camera_protocol.mjs"],
                            cwd=ROOT, capture_output=True, encoding="utf8", timeout=45)
    assert result.returncode == 0, result.stdout + result.stderr


def test_javascript_export_against_ra13_official_schema():
    node = shutil.which("node")
    schema_path = Path(os.environ.get("RA13_LIVE_SCHEMA", ROOT / "docs/contracts/live_pose_v1.schema.json"))
    if node is None or not schema_path.is_file():
        pytest.skip("Requer Node e o schema oficial da worktree do PR #40 ou RA13_LIVE_SCHEMA.")
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft202012Validator(json.loads(schema_path.read_text(encoding="utf8")))
    module = """
import {ScoreAudit, serializePose, lostSample, makeRecord} from "./app/camera_protocol.mjs";
const audit = new ScoreAudit();
const pose = {x: .5, y: .3, z: -.02, visibility: .95};
const samples = [
  serializePose({landmarks: [Array.from({length: 33}, () => pose)]}, 0, 0, audit, "a".repeat(64)),
  serializePose({landmarks: []}, 1, 1000/30, audit, "b".repeat(64)),
  lostSample(2, 2000/30),
];
console.log(JSON.stringify(makeRecord({width: 640, height: 360, sourceHash: "c".repeat(64),
  delegate: "CPU", environment: "synthetic-fixture"}, samples)));
"""
    result = subprocess.run([node, "--input-type=module", "-e", module], cwd=ROOT, check=True,
                            capture_output=True, encoding="utf8", timeout=20)
    value = json.loads(result.stdout)
    validator.validate(value)
    assert value["samples"][0]["landmarks"][0] == [.5, .3, -.02, .95, None]
    assert [sample["state"] for sample in value["samples"]] == ["pose", "no_pose", "frame_lost"]
    value["samples"][2]["rgb_sha256"] = "d" * 64
    assert not validator.is_valid(value)
