"""Congela a divisão por pessoa e extrai poses no relógio original do Mendeley v2."""

from argparse import ArgumentParser
from collections import Counter
from contextlib import contextmanager
import csv
import ctypes
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter, sleep, time

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from scripts.download_mendeley_v2 import DOI, LAYOUT, checked_path, publish, publish_json, verified
from scripts.extract_mmfit_test_reserved import (
    LONG_SIDE, MODEL_SHA256, OUTPUT as MM_OUTPUT, RESERVED, claim_workout, fingerprint, publish_npz,
)
from src.pose.extraction import mediapipe_detector, result_arrays

RAW = Path("data/raw/mendeley_fitness_v2")
OUTPUT = Path("data/processed/mendeley_v2")
TEST = Path("data/processed/test_reserved/mendeley")
MODEL = REPO / "models/pretrained/pose_landmarker_full_float16_official.task"
CLASSES = {"squat": "squats", "bicep_curl": "bicep_curls"}
EXERCISES = set(CLASSES) | {"abs", "back", "push_up", "shoulder", "tricep"}
JOINTS = tuple(range(11, 17)) + tuple(range(23, 29))
BODY = (0, *JOINTS, 29, 30, 31, 32)
README = "TESTE RESERVADO — não usar para ajuste; aberto só na fase test da Etapa 2.\n"
PRIORITY = subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def roles_for(subjects):
    ids = np.random.default_rng(42).permutation(sorted(set(subjects))).tolist()
    n = len(ids)
    train, val = (16, 4) if n == 26 else (round(.60 * n), round(.15 * n))
    if min(train, val, n - train - val) < 1:
        raise ValueError("O catálogo precisa conter pessoas nos três grupos.")
    return {"seed": 42, "order": "IDs ordenados antes de default_rng(42).permutation",
            "train": ids[:train], "validation": ids[train:train+val], "test": ids[train+val:]}


def parse_catalog(data_root):
    config = json.loads((data_root / OUTPUT / "download_catalog.json").read_bytes())
    if config["doi"] != DOI:
        raise ValueError("Versão do catálogo divergente.")
    rows = []
    for row in config["files"]:
        if row["path"] == "README.md":
            continue
        layout, person, exercise, form, view, file = row["path"].split("/")
        if (layout != LAYOUT or not re.fullmatch(r"subject_[0-9]{3}", person)
                or exercise not in EXERCISES or form not in ("good", "bad")
                or view not in ("front", "side", "diagonal") or not file.lower().endswith(".mp4")):
            raise ValueError(f"Taxonomia inesperada: {row['path']}")
        rows.append(dict(row, subject_id=person, exercise=exercise,
                         project_class=CLASSES.get(exercise, f"other:{exercise}"), form=form, view=view))
    return sorted(rows, key=lambda r: (r["exercise"] not in CLASSES, r["path"]))


def frozen_jobs(data_root):
    rows = parse_catalog(data_root)
    split = roles_for(row["subject_id"] for row in rows)
    target = data_root / OUTPUT / "split.json"
    if target.is_file():
        if json.loads(target.read_bytes()) != split:
            raise ValueError("A divisão no disco diverge do catálogo congelado.")
    else:
        publish_json(target, split)
    roles = {person: role for role in ("train", "validation", "test") for person in split[role]}
    return [dict(row, split=roles[row["subject_id"]]) for row in rows]


def cache_paths(root, row):
    test = row["split"] == "test"
    folder = root / (TEST if test else OUTPUT / "landmarks") / Path(row["path"]).parent.relative_to(LAYOUT)
    if folder.resolve() != folder:
        raise ValueError(f"Diretório de saída redirecionado: {folder}")
    pose = folder / Path(row["path"]).with_suffix(".npz").name
    return pose, pose.with_suffix(".receipt.json")


def probe(video, ffprobe):
    fields = ("stream=width,height,avg_frame_rate,r_frame_rate,nb_frames,duration:"
              "stream_side_data=rotation:stream_tags=rotate:format=duration")
    raw = subprocess.check_output([str(ffprobe), "-v", "error", "-select_streams", "v:0",
                                   "-show_entries", fields, "-of", "json", str(video)],
                                  creationflags=PRIORITY, timeout=45)
    metadata = json.loads(raw)
    stream, = metadata["streams"]
    rotation = next((side["rotation"] for side in stream.get("side_data_list", ()) if "rotation" in side),
                    stream.get("tags", {}).get("rotate", 0))
    fps = float(Fraction(stream["avg_frame_rate"]))
    duration = float(stream.get("duration", metadata["format"]["duration"]))
    if not math.isfinite(fps) or not math.isfinite(duration) or min(fps, duration) <= 0:
        raise ValueError(f"Metadados de tempo inválidos: {video.name}")
    return {"fps": fps, "duration_seconds": duration, "width": int(stream["width"]),
            "height": int(stream["height"]), "rotation_degrees": float(rotation),
            "frames_reported": int(stream["nb_frames"]) if stream.get("nb_frames", "").isdigit() else None}


@contextmanager
def capture_video(path):
    capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        if not capture.isOpened() or not capture.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1):
            raise ValueError(f"Falha ao abrir vídeo com rotação automática: {path.name}")
        yield capture
    finally:
        capture.release()


def quality(landmarks, detected):
    core = landmarks[detected][:, JOINTS, 3]
    visible = core[np.isfinite(core)]
    xy = landmarks[:, BODY, :2]
    in_frame = ((xy >= 0) & (xy <= 1)).all(axis=(1, 2))
    full = detected & in_frame & (landmarks[:, (27, 28), 3] >= .5).all(axis=1)
    return {"pose_fraction": float(detected.mean()),
            "median_visibility_12": float(np.median(visible)) if visible.size else None,
            "full_body_fraction": float(full.mean())}


def extract_video(video, ffprobe):
    meta = probe(video, ffprobe)
    poses, world, detected, pts, times = [], [], [], [], []
    started = perf_counter()
    with capture_video(video) as capture, mediapipe_detector(MODEL) as detect:
        size = None
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            i = len(pts)
            raw = float(capture.get(cv2.CAP_PROP_POS_MSEC))
            index = capture.get(cv2.CAP_PROP_POS_FRAMES)
            if (abs(index - i - 1) > .1 or not math.isfinite(raw) or raw < 0
                    or (pts and raw <= pts[-1])):
                raise ValueError(f"Índice ou PTS inválido: {video.name}, quadro {i}")
            h, w = frame.shape[:2]
            if size is None:
                oriented = (w, h)
                factor = LONG_SIDE / max(h, w)
                size = (round(w * factor), round(h * factor))
                rotation = meta["rotation_degrees"] % 360
                expected = (meta["height"], meta["width"]) if rotation in (90, 270) else (meta["width"], meta["height"])
                if rotation not in (0, 90, 180, 270) or oriented != expected:
                    raise ValueError(f"Rotação e geometria decodificada divergentes: {video.name}")
            if (w, h) != oriented:
                raise ValueError(f"Geometria mudou: {video.name}")
            first = pts[0] if pts else raw
            used = max((times[-1] + 1) if times else 0, round(raw-first))
            resized = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
            ok_pose, lm, wl = result_arrays(detect(cv2.cvtColor(resized, cv2.COLOR_BGR2RGB), used))
            poses.append(lm)
            world.append(wl)
            detected.append(ok_pose)
            pts.append(raw)
            times.append(used)
    if not pts or (meta["frames_reported"] is not None and len(pts) != meta["frames_reported"]):
        raise ValueError(f"Contagem decodificada divergente: {video.name} ({len(pts)} quadros)")
    arrays = {
        "landmarks": np.asarray(poses, dtype=np.float32), "world_landmarks": np.asarray(world, dtype=np.float32),
        "pose_detected": np.asarray(detected, dtype=bool), "frame_index": np.arange(len(pts)),
        "timestamp_msec_raw": np.asarray(pts), "timestamp_ms": np.asarray(times, dtype=np.int64),
        "width": size[0], "height": size[1], "fps": meta["fps"],
        "long_side": LONG_SIDE, "model_sha256": MODEL_SHA256, "extraction_seconds": perf_counter() - started,
    }
    meta.update(frames_decoded=len(pts), oriented_width=oriented[0], oriented_height=oriented[1],
                first_pts_ms=pts[0], last_pts_ms=pts[-1], extraction_seconds=arrays["extraction_seconds"])
    return arrays, meta


def prepare_one(root, row, ffprobe, receipt):
    video = checked_path(root / RAW, row["path"])
    pose, summary = cache_paths(root, row)
    arrays, meta = extract_video(video, ffprobe)
    metrics = quality(arrays["landmarks"], arrays["pose_detected"]) if row["split"] != "test" else {}
    pose.parent.mkdir(parents=True, exist_ok=True)
    publish_npz(pose, video_path=row["path"], split=row["split"], source_sha256=receipt["sha256"], **arrays)
    publish_json(summary, {
        **row, **meta, **metrics, "source_sha256": receipt["sha256"],
        "model_sha256": MODEL_SHA256, "pose_path": pose.relative_to(root).as_posix(),
        "quality_status": "reservado" if row["split"] == "test" else "medido",
    })
    print(f"{row['path']} | {meta['frames_decoded']} quadros | {meta['extraction_seconds']:.2f} s",
          flush=True)


def free_memory():
    if os.name != "nt":
        return int(os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    class Memory(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
            (name, ctypes.c_uint64) for name in
            ("total", "free", "page_total", "page_free", "virtual_total", "virtual_free", "extended_free")
        ]
    info = Memory()
    info.size = ctypes.sizeof(info)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
        raise OSError("Windows não informou a memória disponível.")
    return info.free


def active_slots(root, maximum):
    unfinished_mm = sum(not (root / MM_OUTPUT / "landmarks" / f"{name}.npz").is_file() for name in RESERVED)
    limit = min(maximum, 2) if free_memory() < 1024**3 else maximum
    return max(0, limit - unfinished_mm)


def worker(root, ffprobe, maximum, slot):
    if os.name != "nt":
        os.nice(5)
    cv2.setNumThreads(1)
    if fingerprint(MODEL) != MODEL_SHA256:
        raise ValueError("Hash do extrator divergente.")
    rows = frozen_jobs(root)
    failure = root / OUTPUT / "extraction_errors"
    locks = root / OUTPUT / "locks"
    locks.mkdir(exist_ok=True)
    failure.mkdir(exist_ok=True)
    with (locks / f"slot-{slot}.lock").open("ab") as own:
        if not claim_workout(own):
            raise RuntimeError(f"Extrator {slot} já ativo.")
        completed = set()
        while len(completed) < len(rows):
            if slot >= active_slots(root, maximum):
                sleep(15)
                continue
            started_any = False
            prior_pending_download = False
            for row in rows:
                rel = row["path"]
                if rel in completed:
                    continue
                if slot >= active_slots(root, maximum):
                    break
                if row["exercise"] not in CLASSES and prior_pending_download:
                    break
                pose, summary = cache_paths(root, row)
                key = f"{row['subject_id']}_{row['exercise']}_{row['form']}_{row['view']}_{Path(rel).stem}"
                problem = failure / (key + ".json")
                if summary.is_file() and pose.is_file() or problem.is_file():
                    completed.add(rel)
                    continue
                download = checked_path(root / RAW, rel + ".download.json")
                if not download.is_file() or time() - download.stat().st_mtime < 2:
                    prior_pending_download |= row["exercise"] in CLASSES
                    continue
                with (locks / (key + ".lock")).open("ab") as claim:
                    if not claim_workout(claim):
                        continue
                    if summary.is_file() and pose.is_file() or problem.is_file():
                        completed.add(rel)
                        continue
                    try:
                        receipt = verified(root / RAW, row)
                        if receipt is None:
                            continue
                        prepare_one(root, row, ffprobe, receipt)
                    except Exception as error:
                        publish_json(problem, {"path": rel, "error": str(error)})
                        print(f"Falha em {rel}: {error}", flush=True)
                    completed.add(rel)
                    started_any = True
                    break
            if not started_any:
                sleep(10)


def write_csv(path, fields, rows):
    import io
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    publish(path, stream.getvalue().encode("utf-8"))


def inventory(root, ffprobe):
    rows = frozen_jobs(root)
    source = root / RAW
    catalog = json.loads((root / OUTPUT / "download_catalog.json").read_bytes())
    readme = next(row for row in catalog["files"] if row["path"] == "README.md")
    if verified(source, readme) is None:
        raise ValueError("README oficial sem recibo íntegro.")
    combined = []
    for row in rows:
        receipt = verified(source, row)
        if receipt is None:
            raise ValueError(f"Download ainda ausente: {row['path']}")
        metadata = probe(checked_path(source, row["path"]), ffprobe)
        combined.append(dict(row, **metadata, sha256=receipt["sha256"],
                             downloaded_at_utc=receipt["downloaded_at_utc"], url=receipt["url"]))
    fields = ("subject_id", "exercise", "project_class", "form", "view", "path", "split", "duration_seconds",
              "fps", "width", "height", "rotation_degrees", "frames_reported", "size_bytes", "sha256",
              "downloaded_at_utc", "url")
    write_csv(root / OUTPUT / "inventory.csv", fields, combined)
    print(f"Inventário e recibos completos para {len(combined)} vídeos.", flush=True)


def supervise(root, ffprobe, maximum):
    logs = root / OUTPUT / "logs"
    logs.mkdir(exist_ok=True)
    children = {}
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONIOENCODING="utf-8")
    while True:
        allowed = active_slots(root, maximum)
        for slot in range(allowed):
            if slot in children:
                continue
            with (logs / f"worker-{slot}.log").open("ab") as stream:
                children[slot] = subprocess.Popen(
                    [sys.executable, __file__, "worker", "--data-root", str(root), "--ffprobe", str(ffprobe),
                     "--max-total", str(maximum), "--slot", str(slot)],
                    stdout=stream, stderr=subprocess.STDOUT, env=env, creationflags=PRIORITY,
                )
            print(f"Extrator Mendeley {slot} iniciado, capacidade atual de {allowed}.", flush=True)
        results = [child.poll() for child in children.values()]
        if any(code not in (None, 0) for code in results):
            raise RuntimeError("Um extrator Mendeley encerrou com erro. Consulte os logs.")
        if results and all(code == 0 for code in results):
            return
        sleep(10)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("split", "run", "worker", "inventory"))
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--ffprobe", type=Path)
    parser.add_argument("--max-total", type=int, choices=range(1, 7), default=3)
    parser.add_argument("--slot", type=int, choices=range(6))
    args = parser.parse_args()
    root = args.data_root.resolve()
    for directory in (RAW, OUTPUT, TEST):
        path = root / directory
        if path.resolve() != path:
            parser.error(f"Diretório redirecionado: {path}")
    if args.mode == "split":
        rows = frozen_jobs(root)
        for directory in (TEST, MM_OUTPUT):
            folder = root / directory
            folder.mkdir(parents=True, exist_ok=True)
            if not (folder / "README.md").exists():
                publish(folder / "README.md", README.encode("utf-8"))
        print(Counter(r["split"] for r in rows), flush=True)
        return
    if not args.ffprobe or not args.ffprobe.is_file():
        parser.error("Informe o executável --ffprobe.")
    if args.mode == "worker":
        if args.slot is None or args.slot >= args.max_total:
            parser.error("Informe um --slot dentro do limite.")
        worker(root, args.ffprobe.resolve(), args.max_total, args.slot)
    elif args.mode == "run":
        frozen_jobs(root)
        lock = root / OUTPUT / "supervisor.lock"
        with lock.open("ab") as stream:
            if not claim_workout(stream):
                parser.error("Supervisor já ativo.")
            supervise(root, args.ffprobe.resolve(), args.max_total)
    else:
        inventory(root, args.ffprobe.resolve())


if __name__ == "__main__":
    main()
