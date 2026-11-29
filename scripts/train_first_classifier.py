"""Etapa 5.1: congelar, treinar/validar e abrir o teste uma única vez."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.models.first_experiment import freeze, train_validate, final_test


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "train", "test"))
    phase = parser.parse_args().phase
    result = {"freeze": freeze, "train": train_validate, "test": final_test}[phase](ROOT)
    import json
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
