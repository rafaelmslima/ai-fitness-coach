"""Publicador histórico v1 (11 IDs). Para backlog v2 use sync_backlog_v2.py.

Só altera GitHub com --repo OWNER/REPO --publish.
"""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / 'docs' / 'tasks'
LABELS = {
    'frontend': ('1D76DB', 'Interface Streamlit'),
    'backend': ('0E8A16', 'Pipeline e serviços Python'),
    'machine-learning': ('7057FF', 'Dados, features e classificador'),
    'documentation': ('0075CA', 'Documentação e handoff'),
    'testing': ('D4C5F9', 'Testes e validação'),
}
TICKET_LABELS = {
    'RA-01': ['machine-learning'], 'RA-02': ['machine-learning', 'testing'],
    'RA-03': ['backend', 'machine-learning'], 'RA-04': ['backend', 'testing'],
    'RA-05': ['backend'], 'RA-06': ['backend', 'testing', 'documentation'],
    'EM-01': ['frontend'], 'EM-02': ['frontend'], 'EM-03': ['frontend'],
    'EM-04': ['frontend', 'testing'], 'EM-05': ['frontend', 'documentation'],
}


@dataclass(frozen=True)
class Ticket:
    id: str
    title: str
    path: Path


def run(*args: str) -> str:
    return subprocess.run(
        args, cwd=ROOT, check=True, capture_output=True, encoding='utf-8',
    ).stdout.strip()


def load_tickets() -> list[Ticket]:
    tickets = []
    for ticket_id in TICKET_LABELS:
        paths = list(TASKS.glob(f'{ticket_id}.md'))
        if len(paths) != 1:
            raise ValueError(f'Ticket local ausente/ambíguo: {ticket_id}')
        heading = paths[0].read_text(encoding='utf-8').splitlines()[0]
        if not heading.startswith(f'# {ticket_id} — '):
            raise ValueError(f'Título local inválido: {ticket_id}')
        tickets.append(Ticket(ticket_id, heading.removeprefix('# '), paths[0]))
    return tickets


def github_repo_from_remote(remote: str) -> str:
    match = re.fullmatch(r'(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?', remote)
    if not match:
        raise ValueError('origin deve apontar explicitamente para um repositório github.com.')
    return match.group(1)


def existing_ticket_ids(issues: list[dict]) -> set[str]:
    found = set()
    for issue in issues:
        if 'pull_request' in issue:
            continue
        match = re.match(r'^\s*\[?((?:RA|EM)-\d{2})(?=\]|\s|:|—|-|$)', issue['title'], re.I)
        if match:
            found.add(match.group(1).upper())
    return found


def remote_issues(repo: str) -> list[dict]:
    pages = json.loads(run('gh', 'api', '--paginate', '--slurp',
                           f'repos/{repo}/issues?state=all&per_page=100'))
    return [issue for page in pages for issue in page]


def check_publication_base() -> None:
    # Repetir a verificação da main imediatamente antes de mutações remotas.
    print(run('git', 'status', '--short', '--branch'))
    run('git', 'fetch', 'origin', 'main')
    run('git', 'rev-parse', '--verify', 'HEAD')
    counts = run('git', 'rev-list', '--left-right', '--count', 'HEAD...origin/main').split()
    if int(counts[1]):
        raise ValueError('HEAD está atrás/divergente da main remota; concilie a base antes de publicar.')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', help='Destino confirmado OWNER/REPO; sem isso o plano é apenas local.')
    parser.add_argument('--publish', action='store_true', help='Cria labels ausentes e Issues; requer autorização prévia.')
    args = parser.parse_args(argv)
    if args.publish and not args.repo:
        parser.error('--publish exige --repo OWNER/REPO')
    tickets = load_tickets()
    if not args.repo:
        print('PLANO LOCAL: nenhuma chamada ao GitHub; nenhum arquivo alterado.')
        for ticket in tickets:
            print(ticket.title)
        return 0
    if not re.fullmatch(r'[\w.-]+/[\w.-]+', args.repo) or args.repo.startswith('-'):
        parser.error('--repo deve ter formato OWNER/REPO')
    origin = github_repo_from_remote(run('git', 'remote', 'get-url', 'origin'))
    push_origin = github_repo_from_remote(run('git', 'remote', 'get-url', '--push', 'origin'))
    if any(name.lower() != args.repo.lower() for name in (origin, push_origin)):
        raise ValueError('Destino informado difere de origin (fetch/push). Nenhuma alteração remota.')
    run('gh', 'auth', 'status', '--hostname', 'github.com')
    actual = json.loads(run('gh', 'repo', 'view', args.repo, '--json', 'nameWithOwner'))['nameWithOwner']
    if actual.lower() != args.repo.lower():
        raise ValueError('Identidade do repositório remoto não confere.')
    existing = existing_ticket_ids(remote_issues(args.repo))
    label_pages = json.loads(run('gh', 'api', '--paginate', '--slurp',
                               f'repos/{args.repo}/labels?per_page=100'))
    labels = {label['name'] for page in label_pages for label in page}
    for ticket in tickets:
        print(f'{"PULAR (já existe, aberta ou fechada)" if ticket.id in existing else "CRIAR"}: {ticket.title}')
    for label in LABELS:
        if label not in labels:
            print(f'LABEL AUSENTE: {label}')
    if not args.publish:
        print('SIMULAÇÃO: nenhuma alteração remota. --publish somente após autorização.')
        return 0
    check_publication_base()
    for label, (color, description) in LABELS.items():
        if label not in labels:
            run('gh', 'label', 'create', label, '--repo', args.repo,
                '--color', color, '--description', description)
    for ticket in tickets:
        # Consulta novamente para tornar uma retomada após falha segura contra duplicação.
        if ticket.id in existing_ticket_ids(remote_issues(args.repo)):
            continue
        label_args = [value for label in TICKET_LABELS[ticket.id] for value in ('--label', label)]
        print(run('gh', 'issue', 'create', '--repo', args.repo, '--title', ticket.title,
                  '--body-file', str(ticket.path), *label_args))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        # Não despejar stderr remoto, que pode conter informação de autenticação.
        raise SystemExit(f'Publicação interrompida: {type(error).__name__}. Confira autenticação, origin e main; nenhuma exclusão automática.') from error
