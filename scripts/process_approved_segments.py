"""Etapa 4.3: processar fontes v3, reutilizar w16 e consolidar sem treinar."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.processing_run import run_segments


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="data/processed/supervised_preparation/stage4_3/v1")
    parser.add_argument("--phase", choices=("segments", "consolidate", "all"), default="all")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.phase in ("segments", "all"):
        run_segments(ROOT, args.output, args.resume)
    if args.phase in ("consolidate", "all"):
        from src.data.processing_dataset import consolidate_processing
        consolidate_processing(ROOT, args.output)


if __name__ == "__main__":
    main()
