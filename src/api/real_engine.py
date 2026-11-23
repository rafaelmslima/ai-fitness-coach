"""Validação de prontidão da API com o mesmo carregador da inferência."""

import logging

logger = logging.getLogger(__name__)


def check_real_engine() -> bool:
    """Valide dependências e artefatos locais, sem abrir vídeo ou extrair poses."""
    try:
        import mediapipe as mp

        # A importação valida também as dependências da orquestração e contagem.
        from src.pipeline.real_analysis import analyze_video_impl  # noqa: F401
        from src.models.video_engine import DEFAULT_MODEL, load_assets

        if not callable(mp.tasks.vision.PoseLandmarker.create_from_options):
            raise RuntimeError("Pose Landmarker indisponível.")
        load_assets(DEFAULT_MODEL)
    except Exception as exc:
        # A fronteira é a verificação de infraestrutura, sem dados do usuário.
        logger.warning("Motor científico indisponível na inicialização (%s)", type(exc).__name__)
        return False
    return True
