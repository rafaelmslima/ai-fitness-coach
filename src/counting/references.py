"""Referências humanas de recortes exatos; totais das séries não são reutilizados."""

from datetime import datetime
import numpy as np


def validate_reference_review(review, template, template_sha256):
    if review.get("schema_version") != 1 or review.get("template_sha256") != template_sha256:
        raise ValueError("Revisão não corresponde ao template de contagem.")
    if review.get("config_sha256") != template.get("config_sha256"):
        raise ValueError("Configuração da referência diverge do template.")
    expected = {e["segment_id"]: e for e in template["segments"]}
    entries = review.get("segments", [])
    if len(entries) != len(expected) or {e.get("segment_id") for e in entries} != set(expected):
        raise ValueError("IDs da revisão divergentes.")
    for entry in entries:
        original = expected[entry["segment_id"]]
        if any(entry.get(k) != original[k] for k in ("video_frames", "exercise", "feature_npz_sha256")):
            raise ValueError("Frames, exercício ou fonte alterados.")
        if entry.get("status") not in ("pendente", "referencia_confirmada", "inconclusivo"):
            raise ValueError("Status de referência inválido.")
        count = entry.get("reference_complete_cycles")
        if entry["status"] != "referencia_confirmada":
            if count is not None:
                raise ValueError("Não atribuir contagem a referência pendente/inconclusiva.")
            continue
        if type(count) is not int or count < 0 or entry.get("decision_origin") != "explicit_human_review":
            raise ValueError("Referência exige inteiro não negativo e origem humana explícita.")
        if entry.get("count_scope") != "complete_cycles_wholly_inside_exact_clip":
            raise ValueError("Não usar quantidade da série original como referência do recorte.")
        if any(not isinstance(entry.get(k), str) or not entry[k].strip() for k in ("reviewer", "reason", "recorded_at")):
            raise ValueError("Referência exige revisor, justificativa e data de registro.")
        if datetime.fromisoformat(entry["recorded_at"].replace("Z", "+00:00")).utcoffset() is None:
            raise ValueError("Data precisa de fuso horário.")
    return True


def evaluate_counts(predictions, references):
    """Métricas só com gabarito explícito; inconclusivos informados separadamente."""
    rows, confirmed, inconclusive = [], 0, 0
    for entry in references:
        if entry.get("status") != "referencia_confirmada":
            continue
        true = entry.get("reference_complete_cycles")
        if type(true) is not int or true < 0:
            raise ValueError("Contagem de referência inválida.")
        if entry.get("decision_origin") != "explicit_human_review" or entry.get("count_scope") != "complete_cycles_wholly_inside_exact_clip":
            raise ValueError("Métrica exige referência humana do recorte exato.")
        confirmed += 1
        result = predictions[entry["segment_id"]]
        predicted = result["repetitions"]
        if predicted is None:
            inconclusive += 1
        rows.append({"segment_id": entry["segment_id"], "reference": true, "predicted": predicted,
                     "error": None if predicted is None else predicted - true,
                     "absolute_error": None if predicted is None else abs(predicted - true)})
    usable = [r for r in rows if r["predicted"] is not None]
    return {"confirmed_reference_clips": confirmed, "conclusive_predictions_with_reference": len(usable),
            "inconclusive_predictions_with_reference": inconclusive,
            "mae": float(np.mean([r["absolute_error"] for r in usable])) if usable else None,
            "exact_match_fraction_on_conclusive": float(np.mean([r["error"] == 0 for r in usable])) if usable else None,
            "note": "Metrics only on conclusive predictions with confirmed exact-clip references; report abstentions too.",
            "clips": rows}
