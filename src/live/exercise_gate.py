"""Filtro de exercício do ao vivo (gate_v1): "isto foi um dos 3 exercícios do produto?".

O Random Forest sempre escolhe uma das 3 classes, mesmo quando a pessoa só andou ou pegou peso.
Ao fechar uma série, este filtro (regressão logística sobre os mesmos 36 atributos do RF) marca
cada janela elegível como "exercício do produto" ou "outra coisa"; a série só é mantida quando a
fração de janelas "exercício" é >= tau. Modelo e tau foram congelados na calibração offline
(MM-Fit w05, w11, w14, w16, w19) e medidos uma vez em w17 + w12: séries falsas 166 -> 9, sem perder
nenhuma série real encontrada (relatório `docs/reports/exercise_gate_v1.md`). Não altera o RF,
as features, a votação nem o contador.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GATE = ROOT / "models" / "exercise_gate_v1" / "gate_v1.joblib"


@dataclass(frozen=True)
class ExerciseGate:
    model: object
    tau: float

    def score(self, features) -> float | None:
        """Fração das janelas elegíveis classificadas como exercício do produto; None sem janelas."""
        if features is None:
            return None
        X = np.asarray(features, dtype=float)
        if X.ndim != 2 or len(X) == 0:
            return None
        return float(np.mean(np.asarray(self.model.predict(X)) == 1))

    def probability(self, row) -> float:
        """Probabilidade de "exercício do produto" para uma janela (36,); 0 quando não há janela válida."""
        if row is None:
            return 0.0
        x = np.asarray(row, dtype=float).reshape(1, -1)
        if x.shape[1] == 0 or not np.isfinite(x).all():
            return 0.0
        classes = list(self.model.classes_)
        return float(self.model.predict_proba(x)[0, classes.index(1)])

    def accepts(self, features) -> bool:
        score = self.score(features)
        return score is not None and score >= self.tau


@dataclass(frozen=True)
class SegmenterParams:
    """Segmentador exercício × repouso (congelado em `models/exercise_gate_v1/segmenter_v1.json`)."""
    smooth: int = 3  # média exponencial de `smooth` janelas
    on: float = 0.80  # entra em exercício com a probabilidade suavizada >= on ...
    off: float = 0.30  # ... e sai com < off
    on_steps: int = 1  # passos seguidos para entrar
    off_steps: int = 2  # passos seguidos para sair
    window_ms: float = 1000.0
    step_ms: float = 500.0


DEFAULT_SEGMENTER = DEFAULT_GATE.parent / "segmenter_v1.json"


def load_segmenter(path: Path = DEFAULT_SEGMENTER) -> SegmenterParams | None:
    """Parâmetros congelados do segmentador; sem arquivo, None (ao vivo volta à regra de movimento)."""
    path = Path(path)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))["parameters"]
    return SegmenterParams(**data)


def load_gate(path: Path = DEFAULT_GATE) -> ExerciseGate | None:
    """Carrega o filtro versionado conferindo o sha256 do JSON. Sem arquivo: None (ao vivo sem filtro)."""
    path = Path(path)
    meta_path = path.with_suffix(".json")
    if not path.is_file() or not meta_path.is_file():
        logger.warning("live: filtro de exercício ausente em %s; séries não serão filtradas", path)
        return None
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != meta.get("model_sha256"):
        raise ValueError(f"Filtro de exercício com sha256 inesperado: {digest}")
    import joblib

    return ExerciseGate(joblib.load(path), float(meta["tau"]))
