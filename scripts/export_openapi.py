"""Exporta o OpenAPI das rotas reais sem iniciar o servidor."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.api.main import build_api
from src.api.settings import Settings


def build_openapi() -> dict:
    return build_api(Settings()).openapi()


if __name__ == "__main__":
    destination = ROOT / "docs/openapi.json"
    destination.write_text(json.dumps(build_openapi(), ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("docs/openapi.json atualizado a partir da API FastAPI.")
