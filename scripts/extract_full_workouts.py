"""Extração MM-Fit autorizada para a avaliação offline do gate de exercício."""

from argparse import ArgumentParser, SUPPRESS
from concurrent.futures import ThreadPoolExecutor
import errno
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
from tempfile import NamedTemporaryFile
from time import perf_counter

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
CALIBRATION = ("w05", "w11", "w14", "w16", "w19")
MEASUREMENT = ("w17", "w12")
FORBIDDEN = {"w13", "w18", "w20"}
FPS = 30
LONG_SIDE = 960
MODEL = REPO / "models/pretrained/pose_landmarker_full_float16_official.task"
MODEL_SHA256 = "4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad"
OUTPUT = Path("data/processed/exercise_gate")


def guard(workouts):
    for workout in workouts:
        if workout not in CALIBRATION + MEASUREMENT or workout in FORBIDDEN:
            raise ValueError(f"Treino fora da lista autorizada ou reservado: {workout!r}.")


def input_path(root, workout, suffix):
    guard((workout,))
    path = root / "data/raw/mm-fit" / workout / f"{workout}_{suffix}"
    if path.resolve() != path or any(part.lower() in FORBIDDEN for part in path.parts):
        raise ValueError(f"Caminho redirecionado ou reservado: {path}.")
    return path


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def publish_npz(path, **arrays):
    import numpy as np

    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix=".npz", delete=False) as temp:
            temporary = Path(temp.name)
            np.savez_compressed(temp, **arrays)
        os.link(temporary, path)  # Publica completa e preserva um destino concorrente.
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def claim_workout(stream):
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        if error.errno not in (errno.EACCES, errno.EAGAIN):
            raise
        return False
    return True


def extract(root, workout):
    import cv2
    import numpy as np
    from src.pose.extraction import mediapipe_detector, result_arrays

    started = perf_counter()
    source = input_path(root, workout, "rgb.mp4")
    stat = source.stat()
    dest = root / OUTPUT / "landmarks" / f"{workout}.npz"
    if dest.resolve() != dest:
        raise ValueError(f"Cache redirecionado: {dest}.")
    if dest.exists():
        with np.load(dest, allow_pickle=False) as existing:
            identity = (str(existing["workout"]), str(existing["model_sha256"]), int(existing["source_bytes"]),
                        int(existing["source_mtime_ns"]), int(existing["fps"]), int(existing["long_side"]))
            guard((identity[0],))
            if identity != (workout, MODEL_SHA256, stat.st_size, stat.st_mtime_ns, FPS, LONG_SIDE):
                raise ValueError(f"Cache divergente: {dest}. Preserve-o e use um destino novo.")
        print(f"{workout}: cache íntegro pela proveniência", flush=True)
        return
    cv2.setNumThreads(1)
    capture = cv2.VideoCapture(str(source), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        reported = capture.get(cv2.CAP_PROP_FPS)
        if not capture.isOpened() or count < 1 or not 29.99 <= reported <= 30.01:
            raise ValueError(f"{workout}: metadados incompatíveis com o relógio de 30 Hz.")
        shapes = (count, 33, 5)
        landmarks = np.full(shapes, np.nan, dtype=np.float32)
        world = np.full(shapes, np.nan, dtype=np.float32)
        detected = np.zeros(count, dtype=bool)
        frame_index = np.arange(count, dtype=np.int64)
        timestamp_msec_raw = frame_index * 1000 / FPS
        original_shape = None
        with mediapipe_detector(MODEL) as detector:
            for i in range(count):
                ok, frame = capture.read()
                if not ok or capture.get(cv2.CAP_PROP_POS_FRAMES) != i + 1:
                    raise ValueError(f"{workout}: erro na decodificação do quadro {i}.")
                h, w = frame.shape[:2]
                if original_shape is None:
                    original_shape = (h, w)
                    scale = LONG_SIDE / max(h, w)
                    width, height = round(w * scale), round(h * scale)
                if original_shape != (h, w):
                    raise ValueError(f"{workout}: formato de vídeo mudou no quadro {i}.")
                small = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)
                rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
                detected[i], landmarks[i], world[i] = result_arrays(detector(rgb, round(timestamp_msec_raw[i])))
                if (i + 1) % 1000 == 0:
                    print(f"{workout}: {i+1}/{count} quadros, {perf_counter()-started:.1f} s", flush=True)
            if capture.grab():
                raise ValueError(f"{workout}: contagem de quadros declarada divergente.")
    finally:
        capture.release()
    elapsed = perf_counter() - started
    publish_npz(
        dest, workout=workout, landmarks=landmarks, world_landmarks=world, pose_detected=detected,
        frame_index=frame_index, timestamp_msec_raw=timestamp_msec_raw, width=width, height=height,
        fps=FPS, long_side=LONG_SIDE, model_sha256=MODEL_SHA256, source_bytes=stat.st_size,
        source_mtime_ns=stat.st_mtime_ns, extraction_seconds=elapsed,
    )
    print(f"{workout}: {count} quadros, {elapsed:.2f} s + gravação do NPZ", flush=True)


def run(root, workouts, workers):
    folder = root / OUTPUT / "landmarks"
    if folder.resolve() != folder:
        raise ValueError(f"Diretório de landmarks redirecionado: {folder}.")
    folder.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONIOENCODING="utf-8")
    options = ({"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW}
               if os.name == "nt" else {})

    def process(workout):
        log = folder.parent / f"extract_{workout}.log"
        with log.open("ab") as stream:
            subprocess.run([sys.executable, __file__, "--data-root", str(root), "--worker", workout],
                           check=True, stdout=stream, stderr=subprocess.STDOUT, env=env, **options)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(process, workouts))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--split", choices=("calibration", "measurement"))
    mode.add_argument("--worker", help=SUPPRESS)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=3)
    args = parser.parse_args()
    root = args.data_root.resolve()
    workouts = (args.worker,) if args.worker else CALIBRATION if args.split == "calibration" else MEASUREMENT
    try:
        guard(workouts)
        output = root / OUTPUT
        if output.resolve() != output:
            raise ValueError(f"Diretório de saída redirecionado: {output}.")
        if any(w in MEASUREMENT for w in workouts):
            manifest = output / "gate_v1.json"
            gate = output / "gate_v1.joblib"
            if any(path.resolve() != path for path in (manifest, gate)):
                raise ValueError("Recibo ou modelo redirecionado.")
            if not manifest.is_file() or not gate.is_file():
                raise ValueError("A extração da medição exige um gate congelado pela calibração.")
            frozen = json.loads(manifest.read_bytes())
            if tuple(frozen["calibration_workouts"]) != CALIBRATION or fingerprint(gate) != frozen["model_sha256"]:
                raise ValueError("Recibo do congelamento ausente ou incompatível.")
        if fingerprint(MODEL) != MODEL_SHA256:
            raise ValueError("Hash do Pose Landmarker diverge do recibo.")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.worker:
        if os.name != "nt":
            os.nice(5)
        locks = output / "locks"
        claim = locks / f"{args.worker}.lock"
        if claim.resolve() != claim:
            parser.error("Trava de extração redirecionada.")
        locks.mkdir(parents=True, exist_ok=True)
        with claim.open("ab") as stream:
            if claim_workout(stream):
                extract(root, args.worker)
            else:
                print(f"{args.worker}: outro processo já está extraindo este treino", flush=True)
    else:
        run(root, workouts, args.workers)


if __name__ == "__main__":
    main()
