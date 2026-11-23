"""Integridade do plano e preservação/idempotência de corpos de Issues sem rede."""

import json
from pathlib import Path

import pytest

from scripts.sync_backlog_v2 import BODY_MARKER, HISTORY_MARKER, desired_body, issue_map

ROOT = Path(__file__).resolve().parents[1]


def test_backlog_contains_nineteen_unique_tickets_and_no_dependency_cycle():
    rows = json.loads((ROOT / 'docs/tasks/backlog_v2.json').read_text(encoding='utf-8'))
    by_id = {row['id']: row for row in rows}
    assert len(rows) == len(by_id) == 19
    visited = set()
    def visit(key, ancestors):
        assert key not in ancestors, 'Ciclo de dependências'
        for parent in by_id[key]['depends']:
            assert parent in by_id
            visit(parent, ancestors | {key})
        visited.add(key)
    for row in rows:
        visit(row['id'], set())
        content = (ROOT / f"docs/tasks/{row['id']}.md").read_text(encoding='utf-8')
        for section in ('Objetivo', 'Contexto', 'Dependências', 'Escopo', 'Entregáveis', 'Checklist de aceite', 'Restrições', 'Branch sugerida'):
            assert f'## {section}' in content
    assert visited == set(by_id)


def test_issue_mapping_includes_closed_and_refuses_duplicates():
    assert issue_map([{'number': 1, 'title': 'RA-01 antigo', 'state': 'closed'}])['RA-01']['number'] == 1
    with pytest.raises(ValueError, match='duplicado'):
        issue_map([{'title': 'EM-06 nome'}, {'title': '[EM-06] outro'}])


def test_managed_body_preserves_original_once_and_is_idempotent():
    row = {'id': 'RA-07', 'depends': ['RA-05']}
    mapping = {'RA-05': {'html_url': 'https://github.com/rafaelmslima/ai-fitness-coach/issues/5'}}
    original = 'Texto de aceite anterior do integrante.'
    first = desired_body(row, {'body': original}, mapping)
    second = desired_body(row, {'body': first}, mapping)
    assert first == second
    assert first.count(HISTORY_MARKER) == 1 and original in first
    assert '/issues/5' in first


def test_new_managed_body_is_not_archived_again_on_reapply():
    row = {'id': 'EM-06', 'depends': []}
    first = desired_body(row, {}, {})
    assert first.startswith(BODY_MARKER) and HISTORY_MARKER not in first
    assert desired_body(row, {'body': first}, {}) == first
