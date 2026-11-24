"""Somente dados de desenvolvimento da divisão histórica."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from src.counting.audit import load_development
from src.data.acquisition import digest
from src.data.processing_run import read_json, read_npz
from src.models.first_experiment import MANIFEST, MODEL, load_split
from src.models.inference import load_classifier, make_schema
from src.models.video_engine import inspect_video
from src.pose.quality import landmark_masks

RECEIPT = Path("docs/reports/stage5_2_ra03_verification_v1.json")
BUNDLE_FILES = ("random_forest.joblib", "feature_schema.json", "artifact_receipt.json")
EPS = 1e-9


@dataclass
class Clip:
    segment: str
    participant: int
    group: str
    exercise: str
    frames: np.ndarray
    times: np.ndarray
    landmarks: np.ndarray
    static: np.ndarray
    detected: np.ndarray
    historic: dict
    masks: dict
    width: int
    height: int
    duration: float
    approved: dict
    receipt: dict


def protected_hashes(source, code):
    expected = read_json(code / RECEIPT)
    protected = {k: digest(source / MODEL / k) for k in BUNDLE_FILES}
    if any(expected["trained_bundle_hashes"][name] != got for name, got in protected.items()):
        raise ValueError("Bundle histórico divergente.")
    mb = digest(source / MANIFEST)
    if mb != expected["frozen_manifest_sha256"] or mb != digest(code / MANIFEST):
        raise ValueError("Divisão histórica divergente.")
    return {**protected, "stage5_1_manifest": mb,
            "counter_v2_code": digest(code / "src/counting/counter_v2.py")}


def approved_windows(source, code):
    manifest = read_json(code / MANIFEST)
    groups = {group: set(data["participants"]) for group, data in manifest["splits"].items()}
    if (set(groups) != {"train", "validation", "test"}
            or any(groups[a] & groups[b] for a, b in (("train", "validation"), ("train", "test"), ("validation", "test")))):
        raise ValueError("Partições sobrepostas.")
    tables, segments = {}, {}
    for group in ("train", "validation"):
        table = load_split(source, group, manifest)
        if (set(table["participant_id"].tolist()) != groups[group]
                or set(table["split"].tolist()) != {group}
                or table["window_id"].tolist() != manifest["splits"][group]["window_ids"]):
            raise ValueError("Janelas ou participantes divergentes da divisão.")
        tables[group] = table
        for person, segment, exercise, start, stop in zip(
                table["participant_id"], table["segment_id"], table["y"], table["frame_start"], table["frame_end"], strict=True):
            fields = (int(person), group, str(exercise))
            entry = segments.setdefault(str(segment), (fields, {}))
            if entry[0] != fields or int(stop) - int(start) != 29 or int(start) in entry[1]:
                raise ValueError("Identidade ou intervalo de janela divergente.")
            entry[1][int(start)] = int(stop)
    return tables, segments


def _native_video(source, session):
    path = source / "data/raw/mm-fit" / session / f"{session}_rgb.mp4"
    metadata = inspect_video(path)
    return {k: metadata[k] for k in ("fps_reported", "frame_count_reported", "width", "height", "size_bytes")}


def audit(source, code):
    protected = protected_hashes(source, code)
    tables, approved = approved_windows(source, code)
    clips, videos = [], {}
    for item, group, receipt, historical, folder in load_development(source):
        person, segment, exercise = item["participant_id"], item["segment_id"], item["exercise"]
        if (group not in ("train", "validation") or approved.get(segment, ((person, group, exercise), {}))[0]
                != (person, group, exercise)):
            raise ValueError("Pose fora da partição autorizada.")
        session = item["session"]
        if session not in videos:
            videos[session] = _native_video(source, session)
        meta = videos[session]
        pose_file = source / receipt["pose_path"] / "landmarks.npz"
        mask_file = folder / "quality/masks.npz"
        p_hash, m_hash = digest(pose_file), digest(mask_file)
        if p_hash != receipt["original_pose_npz_sha256"] or m_hash != receipt["files"]["quality/masks.npz"]["sha256"]:
            raise ValueError(f"Landmarks ou máscara divergentes em {segment}.")
        pose, masks = read_npz(pose_file), read_npz(mask_file)
        frames, pts = pose["frame_index"], pose["timestamp_msec_raw"]
        if (not np.array_equal(frames, historical["frame_index"]) or not np.array_equal(frames, masks["frame_index"])
                or not np.array_equal(pts, historical["timestamp_msec"]) or (np.diff(frames) != 1).any()
                or (pose["timestamp_source"] != "opencv_pos_msec").any() or not np.isfinite(pts).all()
                or len(pts) < 2 or (np.diff(pts) <= 0).any()):
            raise ValueError(f"Proveniência, relógio ou frames não verificáveis em {segment}.")
        for key, value in (("segment_id", segment), ("exercise", exercise), ("session", session)):
            if not np.all(pose[key] == value):
                raise ValueError(f"Identidade da pose divergente em {segment}.")
        if "participant_id" in pose and not np.all(pose["participant_id"] == person):
            raise ValueError(f"Participante da pose divergente em {segment}.")
        times = (pts - pts[0]) / 1000
        step = float(np.median(np.diff(times)))
        fps = meta["fps_reported"]
        drift = abs(times - np.arange(len(times)) / fps).max()
        if drift > .0005 + EPS or abs(fps - 30) > .001:
            raise ValueError(f"O protocolo congelado requer fonte auditada em 30 FPS para os pares, divergente em {segment}.")
        static = landmark_masks(pose["landmarks"], pose["pose_detected"])["valid_landmark"]
        if not np.array_equal(static, masks["valid_landmark"]):
            raise ValueError(f"Máscara histórica divergente da política canônica em {segment}.")
        bounds = approved.get(segment, (None, {}))[1]
        if any(first < frames[0] or last > frames[-1] for first, last in bounds.items()):
            raise ValueError("Janela congelada fora de seu segmento.")
        clips.append(Clip(segment, person, group, exercise, frames, times, pose["landmarks"],
                          static, pose["pose_detected"], historical, masks, meta["width"], meta["height"],
                          float(times[-1] + step), bounds,
                          {"landmark_sha256": p_hash, "mask_sha256": m_hash,
                           "feature_sha256": receipt["files"]["features/frame_features.npz"]["sha256"],
                           "source_max_pts_drift_ms": float(drift * 1000), "source_effective_hz": 1 / step}))
    if set(approved) - {x.segment for x in clips}:
        raise ValueError("O acervo não contém todos os alvos congelados de desenvolvimento.")
    inventory = {
        "protected": protected, "videos_on_disk": len(list((source / "data/raw/mm-fit").glob("*/*_rgb.mp4"))),
        "csv_on_disk": len(list((source / "data/raw/mm-fit").glob("*/*_labels.csv"))),
        "source_video_headers_development_only": videos,
        "reviewed_development_clips": len(clips), "development_frames": sum(len(c.frames) for c in clips),
        "pose_frames": sum(int(c.detected.sum()) for c in clips),
        "development_segments_by_group": dict(Counter(c.group for c in clips)),
        "source_pts_origin": "OpenCV POS_MSEC, PTS locais de vídeo; cadência física da captura não certificada",
        "segment_receipts": {c.segment: {**c.receipt, "group": c.group, "participant": c.participant,
                                          "exercise": c.exercise, "frames": len(c.frames)} for c in clips},
    }
    predictor = load_classifier(source / MODEL)
    if predictor.schema != make_schema():
        raise ValueError("O baseline A exige o schema congelado exato.")
    return clips, tables, predictor, inventory
