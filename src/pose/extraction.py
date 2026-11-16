"""Extração exploratória local: valores brutos separados de indicadores de qualidade.

Não classifica exercícios, não conta repetições e não aprova resultados visualmente.
"""

from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, UTC
import hashlib
from importlib.metadata import distributions
import json
import math
from pathlib import Path
import platform
from time import perf_counter

import cv2
import numpy as np

from src.data.selection import approved_segments, frame_interval
from scripts.inspect_video import open_video, read_frame
from scripts.review_alignment import project_path, validate_sources


LANDMARK_NAMES = (
    "nose", "left_eye_inner", "left_eye", "left_eye_outer", "right_eye_inner",
    "right_eye", "right_eye_outer", "left_ear", "right_ear", "mouth_left", "mouth_right",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow", "left_wrist",
    "right_wrist", "left_pinky", "right_pinky", "left_index", "right_index",
    "left_thumb", "right_thumb", "left_hip", "right_hip", "left_knee", "right_knee",
    "left_ankle", "right_ankle", "left_heel", "right_heel", "left_foot_index", "right_foot_index",
)
FIELDS = ("x", "y", "z", "visibility", "presence")
APPROVED_W16 = {
    "w16-row001": ("squats", 4045, 4164),
    "w16-row024": ("bicep_curls", 61052, 61171),
    "w16-row031": ("jumping_jacks", 76604, 76723),
}
THRESHOLD = 0.5  # Heurística descritiva, não uma medida de acurácia.


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def plan_segments(manifest):
    """Barreira desta etapa: somente os três interiores w16 aprovados no v2."""
    segments = approved_segments(manifest)
    observed = {
        s["id"]: (s["exercise"], s["video_frames"]["start"], s["video_frames"]["end"])
        for s in segments
    }
    if manifest["session"] != "w16" or observed != APPROVED_W16 or len(segments) != 3:
        raise ValueError("Esta etapa exige exatamente os três trechos w16 aprovados no v2.")
    return segments


class VideoClock:
    """Mantém PTS do backend quando compatível com o vídeo CFR auditado.

    Se inválido/repetido/regressivo ou distante > um período do nominal,
    usa índice absoluto/FPS pelo restante do trecho. Guarda o valor original.
    Arredondamento para milissegundos pode exigir previous+1, sempre sinalizado.
    """

    def __init__(self, fps):
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError("FPS inválido.")
        self.fps = fps
        self.previous_raw = None
        self.previous_used = -1
        self.fallback_reason = None

    def next(self, frame_index, raw_msec):
        if type(frame_index) is not int or frame_index < 0:
            raise ValueError("Índice de frame inválido.")
        nominal = frame_index * 1000.0 / self.fps
        valid = math.isfinite(raw_msec) and raw_msec >= 0
        if self.fallback_reason is None:
            if not valid:
                self.fallback_reason = "invalid_pts"
            elif self.previous_raw is not None and raw_msec <= self.previous_raw:
                self.fallback_reason = "repeated_or_regressive_pts"
            elif abs(raw_msec - nominal) > 1000.0 / self.fps + 1e-6:
                self.fallback_reason = "pts_inconsistent_with_audited_cfr"
        used = round(nominal if self.fallback_reason else raw_msec)
        source = "frame_index_fps" if self.fallback_reason else "opencv_pos_msec"
        reason = self.fallback_reason
        if used <= self.previous_used:
            used = self.previous_used + 1
            source += "+monotonic_guard"
            reason = reason or "millisecond_rounding_collision"
        self.previous_raw = raw_msec
        self.previous_used = used
        return used, source, reason


def segment_frames(capture, start, end):
    """Seek uma vez, seguido de leitura sequencial; ambos os limites inclusivos."""
    frame_interval({"start": start, "end": end}, int(capture.get(cv2.CAP_PROP_FRAME_COUNT)))
    frame, info = read_frame(capture, start)
    yield start, frame, info["timestamp_msec_reported"]
    for index in range(start + 1, end + 1):
        ok, frame = capture.read()
        if not ok or frame is None:
            raise ValueError(f"Falha de leitura no frame {index}.")
        if abs(capture.get(cv2.CAP_PROP_POS_FRAMES) - (index + 1)) > 0.1:
            raise ValueError(f"Posição inesperada no frame {index}.")
        yield index, frame, float(capture.get(cv2.CAP_PROP_POS_MSEC))


def to_rgb(bgr):
    if bgr.dtype != np.uint8 or bgr.ndim != 3 or bgr.shape[2] != 3:
        raise ValueError("Esperado frame BGR uint8 com três canais.")
    return np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def result_arrays(result):
    """NaN representa campo não fornecido. Não filtra ou limita valores da API."""
    normalized = np.full((33, 5), np.nan, dtype=np.float64)
    world = np.full((33, 5), np.nan, dtype=np.float64)
    for poses, target in ((result.pose_landmarks, normalized), (result.pose_world_landmarks, world)):
        if len(poses) > 1 or (poses and len(poses[0]) != 33):
            raise ValueError("Esquema inesperado: num_poses=1 e 33 landmarks exigidos.")
        if poses:
            for i, landmark in enumerate(poses[0]):
                for j, field in enumerate(FIELDS):
                    value = getattr(landmark, field, None)
                    if value is not None:
                        target[i, j] = value
    if not result.pose_landmarks and result.pose_world_landmarks:
        raise ValueError("Landmarks mundiais sem pose normalizada.")
    return bool(result.pose_landmarks), normalized, world


def quality_masks(landmarks, detected):
    finite_xy = np.isfinite(landmarks[..., :2]).all(axis=-1)
    in_frame = finite_xy & (landmarks[..., :2] >= 0).all(axis=-1) & (landmarks[..., :2] <= 1).all(axis=-1)
    score_available = np.isfinite(landmarks[..., 3:5])
    low_visibility = score_available[..., 0] & (landmarks[..., 3] < THRESHOLD)
    low_presence = score_available[..., 1] & (landmarks[..., 4] < THRESHOLD)
    usable_for_overlay = (in_frame & score_available.all(axis=-1)
                          & ~low_visibility & ~low_presence & np.asarray(detected)[..., None])
    return {"in_frame_xy": in_frame, "score_available": score_available,
            "low_visibility": low_visibility, "low_presence": low_presence,
            "usable_for_overlay": usable_for_overlay}


def validate_arrays(arrays, start, end):
    n = end - start + 1
    if not np.array_equal(arrays["frame_index"], np.arange(start, end + 1)):
        raise ValueError("Índices/contagem de frames divergentes.")
    for key in ("landmarks", "world_landmarks"):
        if arrays[key].shape != (n, 33, 5):
            raise ValueError("Esquema numérico inválido.")
        if not np.isnan(arrays[key][~arrays["pose_detected"]]).all():
            raise ValueError("Coordenadas preenchidas indevidamente em frame sem pose.")
    if arrays["pose_detected"].shape != (n,) or arrays["pose_detected"].dtype != np.bool_:
        raise ValueError("Máscara de detecção inválida.")
    if arrays["timestamp_ms"].shape != (n,) or not np.all(np.diff(arrays["timestamp_ms"]) > 0):
        raise ValueError("Timestamps devem ser estritamente crescentes.")
    for key in ("session", "segment_id", "exercise", "timestamp_source", "timestamp_msec_raw", "timestamp_fallback_reason"):
        if arrays[key].shape != (n,):
            raise ValueError(f"Dimensão inválida: {key}.")
    if any(a.dtype.hasobject for a in arrays.values()):
        raise ValueError("NPZ não deve conter objetos/pickle.")


@contextmanager
def mediapipe_detector(model_path):
    import mediapipe as mp
    options = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path), delegate=mp.tasks.BaseOptions.Delegate.CPU),
        running_mode=mp.tasks.vision.RunningMode.VIDEO, num_poses=1,
        min_pose_detection_confidence=0.5, min_pose_presence_confidence=0.5,
        min_tracking_confidence=0.5, output_segmentation_masks=False,
    )
    with mp.tasks.vision.PoseLandmarker.create_from_options(options) as landmarker:
        def detect(rgb, timestamp):
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            return landmarker.detect_for_video(image, timestamp)
        yield detect


def draw_overlay(bgr, landmarks, detected, connections, label):
    preview = cv2.resize(bgr, (640, 360))
    masks = quality_masks(landmarks, detected)
    points = {}
    for i in range(33):
        if masks["in_frame_xy"][i]:
            point = (round(float(landmarks[i, 0]) * 639), round(float(landmarks[i, 1]) * 359))
            points[i] = point
    for a, b in connections:
        if masks["usable_for_overlay"][a] and masks["usable_for_overlay"][b]:
            cv2.line(preview, points[a], points[b], (60, 220, 60), 2, cv2.LINE_AA)
    for i, point in points.items():
        color = (60, 220, 60) if masks["usable_for_overlay"][i] else (0, 165, 255)
        cv2.circle(preview, point, 3, color, -1, cv2.LINE_AA)
    # Legendas FORA da imagem: não encobrir cabeça/mãos durante a revisão.
    canvas = np.full((408, 640, 3), 20, dtype=np.uint8)
    canvas[48:] = preview
    cv2.putText(canvas, label, (8, 17), cv2.FONT_HERSHEY_SIMPLEX, .43, (255, 255, 255), 1)
    cv2.putText(canvas, 'green: scores >=0.5 | orange: low/missing score | human review pending',
                (8, 34), cv2.FONT_HERSHEY_SIMPLEX, .38, (255, 255, 255), 1)
    return canvas


def temporal_sheet(previews, indices, timestamps):
    """Amostras distribuídas no tempo reduzem a chance de mostrar só a mesma fase."""
    offsets = np.linspace(0, len(previews) - 1, min(12, len(previews)), dtype=int)
    tiles = []
    for offset in offsets:
        height = round(previews[offset].shape[0] / 2)
        tile = np.zeros((height + 24, 320, 3), dtype=np.uint8)
        tile[:height] = cv2.resize(previews[offset], (320, height))
        cv2.putText(tile, f'frame {indices[offset]} | {timestamps[offset]} ms', (5, height + 16),
                    cv2.FONT_HERSHEY_SIMPLEX, .43, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(tile)
    while len(tiles) % 4:
        tiles.append(np.zeros_like(tiles[0]))
    return np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)])


def summarize_quality(arrays):
    lm, detected = arrays["landmarks"], arrays["pose_detected"]
    masks = quality_masks(lm, detected)
    joints = {}
    for i, name in enumerate(LANDMARK_NAMES):
        values = lm[:, i, 3]
        finite = values[np.isfinite(values)]
        pres = lm[:, i, 4]
        finite_pres = pres[np.isfinite(pres)]
        joints[name] = {
            "visibility_min": float(finite.min()) if finite.size else None,
            "visibility_mean": float(finite.mean()) if finite.size else None,
            "visibility_median": float(np.median(finite)) if finite.size else None,
            "presence_min": float(finite_pres.min()) if finite_pres.size else None,
            "low_visibility_frames": int(masks["low_visibility"][:, i].sum()),
            "low_presence_frames": int(masks["low_presence"][:, i].sum()),
            "visibility_not_provided_frames": int((~masks["score_available"][:, i, 0]).sum()),
            "presence_not_provided_frames": int((~masks["score_available"][:, i, 1]).sum()),
            "outside_image_frames": int((detected & ~masks["in_frame_xy"][:, i]).sum()),
        }
    problematic = (~masks["usable_for_overlay"]).sum(axis=1)
    order = sorted(range(len(detected)), key=lambda i: (-int(problematic[i]), i))
    examples = [int(arrays["frame_index"][i]) for i in order[:3] if problematic[i] > 0]
    return {"frames_processed": len(detected), "frames_with_pose": int(detected.sum()),
            "frames_without_pose": int((~detected).sum()),
            "detection_percent": float(100 * detected.mean()),
            "low_score_threshold": THRESHOLD, "joints": joints,
            "problem_example_frame_indices": examples,
            "frames_with_any_low_visibility": int(masks["low_visibility"].any(axis=1).sum()),
            "frames_with_any_low_presence": int(masks["low_presence"].any(axis=1).sum()),
            "frames_with_any_outside_image_point": int((detected & ~masks["in_frame_xy"].all(axis=1)).sum()),
            "interpretation": "Detection and scores are not accuracy; visual human review pending."}


def extract_segment(video_path, segment, output, fps, detector_factory, model_path, connections,
                    *, participant_id=None, preview_container="mp4"):
    """Ponto de injeção do detector permite testes sem modelo ou rede."""
    if participant_id is not None and (type(participant_id) is not int or participant_id < 0):
        raise ValueError("Participante deve ser inteiro não negativo.")
    if preview_container not in ("mp4", "webm"):
        raise ValueError("Contêiner de prévia deve ser mp4 ou webm.")
    started = perf_counter()
    start, end = frame_interval(segment["video_frames"])
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    clock = VideoClock(fps)
    rows, normalized, world, detected, previews = [], [], [], [], []
    inference_seconds = 0.0
    preview_path = output / f"overlay.{preview_container}"
    if preview_container == "webm":
        from src.reporting.review_media import browser_writer
        writer = browser_writer(preview_path, fps, (640, 408))
    else:
        writer = cv2.VideoWriter(str(preview_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (640, 408))
    if not writer.isOpened():
        writer.release()
        raise ValueError("Não foi possível criar a prévia mp4v.")
    try:
        with (output / "raw_results.jsonl").open("x", encoding="utf-8") as raw_stream:
            with open_video(video_path) as capture, detector_factory(model_path) as detect:
                for index, bgr, raw_msec in segment_frames(capture, start, end):
                    timestamp, source, reason = clock.next(index, raw_msec)
                    before = perf_counter()
                    result = detect(to_rgb(bgr), timestamp)
                    inference_seconds += perf_counter() - before
                    has_pose, lm, wlm = result_arrays(result)
                    row = {"session": segment["session"], "segment_id": segment["id"], "exercise": segment["exercise"],
                           "frame_index": index, "timestamp_msec_raw": raw_msec if math.isfinite(raw_msec) else None,
                           "timestamp_ms": timestamp, "timestamp_source": source, "timestamp_fallback_reason": reason,
                           "pose_detected": has_pose}
                    if participant_id is not None:
                        row["participant_id"] = participant_id
                    # asdict mantém todos os campos retornados pela API, inclusive None.
                    raw_stream.write(json.dumps({**row, "result": asdict(result)}, allow_nan=False) + "\n")
                    rows.append(row)
                    normalized.append(lm)
                    world.append(wlm)
                    detected.append(has_pose)
                    preview = draw_overlay(bgr, lm, has_pose, connections,
                                           f'{segment["id"]} {segment["exercise"]} frame={index} t={timestamp}ms pose={has_pose}')
                    writer.write(preview)
                    previews.append(preview)
    finally:
        writer.release()
    arrays = {
        key: np.asarray([row[key] if row[key] is not None else (np.nan if key == "timestamp_msec_raw" else "") for row in rows])
        for key in ("frame_index", "timestamp_msec_raw", "timestamp_ms", "timestamp_source", "timestamp_fallback_reason",
                    "session", "segment_id", "exercise")
    }
    arrays.update(pose_detected=np.asarray(detected, dtype=bool), landmarks=np.asarray(normalized), world_landmarks=np.asarray(world))
    if participant_id is not None:
        arrays["participant_id"] = np.full(len(rows), participant_id, dtype=np.int64)
    arrays.update(quality_masks(arrays["landmarks"], arrays["pose_detected"]))
    validate_arrays(arrays, start, end)
    with (output / "landmarks.npz").open("xb") as stream:
        np.savez_compressed(stream, **arrays)
    quality = summarize_quality(arrays)
    examples = sorted(set([start, (start + end) // 2, end] + quality["problem_example_frame_indices"]))
    tiles = []
    for index in examples:
        image = previews[index - start]
        if not cv2.imwrite(str(output / f"frame_{index}.jpg"), image):
            raise ValueError("Falha ao salvar imagem de revisão.")
        tiles.append(image)
    if not cv2.imwrite(str(output / "review.jpg"), np.vstack(tiles)):
        raise ValueError("Falha ao salvar folha de revisão.")
    if not cv2.imwrite(str(output / "temporal_review.jpg"), temporal_sheet(previews, arrays["frame_index"], arrays["timestamp_ms"])):
        raise ValueError("Falha ao salvar folha temporal.")
    # Valida também a prévia efetivamente gravada, não só o writer.
    with open_video(preview_path) as capture:
        preview_frames = 0
        while capture.read()[0]:
            preview_frames += 1
    if preview_frames != end - start + 1:
        raise ValueError("Contagem de frames da prévia divergente.")
    metadata = {"schema_version": 1, "segment": segment, "selection_is_complete_series": False,
                "selection_repetitions": None, "landmark_names": LANDMARK_NAMES, "coordinate_fields": FIELDS,
                "quality": quality, "preview_review_status": "pending_human",
                "example_frame_indices": examples, "preview_decoded_frames": preview_frames,
                "preview_format": {"width": 640, "height": 408, "image_height": 360, "header_height": 48,
                                   "fps": fps, "audio": False, "codec": "VP8" if preview_container == "webm" else "mp4v"},
                "timestamps": {"strategy": "Audited CFR PTS -> round(ms); latched absolute frame/FPS fallback; explicit monotonic guard.",
                               "sources_counts": {str(s): int((arrays["timestamp_source"] == s).sum()) for s in np.unique(arrays["timestamp_source"])},
                               "first_ms": int(arrays["timestamp_ms"][0]), "last_ms": int(arrays["timestamp_ms"][-1])},
                "timing": {"inference_seconds": inference_seconds, "segment_total_seconds": perf_counter() - started},
                "files": {p.name: {"size_bytes": p.stat().st_size, "sha256": sha256(p)} for p in output.iterdir() if p.is_file()}}
    if participant_id is not None:
        metadata["participant_id"] = participant_id
    write_json(output / "metadata.json", metadata)
    return metadata


def run_extraction(root, manifest_path, model_receipt_path, output_path):
    root = Path(root).resolve()
    manifest_path = project_path(root, manifest_path)
    model_receipt_path = project_path(root, model_receipt_path)
    output = project_path(root, output_path)
    processed = (root / "data/processed").resolve()
    if output == processed or not output.is_relative_to(processed) or output.exists():
        raise ValueError("Use uma pasta NOVA dentro de data/processed; nenhuma saída será sobrescrita.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    segments = plan_segments(manifest)
    source_validation = validate_sources(manifest, root)
    receipt = json.loads(model_receipt_path.read_text(encoding="utf-8"))
    if receipt["source_url"] != "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task":
        raise ValueError("Origem do modelo não corresponde à fonte oficial documentada nesta etapa.")
    model = project_path(root, receipt["local_path"])
    if model.stat().st_size != receipt["size_bytes"] or sha256(model) != receipt["sha256"]:
        raise ValueError("Integridade do modelo divergente do recibo.")
    video = project_path(root, manifest["sources"]["video"]["path"])
    protected = set((root / "data/raw/mm-fit").glob("*/*_labels.csv")) | {
        video, manifest_path, root / "docs/manifests/w16_selection_v1.json", model, model_receipt_path}
    before_hashes = {p.relative_to(root).as_posix(): sha256(p) for p in sorted(protected)}
    from mediapipe.tasks.python.vision import PoseLandmarksConnections
    connections = [(c.start, c.end) for c in PoseLandmarksConnections.POSE_LANDMARKS]
    output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    write_json(output / "run_started.json", {"started_at_utc": datetime.now(UTC).isoformat(), "input_sha256": before_hashes})
    results = []
    for segment in segments:
        print(f'Processing {segment["id"]}: {segment["video_frames"]}', flush=True)
        results.append(extract_segment(video, segment, output / segment["id"], manifest["sources"]["video"]["fps"],
                                       mediapipe_detector, model, connections))
    after_hashes = {name: sha256(root / name) for name in before_hashes}
    if before_hashes != after_hashes:
        raise ValueError("Um arquivo protegido mudou durante a execução; resultado não validado.")
    report = {"schema_version": 1, "completed_at_utc": datetime.now(UTC).isoformat(),
              "manifest_path": manifest_path.relative_to(root).as_posix(), "source_validation": source_validation,
              "input_sha256_before": before_hashes, "input_sha256_after": after_hashes,
              "protected_inputs_unchanged": True, "model": receipt,
              "settings": {"running_mode": "VIDEO", "num_poses": 1, "delegate": "CPU", "tracking_reset_per_segment": True,
                           "detection_confidence": .5, "presence_confidence": .5, "tracking_confidence": .5, "segmentation_masks": False},
              "environment": {"python": platform.python_version(), "platform": platform.platform(), "opencv_runtime": cv2.__version__,
                              "packages": dict(sorted((d.metadata["Name"], d.version) for d in distributions()))},
              "segments": results, "frames_processed": sum(r["quality"]["frames_processed"] for r in results),
              "elapsed_seconds_including_post_hash": perf_counter() - started,
              "visual_review_status": "pending_human", "training_performed": False}
    write_json(output / "run_metadata.json", report)
    return report
