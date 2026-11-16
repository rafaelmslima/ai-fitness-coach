"""Geometria XY em pixels: nenhum Z ou coordenada mundial entra nestes cálculos."""

import math
import numpy as np


def to_pixels(xy, width, height):
    xy = np.asarray(xy, dtype=float)
    if xy.shape[-1:] != (2,) or not all(math.isfinite(v) and v > 0 for v in (width, height)):
        raise ValueError("Esperadas coordenadas XY e dimensões positivas.")
    return xy * np.array([width, height], dtype=float)


def angle_degrees(a, vertex, c, eligible, min_length_px=1.0):
    """Ângulo A-B-C (vértice B), de 0 a 180 graus; vetores curtos ficam ausentes."""
    a, vertex, c = [np.asarray(p, dtype=float) for p in (a, vertex, c)]
    eligible = np.asarray(eligible)
    if a.shape != vertex.shape or a.shape != c.shape or a.shape[-1:] != (2,) or eligible.shape != a.shape[:-1] or eligible.dtype != np.bool_:
        raise ValueError("Formas/tipos inválidos para ângulo.")
    if not math.isfinite(min_length_px) or min_length_px <= 0:
        raise ValueError("Comprimento mínimo inválido.")
    u, v = a - vertex, c - vertex
    un, vn = np.linalg.norm(u, axis=-1), np.linalg.norm(v, axis=-1)
    valid = (eligible & np.isfinite(u).all(axis=-1) & np.isfinite(v).all(axis=-1)
             & (un >= min_length_px) & (vn >= min_length_px))
    values = np.full(eligible.shape, np.nan, dtype=float)
    # Clip protege somente o domínio numérico de arccos; não altera landmarks.
    cosine = np.sum(u[valid] * v[valid], axis=-1) / (un[valid] * vn[valid])
    values[valid] = np.degrees(np.arccos(np.clip(cosine, -1, 1)))
    return values, valid
