"""Gera nove atributos XY e janelas dos três trechos w16, sem treinar modelos."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from src.features.pipeline import run_features


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quality", default="data/processed/pose_quality/w16/v2/quality_report.json")
    parser.add_argument("--manifest", default="docs/manifests/w16_selection_v2.json")
    parser.add_argument("--review", default="docs/reports/w16_quality_partial_review_v1.json")
    parser.add_argument("--participant", default="docs/manifests/w16_participant_provenance.json")
    parser.add_argument("--output", required=True)
    parser.add_argument("--window-frames", type=int, default=30)
    parser.add_argument("--stride-frames", type=int)
    parser.add_argument("--min-coverage", type=float, default=.8)
    args = parser.parse_args(argv)
    try:
        r = run_features(ROOT, args.quality, args.manifest, args.review, args.participant, args.output,
                         args.window_frames, args.stride_frames, args.min_coverage)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Atributos interrompidos: {error}\n")
    print(f'{r["frame_count"]} frames; {r["window_count"]} janelas. Nenhum classificador treinado. Relatório: {args.output}/report.html')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
