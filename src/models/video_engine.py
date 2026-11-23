"""RA-03: inferência local em MP4 CFR/30 FPS, sem rótulos ou treinamento."""

from collections import Counter
from dataclasses import asdict, dataclass, field
from importlib.metadata import version
import math
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from scripts.inspect_video import inspect_video, open_video
from src.data.acquisition import digest
from src.data.processing_run import check_model
from src.data.supervised_processing import motion_review
from src.features.extraction import (GeometryPolicy, aggregate_windows, compute_frame_features)
from src.models.inference import load_classifier, make_schema
from src.pipeline.contract import AnalysisResult
from src.pose.extraction import VideoClock, mediapipe_detector, result_arrays, to_rgb
from src.pose.quality import QualityPolicy, analyze_arrays

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = ROOT / "models/stage5_1/rf_v1"
CLASSES = ("squats", "bicep_curls", "jumping_jacks")
FPS = 30.0
FPS_TOLERANCE = .001  # Tolerância de metadados, não limiar de acurácia.
PTS_TOLERANCE_MS = .5  # Quantização; não aceita VFR material ou PTS inventado.


class VideoInputError(ValueError):
    def __init__(self, code, message, processed_frames=0):
        super().__init__(message)
        self.code, self.processed_frames = code, processed_frames


@dataclass
class VideoClassification:
    result: AnalysisResult
    windows: list[dict] = field(default_factory=list)
    votes: dict = field(default_factory=dict)
    agreement: float | None = None
    metadata: dict = field(default_factory=dict)
    arrays: dict = field(default_factory=dict, repr=False)

    def to_dict(self):
        """Resumo JSON estrito; arrays brutos/NaN ficam separados para NPZ."""
        return {"result": asdict(self.result), "windows": self.windows, "votes": self.votes,
                "agreement": self.agreement, "metadata": self.metadata}


def majority_vote(predictions):
    if any(p not in CLASSES for p in predictions):
        raise ValueError("Classe desconhecida retornada pelo classificador.")
    votes = {c: int(Counter(predictions).get(c, 0)) for c in CLASSES}
    total = len(predictions)
    if not total:
        return {"exercise": None, "votes": votes, "agreement": None, "reason": "NO_ELIGIBLE_WINDOWS", "divergent": False}
    top = max(votes.values())
    leaders = [c for c, n in votes.items() if n == top]
    reason = "TIED_VOTES" if len(leaders) > 1 else ("NO_STRICT_MAJORITY" if 2 * top <= total else None)
    return {"exercise": leaders[0] if reason is None else None, "votes": votes,
            "agreement": top / total, "reason": reason, "divergent": top != total}


def check_timestamp(index, raw, first, previous, fps):
    if not math.isfinite(raw) or raw < 0 or (previous is not None and raw <= previous):
        raise VideoInputError("UNRELIABLE_TIMESTAMPS", "PTS ausente, repetido ou regressivo; nenhuma reamostragem aplicada.", index)
    origin = raw if first is None else first
    nominal = index * 1000 / fps
    if abs((raw - origin) - nominal) > PTS_TOLERANCE_MS:
        raise VideoInputError("UNSUPPORTED_TIMING", "Timestamps não seguem o CFR/30 FPS compatível com o modelo.", index)
    return origin


def read_poses(path, metadata, pose_model, detector_factory=mediapipe_detector):
    """Leitura sequencial; índice absoluto no MP4 recebido e PTS original preservados."""
    normalized, world, detected, raw_times, timestamps = [], [], [], [], []
    first, previous = None, None
    clock = VideoClock(metadata["fps_reported"])
    with open_video(path) as capture, detector_factory(pose_model) as detect:
        while True:
            ok, bgr = capture.read()
            if not ok:
                break
            i = len(normalized)
            if bgr.shape[:2] != (metadata["height"], metadata["width"]):
                raise VideoInputError("INVALID_VIDEO", "Resolução muda durante o vídeo.", i)
            if abs(capture.get(cv2.CAP_PROP_POS_FRAMES) - (i + 1)) > .1:
                raise VideoInputError("INVALID_VIDEO", "Decodificador não preservou a sequência de frames.", i)
            raw = float(capture.get(cv2.CAP_PROP_POS_MSEC))
            first = check_timestamp(i, raw, first, previous, metadata["fps_reported"])
            timestamp, source, _ = clock.next(i, raw - first)
            if source != "opencv_pos_msec":
                raise VideoInputError("UNRELIABLE_TIMESTAMPS", "Fallback de tempo necessário; entrada recusada nesta versão.", i)
            pose, lm, wlm = result_arrays(detect(to_rgb(bgr), timestamp))
            normalized.append(lm); world.append(wlm); detected.append(pose)
            raw_times.append(raw); timestamps.append(timestamp); previous = raw
    n = len(normalized)
    if n == 0 or n != metadata["frame_count_reported"]:
        raise VideoInputError("INVALID_VIDEO", "Vídeo vazio/truncado ou contagem decodificada divergente.", n)
    arrays = {"landmarks": np.asarray(normalized), "world_landmarks": np.asarray(world),
              "pose_detected": np.asarray(detected, dtype=bool), "frame_index": np.arange(n, dtype=np.int64),
              "timestamp_msec_raw": np.asarray(raw_times), "timestamp_ms": np.asarray(timestamps, dtype=np.int64)}
    return arrays


def build_features(arrays, width, height):
    quality, masks, motion = analyze_arrays(arrays, width, height, QualityPolicy())
    computed = compute_frame_features(arrays["landmarks"][..., :2], masks["valid_landmark"],
        masks["valid_temporal_pair_xy"], arrays["frame_index"], motion["time_ms"], width, height, GeometryPolicy())
    aggregate = aggregate_windows(computed["values"], computed["valid"], arrays["frame_index"], motion["time_ms"], 30, 30, .8)
    table = {"values": np.asarray([r["values"] for r in aggregate["rows"]]).reshape(-1, 36),
             "frame_start": np.asarray([r["frame_start"] for r in aggregate["rows"]], dtype=np.int64),
             "frame_end": np.asarray([r["frame_end"] for r in aggregate["rows"]], dtype=np.int64)}
    labels = motion_review(arrays, masks, motion["time_ms"], computed["normalization"], width, height, table)
    return quality, masks, computed, aggregate, labels


def load_assets(model_dir):
    predictor = load_classifier(model_dir)
    # Além dos nomes, congela unidades, janela e métodos: não aceitar um esquema parcialmente diferente.
    if predictor.schema != make_schema() or set(predictor.estimator.classes_) != set(CLASSES):
        raise ValueError("Esquema ou classes incompatíveis com o motor.")
    if version("mediapipe") != "1.2.3":
        raise ValueError("MediaPipe deve ser a versão 1.2.3 usada na extração validada.")
    pose_receipt, pose_model = check_model(ROOT)
    return predictor, pose_receipt, pose_model


def classify_video(video_path: str, *, model_dir=DEFAULT_MODEL) -> VideoClassification:
    """MP4 local confiável -> diagnóstico por janela + AnalysisResult (sem contador).

    model_dir é configuração confiável do servidor, nunca parâmetro de upload.
    Não modifica a entrada, não carrega CSV, não treina e não escreve arquivos.
    """
    if not isinstance(video_path, str):
        raise TypeError("video_path deve ser str")
    started = perf_counter()
    timings = {}
    metadata = {"engine": "RA-03-v1", "supported_classes": list(CLASSES),
                "window_frames": 30, "stride_frames": 30, "nominal_window_seconds": 1.0,
                "minimum_feature_coverage": .8, "resampling": "none; only CFR 30 FPS",
                "confidence_policy": "None; agreement is a vote fraction, not calibrated confidence",
                "tracking_reset": "once per input video; causal torso reference from first valid frame",
                "minimum_eligible_windows": 1, "minimum_note": "structural minimum only, not an empirically validated confidence threshold",
                "timings_seconds": timings}
    def failure(code, message, processed=0):
        timings["total"] = perf_counter() - started
        return VideoClassification(AnalysisResult(status="error", message=f"[{code}] {message}",
                                   processed_frames=int(processed)), metadata=metadata)
    if not video_path.strip() or "://" in video_path:
        return failure("INVALID_PATH", "Informe um caminho local de MP4, não uma URL.")
    path = Path(video_path)
    if path.suffix.lower() != ".mp4" or not path.is_file():
        return failure("INVALID_VIDEO", "MP4 local inexistente ou extensão incompatível.")
    try:
        info = inspect_video(path)
    except (OSError, ValueError, cv2.error):
        return failure("INVALID_VIDEO", "Não foi possível abrir ou ler os metadados do MP4.")
    timings["video_validation"] = perf_counter() - started
    metadata["video"] = {k: info[k] for k in ("fps_reported", "frame_count_reported", "width", "height", "duration_nominal_seconds")}
    if not math.isclose(info["fps_reported"], FPS, rel_tol=0, abs_tol=FPS_TOLERANCE):
        return failure("UNSUPPORTED_FPS", f"Modelo exige 30 FPS CFR; entrada informa {info['fps_reported']:.6g} FPS. Não foi reamostrada.")
    assets_started = perf_counter()
    try:
        predictor, pose_receipt, pose_model = load_assets(Path(model_dir))
    except (OSError, ValueError, KeyError, ImportError):
        return failure("MODEL_UNAVAILABLE", "Bundle/SDK local ausente, incompatível ou com hash divergente.")
    metadata["artifacts"] = {"classifier_sha256": digest(Path(model_dir) / "random_forest.joblib"),
                             "schema_sha256": digest(Path(model_dir) / "feature_schema.json"),
                             "pose_model_sha256": pose_receipt["sha256"]}
    metadata["packages"] = {p: version(p) for p in ("mediapipe", "numpy", "opencv-contrib-python", "scikit-learn", "joblib")}
    timings["artifacts"] = perf_counter() - assets_started
    poses_started = perf_counter()
    try:
        arrays = read_poses(path, info, pose_model)
    except VideoInputError as error:
        return failure(error.code, str(error), error.processed_frames)
    except (OSError, cv2.error):
        return failure("INVALID_VIDEO", "Falha durante decodificação do vídeo.")
    except RuntimeError:
        return failure("POSE_FAILURE", "Falha do SDK de pose; nenhuma classe foi produzida.")
    timings["decode_and_pose"] = perf_counter() - poses_started
    features_started = perf_counter()
    n = len(arrays["frame_index"])
    quality, masks, features, aggregate, label_review = build_features(arrays, info["width"], info["height"])
    duration = float((arrays["timestamp_msec_raw"][-1] - arrays["timestamp_msec_raw"][0]) / 1000 + 1 / info["fps_reported"])
    windows, eligible_offsets = [], []
    for i, (row, event) in enumerate(zip(aggregate["rows"], label_review["windows"])):
        reasons = list(event["reasons"])
        if not row["valid"].all() or not np.isfinite(row["values"]).all():
            reasons.append("incomplete_features")
        eligible = not reasons
        if eligible:
            eligible_offsets.append(i)
        windows.append({"frame_start": row["frame_start"], "frame_end": row["frame_end"],
            "timestamp_start_msec": row["timestamp_start_msec"], "timestamp_end_msec": row["timestamp_end_msec"],
            "observed_span_seconds": (row["timestamp_end_msec"] - row["timestamp_start_msec"]) / 1000,
            "nominal_duration_seconds": 1.0, "eligible": eligible, "prediction": None, "reasons": reasons,
            "coverage": row["coverage"].tolist(), "valid_counts": row["valid_count"].tolist(),
            "features": [float(x) if math.isfinite(x) else None for x in row["values"]], "valid": row["valid"].tolist()})
    timings["quality_and_features"] = perf_counter() - features_started
    voting_started = perf_counter()
    if eligible_offsets:
        X = np.stack([aggregate["rows"][i]["values"] for i in eligible_offsets])
        predictions = predictor.predict(X, feature_names=aggregate["feature_names"]).tolist()
        for i, predicted in zip(eligible_offsets, predictions):
            windows[i]["prediction"] = predicted
    else:
        predictions = []
    vote = majority_vote(predictions)
    timings["prediction_and_voting"] = perf_counter() - voting_started
    warnings = ["[CLOSED_SET] Somente três exercícios; repouso e movimentos desconhecidos não são classes reconhecidas.",
                "[QUALITATIVE_LIMIT] Previsão e concordância não comprovam execução correta ou precisão biomecânica."]
    if len(predictions) == 1:
        warnings.append("[SINGLE_WINDOW] Apenas uma janela elegível; evidência temporal limitada.")
    if len(predictions) < len(windows):
        warnings.append(f"[WINDOWS_EXCLUDED] {len(windows) - len(predictions)} janelas não receberam previsão; consulte os motivos.")
    if vote["divergent"]:
        warnings.append("[DIVERGENT_VOTES] Há previsões de classes diferentes; verificar possível mistura de exercícios/qualidade.")
    if aggregate["uncovered_frames"]:
        warnings.append("[PARTIAL_TAIL] Frames finais insuficientes para uma janela foram preservados sem previsão.")
    metadata.update(frames_decoded=n, frames_with_pose=int(arrays["pose_detected"].sum()),
        total_windows=len(windows), eligible_windows=len(predictions),
        eligible_fraction=len(predictions) / len(windows) if windows else 0.0,
        time_source="original OpenCV PTS; MediaPipe timestamps shifted by first PTS only; no FPS fallback",
        pts_origin_msec=float(arrays["timestamp_msec_raw"][0]),
        normalization=features["normalization"], uncovered_frames=aggregate["uncovered_frames"],
        quality=quality, voting_reason=vote["reason"])
    success = vote["exercise"] is not None
    result = AnalysisResult(status="success" if success else "error", exercise=vote["exercise"],
        message="Classe obtida por maioria estrita das janelas elegíveis." if success else f"[{vote['reason']}] Resultado inconclusivo; não foi atribuída uma classe ao vídeo.",
        repetitions=None, confidence=None, warnings=warnings, duration_seconds=duration, processed_frames=n)
    diagnostic_arrays = {**arrays, **{f"mask_{k}": v for k, v in masks.items()},
        "frame_features": features["values"], "frame_features_valid": features["valid"],
        "window_features": np.asarray([r["values"] for r in aggregate["rows"]]).reshape(-1, 36),
        "window_features_valid": np.asarray([r["valid"] for r in aggregate["rows"]], dtype=bool).reshape(-1, 36),
        "feature_names": np.asarray(aggregate["feature_names"])}
    timings["total"] = perf_counter() - started
    return VideoClassification(result, windows, vote["votes"], vote["agreement"], metadata, diagnostic_arrays)
