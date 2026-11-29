"""Processar somente os trechos w12/w13 aprovados e consolidar por referência."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.incremental_processing import DEFAULT, run_incremental, consolidate_incremental


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=DEFAULT)
    parser.add_argument("--phase", choices=("segments", "consolidate", "report", "all"), default="all")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.phase in ("segments", "all"):
        run_incremental(ROOT, args.output, args.resume)
    if args.phase in ("consolidate", "all"):
        consolidate_incremental(ROOT, args.output)
    if args.phase in ("report", "all"):
        from src.reporting.incremental_report import render_incremental
        render_incremental(ROOT, args.output)


if __name__ == "__main__":
    main()
