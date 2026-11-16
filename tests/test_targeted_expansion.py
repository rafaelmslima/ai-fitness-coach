"""Teto acumulado, diversidade e grupos devem ser auditáveis sem rede nos testes."""

from copy import deepcopy
import json

import pytest

from scripts.expand_dataset import ACQ, OLD, ExpansionHTTP, cumulative_status
from src.data.acquisition import digest
from src.data.targeted_expansion import carry_forward_budget, select_new_people, split_alternatives


@pytest.fixture
def previous():
    return {"limit_bytes": 10_000_000_000, "protocol_margin_bytes": 100_000_000,
            "observed_body_bytes": 1000, "charged_body_bytes": 1100,
            "requests": [{"status": "complete", "observed_bytes": 900, "reserved_bytes": 2000},
                         {"status": "failed_reserved_conservatively", "observed_bytes": 100, "reserved_bytes": 200}]}


def test_carry_keeps_observed_and_conservative_cost_without_resetting_budget(previous):
    before = deepcopy(previous)
    result = carry_forward_budget(previous)
    assert result["previous_observed_bytes"] == 1000
    assert result["previous_charged_bytes"] == 1100
    assert result["new_ledger_limit_bytes"] == 15_000_000_000 - 1100
    assert result["new_payload_ceiling_before_metadata"] == 15_000_000_000 - 1100 - 100_000_000
    assert previous == before


@pytest.mark.parametrize("kind", ["reserved", "observed_total", "charged_total", "unknown_status"])
def test_unreconciled_history_prevents_large_download_planning(previous, kind):
    if kind == "reserved": previous["requests"][0]["status"] = "reserved"
    elif kind == "observed_total": previous["observed_body_bytes"] += 1
    elif kind == "charged_total": previous["charged_body_bytes"] += 1
    else: previous["requests"][0]["status"] = "unknown"
    with pytest.raises(ValueError):
        carry_forward_budget(previous)


def inventory():
    def row(sid, person, size, counts):
        return {"session": sid, "participant_id": person, "video_size_bytes": size,
                "series_by_class": dict(zip(("squats", "bicep_curls", "jumping_jacks"), counts))}
    return [row("old", 0, 50, (3, 3, 3)), row("same-person", 0, 10, (10, 10, 10)),
            row("no-jj", 3, 300, (3, 1, 0)), row("with-jj", 4, 250, (3, 3, 3))]


def test_new_person_with_jumping_jacks_precedes_more_sets_from_existing_person():
    result = select_new_people(inventory(), {"old"}, 350)
    assert result["selected_sessions"] == ["with-jj"]
    assert result["new_participants"] == [4]
    assert result["video_bytes"] <= 350


def test_two_absent_people_selected_when_both_fit_without_duplicate_person():
    result = select_new_people(inventory(), {"old"}, 600)
    assert result["selected_sessions"] == ["with-jj", "no-jj"]
    assert result["video_bytes"] == 550 and result["new_participants"] == [3, 4]


def test_split_alternatives_do_not_activate_or_move_existing_people():
    original = {0: "train", 1: "train", 2: "train", 5: "train", 8: "train", 6: "validation", 7: "test", 9: "test"}
    result = split_alternatives(original)
    assert result["activated"] is False
    for key in ("recommended_proposal_only", "alternative_validation_focus_only"):
        assert all(result[key][str(p)] == group for p, group in original.items())
        assert len(result[key]) == 10
    original[6] = "test"
    with pytest.raises(ValueError, match="silenciosamente"):
        split_alternatives(original)


def test_cumulative_total_never_ignores_previous_transfers(previous):
    carry = carry_forward_budget(previous)
    result = cumulative_status(carry, {"observed_body_bytes": 300, "charged_body_bytes": 400, "errors": []})
    assert result["cumulative_observed_bytes"] == 1300 and result["cumulative_charged_bytes"] == 1500
    with pytest.raises(ValueError, match="teto"):
        cumulative_status(carry, {"observed_body_bytes": 15_000_000_000, "charged_body_bytes": 15_000_000_000, "errors": []})


def test_previous_ledger_change_stops_next_request_without_any_network(tmp_path, previous):
    old = tmp_path / OLD / "budget.json"
    old.parent.mkdir(parents=True)
    old.write_text(json.dumps(previous), encoding="utf-8")
    carry = {**carry_forward_budget(previous), "previous_budget_sha256": digest(old)}
    client = ExpansionHTTP(tmp_path, carry)
    try:
        old.write_text("changed", encoding="utf-8")
        with pytest.raises(ValueError, match="anterior mudou"):
            client.reserve("https://zenodo.org/test", 100, "GET")
        assert client.state["requests"] == []
    finally:
        client.close()
