"""Registra os diagnósticos da análise HTTP sem guardar o vídeo ou as poses."""

from collections import Counter
from datetime import UTC, datetime
import json
from logging import Logger
from pathlib import Path
from statistics import median
from threading import Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.pipeline.real_analysis import AnalysisDiagnostics


LOG_PATH = Path(__file__).resolve().parents[2] / ".local" / "logs" / "analyses.jsonl"
MAX_LOG_BYTES = 5 * 1024 * 1024
_file_lock = Lock()


def record_analysis(details: "AnalysisDiagnostics", *, logger: Logger) -> None:
    classification = details.classification
    metadata = classification.metadata
    video = metadata.get("video", {})
    resampling = metadata.get("resampling")
    measured_fps = None
    if isinstance(resampling, dict):
        measured_fps = resampling.get("measured_fps")
        constant = resampling.get("constant")
    else:
        times = classification.arrays.get("timestamp_msec_raw", [])
        if len(times) > 1:
            interval = median(float(after - before) for before, after in zip(times, times[1:]))
            if interval > 0:
                measured_fps = 1000 / interval
        constant = True if measured_fps is not None else None
    count = details.counting
    result = details.result
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "status": result.status,
        "error_code": result.message.partition("]")[0][1:] if result.status == "error" else None,
        "exercise": result.exercise,
        "input": {
            "duration_seconds": result.duration_seconds,
            "measured_fps": measured_fps,
            "constant": constant,
            "width": video.get("decoded_width", video.get("width")),
            "height": video.get("decoded_height", video.get("height")),
            "pose_input_width": video.get("pose_input_width"),
            "pose_input_height": video.get("pose_input_height"),
        },
        "resampling": resampling,
        "windows": {
            "total": len(classification.windows),
            "eligible": sum(window["eligible"] for window in classification.windows),
            "votes": classification.votes,
            "agreement": classification.agreement,
            "exclusion_reasons": dict(Counter(reason for window in classification.windows for reason in window["reasons"])),
        },
        "counting": None if count is None else {
            "status": count.status,
            "repetitions": count.repetitions,
            "motion_mode": count.motion_mode,
            "per_arm": count.per_arm,
            "issues": count.diagnostics["summary"]["inconclusive_reasons"],
            "short_curl_forearm": details.short_curl_forearm,
        },
        "technical_warnings": details.technical_warnings,
        "timings_seconds": {
            **metadata.get("timings_seconds", {}),
            **details.timings_seconds,
        },
    }
    try:
        line = json.dumps(record, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        logger.warning("Não foi possível serializar os diagnósticos desta análise.")
        return
    logger.info("%s", line)
    encoded = (line + "\n").encode("utf-8")
    try:
        with _file_lock:
            LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            if LOG_PATH.exists() and LOG_PATH.stat().st_size + len(encoded) > MAX_LOG_BYTES:
                LOG_PATH.replace(LOG_PATH.with_suffix(".jsonl.1"))
            with LOG_PATH.open("ab") as file:
                file.write(encoded)
    except OSError:
        logger.warning("Não foi possível gravar os diagnósticos no arquivo local.")
