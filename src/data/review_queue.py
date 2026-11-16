"""Sugestões de revisão local: não alteram manifestos nem decisões humanas."""

from copy import deepcopy

from src.data.selection import central_candidate, validate_manifest


def pending_review_items(manifest, *, participant_id, source_manifest, source_sha256):
    validate_manifest(manifest)
    fps = manifest["sources"]["video"]["fps"]
    context = max(1, round(2 * fps))
    shorter_window = max(1, round(3 * fps))
    items = []
    for entry in manifest["entries"]:
        if entry["status"] != "pending_human":
            continue
        original = entry["original_frames"]
        proposed = deepcopy(entry["candidate_video_frames"])
        if entry["human_review"].get("outcome") == "requires_reselection":
            mode = "context_reselection"
            proposed = None
            reason = "Revisão anterior encontrou execução seguida de pausa/conversa; selecionar novos limites manualmente."
        elif proposed is not None:
            mode = "existing_candidate"
            reason = "Candidato central existente, ainda não revisado."
        else:
            proposed = central_candidate(original["start"], original["end"], shorter_window)
            mode = "shorter_candidate" if proposed else "context_short_annotation"
            reason = ("Nova sugestão central de 3 segundos, com margem; não modifica o manifesto anterior."
                      if proposed else "Anotação muito curta para a regra de margem; contexto para decisão manual, sem aprovação automática.")
        display = deepcopy(proposed) if proposed else {
            "start": max(0, original["start"] - context),
            "end": min(manifest["sources"]["video"]["frame_count"] - 1, original["end"] + context),
        }
        items.append({"segment_id": entry["id"], "session": manifest["session"],
                      "participant_id": participant_id, "exercise": entry["exercise"],
                      "original_frames": deepcopy(original),
                      "previous_candidate_frames": deepcopy(entry["candidate_video_frames"]),
                      "proposed_video_frames": proposed, "display_video_frames": display,
                      "mode": mode, "reason": reason, "requires_manual_frame_selection": proposed is None,
                      "status": "pending_human", "usable_for_pose": False,
                      "selection_is_complete_series": False, "selection_repetitions": None,
                      "source_manifest_path": source_manifest, "source_manifest_sha256": source_sha256,
                      "video_path": manifest["sources"]["video"]["path"], "fps": fps})
    return items


def validate_response_item(item, decision):
    """Valida respostas explícitas; não escreve nem promove manifestos."""
    if decision.get("segment_id") != item["segment_id"]:
        raise ValueError("Decisão não corresponde ao segmento exibido.")
    status = decision.get("status")
    if status not in ("pendente", "aprovado", "aprovado_com_ressalvas", "reprovado"):
        raise ValueError("Status de revisão inválido.")
    if status in ("aprovado_com_ressalvas", "reprovado") and not str(decision.get("notes") or "").strip():
        raise ValueError("Ressalva/reprovação precisa de uma observação.")
    if status not in ("aprovado", "aprovado_com_ressalvas"):
        return None
    selected = decision.get("selected_video_frames")
    if selected is None:
        if item["requires_manual_frame_selection"]:
            raise ValueError("Vídeo de contexto exige seleção explícita dos frames.")
        selected = item["proposed_video_frames"]
    start, end = selected.get("start"), selected.get("end")
    display = item["display_video_frames"]
    original = item["original_frames"]
    if (type(start) is not int or type(end) is not int
            or not display["start"] <= start <= end <= display["end"]
            or end - start + 1 >= original["end"] - original["start"] + 1):
        raise ValueError("A seleção deve ser parcial e estar dentro do vídeo efetivamente exibido.")
    return dict(start=start, end=end)
