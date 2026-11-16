"""Verifica proteções de publicação e idempotência do plano de Issues sem rede."""

import pytest

from scripts.audit_repository import inspect_file
from scripts import publish_issues


def test_audit_detects_tracked_artifacts_and_omits_secret_value(tmp_path):
    artifact = tmp_path / 'tracked.NPZ'
    artifact.write_bytes(b'data')
    assert inspect_file(artifact, 'tracked.NPZ')
    secret = 'ghp_' + 'a' * 30
    config = tmp_path / 'config.txt'
    config.write_text(secret, encoding='utf-8')
    findings = inspect_file(config, 'config.txt')
    assert any('segredo' in finding for finding in findings)
    assert all(secret not in finding for finding in findings)


def test_audit_preserves_small_scientific_manifests(tmp_path):
    manifest = tmp_path / 'provenance.json'
    manifest.write_text('{"sha256": "abc", "participant_id": 3}', encoding='utf-8')
    assert inspect_file(manifest, 'docs/manifests/provenance.json') == []


@pytest.mark.parametrize('remote', ['https://github.com/team/project.git',
                                   'git@github.com:team/project.git',
                                   'ssh://git@github.com/team/project'])
def test_remote_identity_is_explicit(remote):
    assert publish_issues.github_repo_from_remote(remote) == 'team/project'


def test_remote_other_host_is_rejected():
    with pytest.raises(ValueError):
        publish_issues.github_repo_from_remote('https://other.example/team/project')


def test_duplicate_detection_includes_closed_issues_and_ignores_pull_requests():
    issues = [{'title': 'RA-01 — título anterior', 'state': 'closed'},
              {'title': '[EM-01] título'}, {'title': 'RA-010 inválido'},
              {'title': 'RA-02 — PR', 'pull_request': {}}]
    assert publish_issues.existing_ticket_ids(issues) == {'RA-01', 'EM-01'}


def test_local_plan_loads_exactly_eleven_tickets_without_network(monkeypatch, capsys):
    def fail_network(*args):
        pytest.fail('plano local não deve executar comandos externos')
    monkeypatch.setattr(publish_issues, 'run', fail_network)
    assert len(publish_issues.load_tickets()) == 11
    assert publish_issues.main([]) == 0
    assert 'PLANO LOCAL' in capsys.readouterr().out


def test_publish_without_explicit_destination_is_rejected():
    with pytest.raises(SystemExit) as error:
        publish_issues.main(['--publish'])
    assert error.value.code == 2
