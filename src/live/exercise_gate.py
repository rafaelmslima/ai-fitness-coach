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

    def accepts(self, features) -> bool:
        score = self.score(features)
        return score is not None and score >= self.tau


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
