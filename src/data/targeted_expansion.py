"""Planejamento de ampliação por pessoa, com teto cumulativo e histórico imutável."""

from itertools import combinations


def carry_forward_budget(previous, total_limit=15_000_000_000, margin=100_000_000):
    if type(total_limit) is not int or type(margin) is not int or margin < 0:
        raise ValueError("Limite/margem inválidos.")
    requests = previous.get("requests", [])
    allowed = {"complete", "failed_reserved_conservatively", "interrupted_partial_preserved_reservation_retained"}
    if not requests or any(r.get("status") not in allowed for r in requests):
        raise ValueError("Contabilidade anterior incompleta ou com transferência em andamento.")
    observed = sum(r["observed_bytes"] for r in requests)
    charged = sum(r["observed_bytes"] if r["status"] == "complete" else r["reserved_bytes"] for r in requests)
    if (observed != previous["observed_body_bytes"] or charged != previous["charged_body_bytes"]
            or not 0 <= observed <= charged
            or charged + previous["protocol_margin_bytes"] > previous["limit_bytes"]):
        raise ValueError("Os totais anteriores não reconciliam com as requisições.")
    remaining = total_limit - charged
    if remaining <= margin:
        raise ValueError("Não há saldo seguro para novos downloads.")
    return {"cumulative_limit_bytes": total_limit, "previous_observed_bytes": observed,
            "previous_charged_bytes": charged, "new_ledger_limit_bytes": remaining,
            "single_global_margin_bytes": margin,
            "new_payload_ceiling_before_metadata": remaining - margin,
            "remaining_observed_allowance_before_new_stage": total_limit - observed,
            "historical_reservations_not_reported_as_observed_transfer": charged - observed}


def select_new_people(inventory, existing_sessions, video_budget):
    existing = {s["participant_id"] for s in inventory if s["session"] in existing_sessions}
    representatives = []
    for person in sorted({s["participant_id"] for s in inventory} - existing):
        options = [s for s in inventory if s["participant_id"] == person]
        # Uma pessoa com polichinelo tem prioridade, seguida de cobertura e bytes.
        representatives.append(min(options, key=lambda s: (-int(s["series_by_class"]["jumping_jacks"] > 0),
            -sum(s["series_by_class"][c] > 0 for c in ("squats", "bicep_curls", "jumping_jacks")), s["video_size_bytes"])))
    best, best_score = [], (-1, -1, -1, 0)
    for size in range(len(representatives) + 1):
        for subset in combinations(representatives, size):
            cost = sum(s["video_size_bytes"] for s in subset)
            if cost > video_budget:
                continue
            score = (sum(s["series_by_class"]["jumping_jacks"] > 0 for s in subset), len(subset),
                     sum(sum(n > 0 for n in s["series_by_class"].values()) for s in subset), -cost)
            if score > best_score:
                best, best_score = list(subset), score
    best.sort(key=lambda s: (-int(s["series_by_class"]["jumping_jacks"] > 0), s["video_size_bytes"]))
    return {"selected_sessions": [s["session"] for s in best], "new_participants": sorted(s["participant_id"] for s in best),
            "video_bytes": sum(s["video_size_bytes"] for s in best), "video_budget_bytes": video_budget,
            "selection_reason": "New people with jumping jacks first; then distinct new people and class coverage; then fewer bytes. One video per new person; no duplicate-person download."}


def split_alternatives(current):
    expected = {0: "train", 1: "train", 2: "train", 5: "train", 8: "train", 6: "validation", 7: "test", 9: "test"}
    if current != expected:
        raise ValueError("Divisão atual diverge da proposta histórica; não alterar silenciosamente.")
    return {"current_unchanged": {str(k): v for k, v in sorted(current.items())},
            "recommended_proposal_only": {str(k): v for k, v in sorted({**current, 3: "validation", 4: "test"}.items())},
            "alternative_validation_focus_only": {str(k): v for k, v in sorted({**current, 3: "train", 4: "validation"}.items())},
            "activated": False,
            "recommendation_reason": "Participant 4 can add a third test person and three annotated jumping-jack series; participant 3 can add a second validation person for squats/curls, but has no jumping-jack labels. Existing eight participants keep their groups.",
            "alternative_limit": "Putting participant 4 in validation improves validation coverage but does not directly repair the current jumping-jack test bottleneck.",
            "not_selected_from_classifier_performance": True}
