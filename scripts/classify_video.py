"""Executar RA-03 em MP4 ou MOV local, sem interface ou treinamento."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.models.video_engine import classify_video


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--output", type=Path, help="Pasta NOVA opcional para JSON e NPZ; não altera entrada.")
    args = parser.parse_args()
    if args.output is not None and args.output.exists():
        parser.error("A pasta de saída já existe; escolha uma pasta nova.")
    result = classify_video(str(args.video))
    text = json.dumps(result.to_dict(), ensure_ascii=False, indent=2, allow_nan=False)
    if args.output is not None:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / "result.json").write_text(text, encoding="utf8")
        if result.arrays:
            import numpy as np
            with (args.output / "diagnostics.npz").open("xb") as stream:
                np.savez_compressed(stream, **result.arrays)
    print(text)
    return 0 if result.result.status == "success" else 2


if __name__ == "__main__":
    raise SystemExit(main())
