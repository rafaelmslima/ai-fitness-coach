"""Compara janelas offline, prefixos e blocos fechados em recortes RA-13 autorizados."""

import argparse
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.live_pose_parity import write_new_json
from src.live_pose import DEFAULT_FIXTURE, REFERENCE, development_fixture, frozen_predictor, read_json, validate_record
from src.live_pose_causality import analyze_contexts


def paired_arrays(reference, candidate, fixture, pose_hash):
    start, end = fixture["source_frames"]
    ref_header = reference["header"]
    web_header = candidate["header"]
    if (ref_header["runtime"]["kind"] != "python" or web_header["runtime"]["kind"] != "web"
            or (ref_header["width"], ref_header["height"]) != (web_header["width"], web_header["height"])):
        raise ValueError("A auditoria requer um par Python/Web com dimensões iguais.")
    records = []
    for record in (reference, candidate):
        header = record["header"]
        arrays, timing = validate_record(record)
        if (header["runtime"]["sdk_version"] != "1.2.3" or header["runtime"]["delegate"] != "CPU"
                or header["pose_model_sha256"] != pose_hash or header["source_sha256"] != fixture["video_sha256"]
                or not timing["eligible"] or len(arrays["frame_index"]) != end - start + 1):
            raise ValueError("Origem, modelo, SDK ou cadência divergente.")
        records.append((header["runtime"]["kind"], arrays))
    for left, right in zip(reference["samples"], candidate["samples"], strict=True):
        if (left["frame_index"] != right["frame_index"] or abs(left["timestamp_ms"] - right["timestamp_ms"]) > 1e-6
                or not left.get("rgb_sha256") or left["rgb_sha256"] != right.get("rgb_sha256")):
            raise ValueError(f"Identidade temporal/RGB divergente no frame {left['frame_index']}.")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        fixture = development_fixture(args.fixture)
        pose_hash = read_json(REFERENCE)["pose_model_sha256"]
        reference, candidate = read_json(args.reference), read_json(args.candidate)
        records = paired_arrays(reference, candidate, fixture, pose_hash)
        predictor = frozen_predictor(args.bundle)
        height, width = reference["header"]["height"], reference["header"]["width"]
        report = {"fixture": fixture, "results": {
            kind: analyze_contexts(arrays, width, height, predictor) for kind, arrays in records
        }}
        write_new_json(args.output, report)
        print(f"{fixture['segment']}: {len(reference['samples'])} frames por runtime.")
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"RA-13: {error}\n")


if __name__ == "__main__":
    main()
