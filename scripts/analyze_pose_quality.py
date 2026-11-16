"""Analisa poses locais existentes ou valida um registro manual de revisão."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pose.extraction import sha256
from src.pose.quality import validate_review
from src.pose.quality_report import run_quality
from scripts.review_alignment import project_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    analyze = commands.add_parser("analyze")
    analyze.add_argument("--run", default="data/processed/poses/w16/mediapipe_full_run03")
    analyze.add_argument("--manifest", default="docs/manifests/w16_selection_v2.json")
    analyze.add_argument("--human-review", default="docs/reports/w16_pose_quality_human_review_v1.json")
    analyze.add_argument("--output", required=True)
    review = commands.add_parser("validate-review")
    review.add_argument("--review", required=True)
    review.add_argument("--report", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "analyze":
            result = run_quality(ROOT, args.run, args.manifest, args.human_review, args.output)
            print(f'{len(result["segments"])} segmentos analisados; nenhuma aprovação automática. Relatório: {args.output}/report.html')
        else:
            report_path, review_path = project_path(ROOT, args.report), project_path(ROOT, args.review)
            validate_review(json.loads(review_path.read_text(encoding="utf-8")),
                            json.loads(report_path.read_text(encoding="utf-8")), sha256(report_path))
            print("Registro de revisão estruturalmente válido; isso não substitui a revisão humana.")
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Auditoria interrompida: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
