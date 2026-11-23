"""Exporta referência Python e compara a saída local do protótipo EN-01."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import version
import json
import math
from pathlib import Path
import sys
from time import perf_counter

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np

from src.data.acquisition import digest
from src.live_pose import DEFAULT_FIXTURE, REFERENCE, compare_records, development_fixture, frozen_predictor, read_json
from src.models.video_engine import FPS, FPS_TOLERANCE, inspect_video, read_poses
from src.pose.extraction import mediapipe_detector


def write_new_json(path, data):
    contents = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(contents + "\n")


def export_python(args, fixture, pose_hash):
    if args.video.suffix.lower() != ".mp4" or digest(args.video) != fixture["video_sha256"]:
        raise ValueError("O MP4 não corresponde ao SHA-256 da amostra de desenvolvimento.")
    if version("mediapipe") != "1.2.3" or digest(args.pose_model) != pose_hash:
        raise ValueError("Versão MediaPipe ou SHA-256 do Pose Landmarker divergente.")
    if args.output.exists():
        raise FileExistsError(args.output)
    info = inspect_video(args.video)
    start, end = fixture["source_frames"]
    if (not math.isclose(info["fps_reported"], FPS, rel_tol=0, abs_tol=FPS_TOLERANCE)
            or info["frame_count_reported"] != end - start + 1 or not 1 <= end - start + 1 <= 900
            or not all(1 <= info[key] <= 8192 for key in ("width", "height"))):
        raise ValueError("Amostra precisa corresponder ao intervalo, à cadência de 30 FPS e aos limites diagnósticos.")
    if args.frames_dir:
        args.frames_dir.mkdir(exist_ok=False)

    rgb_hashes = []

    @contextmanager
    def audited_detector(model):
        with mediapipe_detector(model) as detect:
            def observe(rgb, timestamp):
                if args.frames_dir:
                    ok, png = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
                    if not ok:
                        raise OSError("Não foi possível codificar o quadro de referência.")
                    with (args.frames_dir / f"{len(rgb_hashes):04}.png").open("xb") as handle:
                        handle.write(png.tobytes())
                rgb_hashes.append(sha256(rgb.tobytes()).hexdigest())
                return detect(rgb, timestamp)
            yield observe

    started = perf_counter()
    arrays = read_poses(args.video, info, args.pose_model, detector_factory=audited_detector)
    elapsed = perf_counter() - started
    if digest(args.video) != fixture["video_sha256"] or digest(args.pose_model) != pose_hash:
        raise ValueError("A entrada ou o modelo mudou durante a extração.")
    pts = arrays["timestamp_msec_raw"]
    samples = []
    for i, pose in enumerate(arrays["pose_detected"]):
        landmarks = ([[float(x) if np.isfinite(x) else None for x in point] for point in arrays["landmarks"][i]]
                     if pose else None)
        samples.append({"frame_index": i, "timestamp_ms": float(pts[i] - pts[0]), "state": "pose" if pose else "no_pose",
                        "landmarks": landmarks, "rgb_sha256": rgb_hashes[i]})
    write_new_json(args.output, {"header": {"protocol": "live-pose/1", "source_sha256": fixture["video_sha256"],
                   "width": info["width"], "height": info["height"], "pose_model_sha256": pose_hash,
                   "runtime": {"kind": "python", "sdk_version": version("mediapipe"), "delegate": "CPU"}},
                   "samples": samples})
    print(f"{len(samples)} frames, {sum(arrays['pose_detected'])} poses, {elapsed:.3f} s (decodificação, hash e pose"
          f"{', incluindo PNG' if args.frames_dir else ''}).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export-python", help="Extrai poses e, opcionalmente, os PNGs RGB de referência.")
    export.add_argument("video", type=Path)
    export.add_argument("--pose-model", type=Path, required=True)
    export.add_argument("--frames-dir", type=Path)
    compare = commands.add_parser("compare", help="Compara registros pareados e aplica a triagem científica.")
    compare.add_argument("reference", type=Path)
    compare.add_argument("candidate", type=Path)
    compare.add_argument("--bundle", type=Path, required=True)
    for command in (export, compare):
        command.add_argument("--fixture", default=DEFAULT_FIXTURE, type=Path)
        command.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        fixture = development_fixture(args.fixture)
        receipt = read_json(REFERENCE)
        pose_hash = receipt["pose_model_sha256"]
        if args.command == "export-python":
            export_python(args, fixture, pose_hash)
        else:
            if args.output.exists():
                raise FileExistsError(args.output)
            predictor = frozen_predictor(args.bundle)
            report = compare_records(read_json(args.reference), read_json(args.candidate), fixture, predictor, pose_hash=pose_hash)
            report["classifier_sha256"] = receipt["trained_bundle_hashes"]["random_forest.joblib"]
            report["feature_schema_sha256"] = receipt["trained_bundle_hashes"]["feature_schema.json"]
            report["frozen_manifest_sha256"] = receipt["frozen_manifest_sha256"]
            write_new_json(args.output, report)
            print(f"{report['kind']}: triagem por par = {report['pair_passes']}; "
                  f"janelas elegíveis em ambos = {report.get('common_eligible', 0)}.")
            return 0 if report["pair_passes"] else 2
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RuntimeError, cv2.error) as error:
        parser.exit(1, f"RA-13: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
