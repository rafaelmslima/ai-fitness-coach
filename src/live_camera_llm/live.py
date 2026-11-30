"""Captura de webcam e extração das mesmas features usadas pelo modelo v1."""

from collections import deque

import cv2
import numpy as np

from src.features.extraction import AGGREGATIONS, FEATURE_NAMES, aggregate_windows
from src.models.video_engine import build_features
from src.pose.extraction import mediapipe_detector, result_arrays, to_rgb


class LiveFeatureBuffer:
    def __init__(self, window_frames=30):
        if window_frames != 30:
            raise ValueError("Esta versão exige janelas de 30 frames.")
        self.window_frames = window_frames
        self.frames = deque(maxlen=window_frames)

    def add(self, frame):
        if frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("Frame esperado como BGR uint8 (H,W,3).")
        self.frames.append(frame.copy())

    def is_ready(self):
        return len(self.frames) == self.window_frames


def extract_window(buffer, detector, fps=30):
    if not buffer.is_ready():
        return None
    frames = list(buffer.frames)
    height, width = frames[0].shape[:2]
    normalized, world, detected = [], [], []
    timestamps = np.arange(len(frames), dtype=np.int64) * (1000 // fps)
    for timestamp, bgr in zip(timestamps, frames):
        if bgr.shape[:2] != (height, width):
            raise ValueError("Dimensão da câmera mudou durante a janela.")
        pose, lm, wlm = result_arrays(detector(to_rgb(bgr), int(timestamp)))
        normalized.append(lm); world.append(wlm); detected.append(pose)
    arrays = {
        "landmarks": np.asarray(normalized), "world_landmarks": np.asarray(world),
        "pose_detected": np.asarray(detected, dtype=bool),
        "frame_index": np.arange(buffer.window_frames, dtype=np.int64),
        "timestamp_ms": timestamps,
        "timestamp_msec_raw": timestamps.astype(np.float64),
    }
    _, _, features, aggregate, _ = build_features(arrays, width, height)
    if not aggregate["rows"]:
        return None
    row = aggregate["rows"][0]
    if not row["valid"].all() or not np.isfinite(row["values"]).all():
        return None
    names = [f"{name}__{stat}" for name in FEATURE_NAMES for stat in AGGREGATIONS]
    return names, row["values"].astype(float)


def classify_live_feature_window(feature_names, values, llm_client):
    return llm_client.classify(feature_names, values)
