"""Traduz observações do pipeline em mensagens determinísticas."""

from math import isfinite
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.counting.counter_v2 import RefinedCountResult
    from src.models.video_engine import VideoClassification


ERROR_TEXT = {
    "INVALID_PATH": "Escolha um vídeo salvo no seu aparelho e tente novamente.",
    "INVALID_REQUEST": "Escolha um vídeo de cada vez e tente enviá-lo novamente.",
    "EMPTY_UPLOAD": "O vídeo chegou vazio. Selecione o arquivo original e tente novamente.",
    "FILE_TOO_LARGE": "O arquivo está muito grande. Envie um vídeo mais curto.",
    "UNSUPPORTED_FORMAT": "Escolha um vídeo da câmera ou da galeria e tente enviá-lo novamente.",
    "INVALID_VIDEO": "Não conseguimos abrir este vídeo. Tente enviar o arquivo original ou grave novamente.",
    "VIDEO_TOO_LONG": "O vídeo está longo demais. Grave um trecho de 5 a 20 segundos e tente novamente.",
    "UNSUPPORTED_FPS": "Este vídeo tem poucas imagens por segundo. Grave pela câmera no modo normal de vídeo.",
    "UNSUPPORTED_TIMING": "O ritmo da gravação é incompatível com esta análise. Grave pela câmera no modo normal de vídeo.",
    "UNRELIABLE_TIMESTAMPS": "Não conseguimos acompanhar a sequência do vídeo. Envie o arquivo original da câmera.",
    "INSUFFICIENT_POSE": "Não encontramos uma pessoa no vídeo. Grave com o corpo inteiro visível e boa luz.",
    "NO_ELIGIBLE_WINDOWS": "Vimos pouco do exercício para reconhecê-lo. Grave de 5 a 20 segundos com o corpo inteiro no quadro.",
    "TIED_VOTES": "Não conseguimos identificar o exercício. Grave um exercício por vez, de frente ou de lado.",
    "NO_STRICT_MAJORITY": "Não conseguimos identificar o exercício. Grave um exercício por vez, de frente ou de lado.",
    "BACKEND_NOT_READY": "A análise ainda está indisponível. Aguarde um pouco e tente novamente.",
    "MODEL_UNAVAILABLE": "A análise está indisponível agora. Tente mais tarde.",
    "SERVICE_BUSY": "Já estamos analisando outro vídeo. Aguarde um pouco e tente novamente.",
    "POSE_FAILURE": "Não conseguimos acompanhar os movimentos neste vídeo. Tente outra gravação.",
    "INTERNAL_ERROR": "Não conseguimos concluir a análise agora. Tente novamente.",
}
UNAVAILABLE_COUNT = (
    "[TIP_COUNT_UNAVAILABLE] Reconhecemos o exercício, mas não conseguimos contar as repetições. "
    "Na próxima, comece e termine parado na posição inicial e mantenha o corpo inteiro no vídeo."
)
SIDE_VIEW = (
    "[TIP_CURL_SIDE_VIEW] Na rosca, grave de lado. De frente, o antebraço pode sumir da imagem "
    "quando sobe e atrapalhar a contagem."
)
VISIBILITY = (
    "[TIP_VISIBILITY] Em parte do vídeo, seu corpo ficou pouco visível. Afaste um pouco o celular "
    "e grave com boa luz."
)
BOUNDARY_STATES = {"outbound", "target", "returning"}
QUALITY_EXCLUSIONS = {"incomplete_features", "insufficient_motion_observability"}
RANGE_TIPS = {
    "squats": "Faça a descida e volte à posição inicial dentro da sua amplitude confortável.",
    "bicep_curls": "Tente flexionar o braço e depois estendê-lo de volta à posição inicial.",
    "jumping_jacks": "Abra e feche os braços e as pernas até voltar à posição inicial.",
}


def friendly_error(message: str, *, temporal_mode: str = "grid30") -> str:
    code, separator, _ = message.partition("]")
    if not separator or not code.startswith("["):
        code = "[INTERNAL_ERROR"
    name = code[1:]
    if temporal_mode == "strict" and name == "UNSUPPORTED_FPS":
        detail = "Este vídeo não é compatível com esta análise. Grave pela câmera no modo normal de vídeo."
    else:
        detail = ERROR_TEXT.get(name, ERROR_TEXT["INTERNAL_ERROR"])
    return f"{code}] {detail}"


def _unpaired_curl(classification: "VideoClassification", count: "RefinedCountResult") -> str | None:
    if not any(warning.startswith("[UNPAIRED_NOT_COUNTED]") for warning in count.warnings):
        return None
    # Reuse exatamente o pareamento usado pelo contador, sem extrair tempos do texto.
    from src.counting.counter_v2 import ARM_NAMES, AdaptiveConfig, pair_arm_events

    paired = pair_arm_events(count.per_arm["left"], count.per_arm["right"], AdaptiveConfig(**count.config))
    if paired is None or not paired[1]:
        return None
    first = paired[1][0]
    origin = classification.metadata.get("pts_origin_msec") or 0
    second = max(0, round((first["start_timestamp_msec"] - origin) / 1000))
    timing = f"perto de {second} s" if second else "no início"
    side = ARM_NAMES[first["arms"][0]]
    return (f"[TIP_UNPAIRED_CURL] Um movimento só do braço {side}, {timing}, ficou fora da contagem. "
            "Para contar juntos, suba e desça os dois braços ao mesmo tempo.")


def _insufficient_range(count: "RefinedCountResult") -> bool:
    summary = count.diagnostics.get("summary", {})
    channels = count.per_arm.values() if count.per_arm else [{
        "issues": summary.get("inconclusive_reasons", []),
        "calibrations": summary.get("adaptive_ranges", []),
        "extrema": summary.get("extrema_candidates", []),
        "events": count.events,
    }]
    for channel in channels:
        if "insufficient_excursion_or_partial_observation" not in channel["issues"]:
            continue
        if not any(not segment["dynamic_range_sufficient"] for segment in channel["calibrations"]):
            continue
        if any(extreme["kind"] == "target_valley"
               and not any(event["start_frame"] <= extreme["frame_index"] <= event["end_frame"]
                           for event in channel["events"])
               for extreme in channel["extrema"]):
            return True
    return False


def _limited_visibility(classification: "VideoClassification") -> bool:
    frames = classification.result.processed_frames or 0
    poses = classification.metadata.get("frames_with_pose")
    if poses is not None and frames - poses >= max(3, frames * .1):
        return True
    excluded = sum(bool(QUALITY_EXCLUSIONS.intersection(window["reasons"])) for window in classification.windows)
    return excluded >= max(2, len(classification.windows) / 2)


def _at_video_boundary(count: "RefinedCountResult") -> bool:
    states, activity = count.diagnostics.get("state"), count.diagnostics.get("activation")
    if states is None or activity is None or not len(states):
        return False
    tail = str(states[-1]).split("|")
    if any(part.split(":")[-1] in BOUNDARY_STATES for part in tail):
        return True
    # Se o vídeo partiu do extremo e depois chegou à posição inicial, o
    # primeiro trecho pode ser só a volta de um movimento já em andamento.
    first = activity[0].tolist()
    first_values = first if isinstance(first, list) else [first]
    return (count.diagnostics["summary"]["baseline_seen"]
            and any(isfinite(value) and value <= count.config["target_fraction"] for value in first_values))


def friendly_warnings(
    classification: "VideoClassification", count: "RefinedCountResult", *, short_curl_forearm: bool = False,
) -> list[str]:
    warnings = []
    if count.repetitions is None:
        if short_curl_forearm:
            warnings.append(SIDE_VIEW)
        warnings.append(UNAVAILABLE_COUNT)
    if unpaired := _unpaired_curl(classification, count):
        warnings.append(unpaired)
    if _insufficient_range(count):
        warnings.append("[TIP_RANGE_OF_MOTION] Parte do movimento foi curta para entrar na contagem. "
                        + RANGE_TIPS[count.exercise])
    if _limited_visibility(classification):
        warnings.append(VISIBILITY)
    if sum(votes > 0 for votes in classification.votes.values()) > 1:
        warnings.append("[TIP_ONE_EXERCISE] Parte do vídeo pareceu outro exercício. Grave um exercício por vídeo.")
    if _at_video_boundary(count):
        warnings.append("[TIP_VIDEO_BOUNDARIES] O vídeo começou ou terminou no meio de um movimento. "
                        "Essa parte ficou fora da contagem.")
    return warnings[:3]
