"""Extrai poses somente dos três trechos w16 aprovados; não baixa arquivos."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pose.extraction import run_extraction


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="docs/manifests/w16_selection_v2.json")
    parser.add_argument("--model-receipt", default="docs/models/pose_landmarker_full_official.json")
    parser.add_argument("--output", required=True, help="Pasta nova dentro de data/processed.")
    args = parser.parse_args(argv)
    try:
        report = run_extraction(ROOT, args.manifest, args.model_receipt, args.output)
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"Extração interrompida: {error}\n")
    print(f'{report["frames_processed"]} frames; revisão visual humana pendente. Saídas: {args.output}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
