"""Experimento 1 (CNN 1D vs RF): freeze, train (validação) e test (uma única vez)."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def lower_priority():
    try:
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:  # sem psutil ou sem suporte: segue com a prioridade normal
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "train", "test"))
    parser.add_argument("--data-root", default=None, help="Raiz com data/processed e models (padrão: a raiz do repositório).")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    lower_priority()
    from src.models import cnn_experiment as exp
    if args.phase != "freeze":
        import torch
        torch.set_num_threads(args.threads)
    fn = {"freeze": exp.freeze, "train": exp.train_validate, "test": exp.final_test}[args.phase]
    print(json.dumps(fn(ROOT, args.data_root), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
