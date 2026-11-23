"""Contagem a partir de features existentes; nunca executa MediaPipe ou RF."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.counting.counter import CounterConfig, count_repetitions, temporal_feature_mask
from src.counting.references import validate_reference_review, evaluate_counts
from src.data.processing_run import read_json, read_npz
from src.data.acquisition import digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("audit")
    audit.add_argument("--output", type=Path, default=Path("data/processed/counting/stage5_3/v1"))
    count = commands.add_parser("features")
    count.add_argument("exercise", choices=("squats", "bicep_curls", "jumping_jacks"))
    count.add_argument("npz", type=Path)
    count.add_argument("--masks", type=Path)
    count.add_argument("--curl-mode", choices=("bilateral", "left", "right"), default="bilateral")
    review = commands.add_parser("validate-review")
    review.add_argument("--review", type=Path, required=True)
    review.add_argument("--template", type=Path, required=True)
    review.add_argument("--counts", type=Path, help="Opcional: calcular métricas somente com referências confirmadas.")
    args = parser.parse_args()
    if args.command == "audit":
        from src.counting.audit import run_audit
        r = run_audit(ROOT, args.output)
        print(json.dumps({k:v for k,v in r.items() if k != "source_files_sha256"}, indent=2))
    elif args.command == "features":
        data = read_npz(args.npz)
        # Formato histórico frame_features.npz ou diagnostics.npz da RA-03.
        if "values" in data:
            values, valid, names, times = data["values"], data["valid"], data["feature_names"], data["timestamp_msec"]
        else:
            from src.features.extraction import FEATURE_NAMES
            values, valid, names, times = data["frame_features"], data["frame_features_valid"], FEATURE_NAMES, data["timestamp_msec_raw"]
        masks = read_npz(args.masks) if args.masks else data
        if args.masks:
            import numpy as np
            if not np.array_equal(data["frame_index"], masks["frame_index"]) or not np.array_equal(data["timestamp_ms"], masks["timestamp_ms"]):
                raise ValueError("Máscaras não correspondem aos frames/timestamps das features.")
        link = masks.get("valid_temporal_pair_xy", masks.get("mask_valid_temporal_pair_xy"))
        result = count_repetitions(args.exercise, values, times, valid, feature_names=names,
            frame_index=data["frame_index"], temporal_valid=temporal_feature_mask(link) if link is not None else None,
            config=CounterConfig(curl_mode=args.curl_mode))
        print(json.dumps(result.to_dict(), indent=2, allow_nan=False))
    else:
        reviewed = read_json(args.review)
        validate_reference_review(reviewed, read_json(args.template), digest(args.template))
        response = {"valid": True, "original_files_modified": False}
        if args.counts:
            predictions = {r["segment_id"]: r for r in read_json(args.counts)}
            response["metrics"] = evaluate_counts(predictions, reviewed["segments"])
        print(json.dumps(response, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
