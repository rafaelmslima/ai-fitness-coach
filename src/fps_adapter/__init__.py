"""EM-14: adaptação de MP4 para 30 FPS CFR sem inventar quadros.

Módulo isolado: não é importado pela API nem pelo pipeline até a validação da RA-17.
Não importa modelo, features, contador ou MediaPipe.
"""

from .adapter import AdaptationResult, adapt_to_30fps, probe
from .plan import AdapterPolicy, FramePlan, passes_engine_rule, plan_frames

__all__ = ["AdaptationResult", "AdapterPolicy", "FramePlan", "adapt_to_30fps", "passes_engine_rule",
           "plan_frames", "probe"]
