"""Detector de repouso por quantidade de movimento (regra calibrável, não é classe do RF).

Uma janela curta de poses é "parada" quando quase nenhuma articulação principal se move.
O Random Forest de exercícios não é alterado; ele só é consultado nos trechos em movimento.
O limiar vem da calibração em `models/rest_detector_v1.json` (participantes de
treino do MM-Fit; nunca os participantes 4, 7 e 9).
"""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "models" / "rest_detector_v1.json"
# Ombros, cotovelos, punhos, quadris, joelhos e tornozelos (índices MediaPipe).
MAIN_JOINTS = (11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)


@dataclass(frozen=True)
class RestConfig:
    threshold: float = 0.018  # calibrado (models/rest_detector_v1.json), em comprimentos de tronco
    window_seconds: float = 1.0
    enter_rest_seconds: float = 2.0
    exit_rest_seconds: float = 0.7
    min_visibility: float = 0.5
    min_valid_fraction: float = 0.5
    min_joints: int = 4


def load_config(path: Path = DEFAULT_CONFIG) -> RestConfig:
    """Lê os campos conhecidos do JSON calibrado; sem arquivo, usa os valores provisórios."""
    if not Path(path).is_file():
        return RestConfig()
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    known = {f.name for f in fields(RestConfig)}
    return RestConfig(**{k: v for k, v in data.items() if k in known})


def motion_score(landmarks: np.ndarray, width: int, height: int, config: RestConfig = RestConfig()) -> float | None:
    """Movimento de uma janela, em comprimentos de tronco.

    landmarks: (n, 33, 5) normalizados como em `result_arrays` (x, y, z, visibility, presence);
    linhas sem pose são NaN. Retorna o segundo maior desvio-padrão 2D entre as articulações
    principais válidas (ignora um único ponto ruidoso, mas capta a rosca, que move só os braços).
    None quando não há observação suficiente; ausência de pose não é repouso.
    """
    pts = np.asarray(landmarks, dtype=np.float64)
    if pts.ndim != 3 or pts.shape[1:] != (33, 5) or len(pts) < 2:
        return None
    xy = pts[..., :2] * np.array([width, height], dtype=np.float64)
    visible = np.isfinite(xy).all(axis=-1) & (np.nan_to_num(pts[..., 3], nan=0.0) >= config.min_visibility)
    with warnings.catch_warnings():  # quadros sem ombro/quadril visível viram NaN, sem aviso
        warnings.simplefilter("ignore", RuntimeWarning)
        shoulders = np.nanmean(np.where(visible[:, [11, 12], None], xy[:, [11, 12]], np.nan), axis=1)
        hips = np.nanmean(np.where(visible[:, [23, 24], None], xy[:, [23, 24]], np.nan), axis=1)
    torso_lengths = np.linalg.norm(shoulders - hips, axis=-1)
    torso_lengths = torso_lengths[np.isfinite(torso_lengths) & (torso_lengths > 1.0)]
    if torso_lengths.size == 0:
        return None
    torso = float(np.median(torso_lengths))
    spreads = []
    for joint in MAIN_JOINTS:
        ok = visible[:, joint]
        if ok.sum() < max(2, config.min_valid_fraction * len(pts)):
            continue
        spreads.append(float(np.sqrt(xy[ok, joint].var(axis=0).sum())) / torso)
    if len(spreads) < config.min_joints:
        return None
    return sorted(spreads)[-2]
