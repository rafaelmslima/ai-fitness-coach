"""Auditoria offline de janelas sob limites diferentes de contexto temporal."""

from dataclasses import dataclass

import numpy as np

from src.features.extraction import FEATURE_NAMES
from src.live_pose import _derive

WINDOW = 30
TOLERANCE = 1e-12


@dataclass
class Context:
    first: int
    stop: int
    masks: dict
    features: dict
    windows: dict
    predictions: dict


def _context(arrays, first, stop, width, height, predictor):
    sliced = {name: values[first:stop] for name, values in arrays.items()}
    masks, features, windows, names = _derive(sliced, width, height)
    eligible = [row for row, reasons in windows if not reasons]
    predictions = {}
    if eligible:
        X = np.stack([row["values"] for row in eligible])
        labels = predictor.predict(X, feature_names=names).tolist()
        predictions = {row["frame_start"]: label for row, label in zip(eligible, labels, strict=True)}
    return Context(first, stop, masks, features, {row["frame_start"]: (row, reasons) for row, reasons in windows}, predictions)


def _window_delta(original, revised, frame_start, index, names):
    before, before_reasons = original.windows[frame_start]
    after, after_reasons = revised.windows[frame_start]
    counts = {
        name: {"offline": int(a), "limited": int(b)}
        for name, a, b in zip(FEATURE_NAMES, before["valid_count"], after["valid_count"], strict=True)
        if a != b
    }
    old, new = before["values"], after["values"]
    changed = ~np.isclose(old, new, rtol=0, atol=TOLERANCE, equal_nan=True)
    columns = {
        names[i]: float(abs(old[i] - new[i])) if np.isfinite(old[i]) and np.isfinite(new[i]) else None
        for i in np.flatnonzero(changed)
    }
    a = slice(index - original.first, index - original.first + WINDOW)
    b = slice(index - revised.first, index - revised.first + WINDOW)
    masks = {
        key: int(np.count_nonzero(original.masks[key][a] != revised.masks[key][b]))
        for key in ("valid_landmark", "valid_temporal_pair_xy")
    }
    feature_masks = int(np.count_nonzero(original.features["valid"][a] != revised.features["valid"][b]))
    left, right = original.predictions.get(frame_start), revised.predictions.get(frame_start)
    return {
        "frame_start": frame_start, "frame_end": int(before["frame_end"]),
        "context_frames": [revised.first, revised.stop - 1],
        "context_anchor": revised.features["normalization"],
        "landmark_mask_disagreements": masks, "feature_mask_disagreements": feature_masks,
        "valid_count_changes": counts, "changed_columns_abs_error": columns,
        "reasons": {"offline": before_reasons, "limited": after_reasons},
        "reason_changed": before_reasons != after_reasons,
        "eligible_changed": bool(before_reasons) != bool(after_reasons),
        "predictions": {"offline": left, "limited": right},
        "prediction_changed": left is not None and right is not None and left != right,
    }


def _summarize(rows):
    return {
        "windows": len(rows),
        "windows_with_static_mask_change": sum(row["landmark_mask_disagreements"]["valid_landmark"] > 0 for row in rows),
        "windows_with_temporal_mask_change": sum(row["landmark_mask_disagreements"]["valid_temporal_pair_xy"] > 0 for row in rows),
        "windows_with_feature_mask_change": sum(row["feature_mask_disagreements"] > 0 for row in rows),
        "windows_with_coverage_change": sum(bool(row["valid_count_changes"]) for row in rows),
        "windows_with_feature_changes": sum(bool(row["changed_columns_abs_error"]) for row in rows),
        "windows_with_reason_changes": sum(row["reason_changed"] for row in rows),
        "windows_with_eligibility_change": sum(row["eligible_changed"] for row in rows),
        "windows_with_prediction_change": sum(row["prediction_changed"] for row in rows),
        "windows_predicted_in_both": sum(all(value is not None for value in row["predictions"].values()) for row in rows),
        "details": rows,
    }


def analyze_contexts(arrays, width, height, predictor):
    """Compara o mesmo traço de landmarks e as mesmas janelas, variando o contexto."""
    frames = arrays["frame_index"]
    n = len(frames)
    if not np.array_equal(frames, np.arange(n)):
        raise ValueError("A auditoria requer um bloco contínuo a partir do frame 0.")
    original = _context(arrays, 0, n, width, height, predictor)
    names = [column["name"] for column in predictor.schema["columns"]]
    starts = list(range(0, n - WINDOW + 1, WINDOW))
    modes = {
        "growing_prefix": [(0, i + WINDOW) for i in starts],
        "closed_30": [(i, i + WINDOW) for i in starts],
        "closed_60": [(i // 60 * 60, min(i // 60 * 60 + 60, n)) for i in starts],
    }
    cache = {(0, n): original}
    results = {}
    for name, intervals in modes.items():
        rows = []
        for index, (first, stop) in zip(starts, intervals, strict=True):
            if (first, stop) not in cache:
                cache[first, stop] = _context(arrays, first, stop, width, height, predictor)
            rows.append(_window_delta(original, cache[first, stop], int(frames[index]), index, names))
        results[name] = _summarize(rows)
    return {"frames": n, "offline_anchor": original.features["normalization"],
            "offline_predictions": list(original.predictions.values()), "modes": results}
