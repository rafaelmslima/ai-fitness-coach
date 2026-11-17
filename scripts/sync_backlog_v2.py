"""Sincroniza backlog v2 com preservação de estado, comentários e responsáveis.

Sem --apply faz somente consultas/plano. Não publica código Git nem altera Projects.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REPO = 'rafaelmslima/ai-fitness-coach'
HISTORY_MARKER = '<!-- architecture-v2-original-body -->'
BODY_MARKER = '<!-- architecture-v2-managed -->'
LABELS = {
    'machine-learning': '7057FF', 'backend': '0E8A16', 'frontend': '1D76DB',
    'api': '006B75', 'ui-ux': 'D876E3', 'testing': 'D4C5F9',
    'documentation': '0075CA', 'architecture': '5319E7',
    'priority-high': 'D93F0B', 'priority-medium': 'FBCA04', 'blocked': 'B60205',
}
MILESTONES = [
    ('Milestone 1 — Machine Learning', 'Dados finais, baseline/Random Forest e inferência.'),
    ('Milestone 2 — Backend e API', 'Contagem, pipeline, validação e camada FastAPI.'),
    ('Milestone 3 — Frontend Web', 'React, design system, upload, dashboard e experiência.'),
    ('Milestone 4 — Integração e entrega', 'REST real, testes ponta a ponta, documentação e demonstração acadêmica.'),
]


def run(*args, payload=None):
    result = subprocess.run(args, cwd=ROOT, check=True, capture_output=True,
                            input=None if payload is None else json.dumps(payload, ensure_ascii=False).encode('utf-8'))
    return result.stdout.decode('utf-8').strip()


def api(path, method='GET', payload=None):
    args = ['gh', 'api', f'repos/{REPO}/{path}']
    if method != 'GET':
        args += ['--method', method, '--input', '-']
    return json.loads(run(*args, payload=payload))


def pages(path):
    data = json.loads(run('gh', 'api', '--paginate', '--slurp', f'repos/{REPO}/{path}'))
    return [item for page in data for item in page]


def issue_map(issues):
    mapped = {}
    for issue in issues:
        if 'pull_request' in issue:
            continue
        match = re.match(r'^\s*\[?((?:RA|EM)-\d{2})(?=\]|\s|:|—|-|$)', issue['title'], re.I)
        if match:
            key = match.group(1).upper()
            if key in mapped:
                raise ValueError(f'ID duplicado: {key}; resolver manualmente sem exclusões.')
            mapped[key] = issue
    return mapped


def normalized(title):
    return re.sub(r'[^a-z0-9]', '', title.lower().replace('milestone', ''))


def desired_body(row, existing, mapping):
    body = BODY_MARKER + '\n' + (ROOT / f"docs/tasks/{row['id']}.md").read_text(encoding='utf-8')
    dependencies = '\n'.join(f"- {key}: {mapping[key]['html_url']}" for key in row['depends'])
    if dependencies:
        body += '\n## Referências cruzadas de dependência\n\n' + dependencies + '\n'
    # Guardar o corpo anterior exatamente, também em reaplicações deste script.
    old = existing.get('body') or ''
    if HISTORY_MARKER in old:
        history = old[old.index(HISTORY_MARKER):]
    elif old and not old.startswith(BODY_MARKER):
        history = HISTORY_MARKER + '\n<details>\n<summary>Escopo anterior preservado</summary>\n\n' + old + '\n</details>\n'
    else:
        history = ''
    return body + ('\n' + history if history else '')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Atualiza somente Issues/labels/milestones, conforme autorização do usuário.')
    args = parser.parse_args(argv)
    rows = json.loads((ROOT / 'docs/tasks/backlog_v2.json').read_text(encoding='utf-8'))
    if len(rows) != 19 or len({r['id'] for r in rows}) != 19:
        raise ValueError('Backlog v2 deve conter 19 IDs únicos.')
    for option in ([], ['--push']):
        origin = run('git', 'remote', 'get-url', *option, 'origin')
        if origin not in (f'https://github.com/{REPO}.git', f'https://github.com/{REPO}', f'git@github.com:{REPO}.git'):
            raise ValueError('origin não corresponde ao destino autorizado.')
    remote = json.loads(run('gh', 'repo', 'view', REPO, '--json', 'nameWithOwner'))
    if remote['nameWithOwner'].lower() != REPO.lower():
        raise ValueError('Identidade do destino não confere.')
    issues = pages('issues?state=all&per_page=100')
    mapping = issue_map(issues)
    milestones = pages('milestones?state=all&per_page=100')
    labels = pages('labels?per_page=100')
    for row in rows:
        print(row['id'], 'preservar corpo histórico' if row['historical'] and row['id'] in mapping else
              'atualizar' if row['id'] in mapping else 'criar')
    if not args.apply:
        print('SIMULAÇÃO: nenhuma alteração remota ou arquivo alterado.')
        return 0
    print(run('git', 'status', '--short', '--branch'))
    run('git', 'fetch', 'origin', 'main')
    counts = run('git', 'rev-list', '--left-right', '--count', 'HEAD...origin/main').split()
    if int(counts[1]):
        raise ValueError('Base atrás da main atual; conciliar sem descartar alterações antes de aplicar.')
    backup = ROOT / '.local' / ('backlog-before-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
    backup.parent.mkdir(exist_ok=True)
    backup.write_text(json.dumps({'issues': issues, 'milestones': milestones, 'labels': labels}, ensure_ascii=False, indent=2), encoding='utf-8')
    names = {label['name'] for label in labels}
    for name, color in LABELS.items():
        if name not in names:
            api('labels', 'POST', {'name': name, 'color': color, 'description': f'AI Fitness Coach: {name}'})
    milestone_map = {}
    for title, description in MILESTONES:
        matches = [m for m in milestones if normalized(m['title']) == normalized(title)]
        if len(matches) > 1:
            raise ValueError('Milestones equivalentes duplicadas; revisão manual necessária.')
        milestone_map[title] = (matches[0] if matches else api('milestones', 'POST', {'title': title, 'description': description}))['number']
    created = []
    for row in rows:
        if row['id'] not in mapping:
            # Consulta nova protege retomadas após falha sem criar ID novamente.
            fresh = issue_map(pages('issues?state=all&per_page=100'))
            if row['id'] in fresh:
                mapping[row['id']] = fresh[row['id']]
                continue
            value = {'title': row['id'] + ' — ' + row['title'],
                     'body': (ROOT / f"docs/tasks/{row['id']}.md").read_text(encoding='utf-8'),
                     'labels': row['labels']}
            if row['milestone']:
                value['milestone'] = milestone_map[row['milestone']]
            mapping[row['id']] = api('issues', 'POST', value)
            created.append(row['id'])
    for row in rows:
        current = api(f"issues/{mapping[row['id']]['number']}")
        if row['historical']:
            # EM-01/02/03 conservam corpo, título, estado, assignees e milestone.
            continue
        value = {'title': row['id'] + ' — ' + row['title'],
                 'body': desired_body(row, {} if row['id'] in created else current, mapping),
                 'labels': sorted(set(row['labels']) | {label['name'] for label in current['labels']})}
        if row['milestone']:
            value['milestone'] = milestone_map[row['milestone']]
        updated = api(f"issues/{current['number']}", 'PATCH', value)
        if updated['state'] != current['state'] or [u['login'] for u in updated['assignees']] != [u['login'] for u in current['assignees']]:
            raise ValueError('Estado/responsável mudou durante sincronização; revisar concorrência.')
        mapping[row['id']] = updated
    report = {'repository': REPO, 'created': created, 'milestones': milestone_map,
              'issues': {key: {'number': issue['number'], 'url': issue['html_url'], 'state': issue['state'],
                               'assignees': [u['login'] for u in issue['assignees']]} for key, issue in mapping.items()}}
    (ROOT / 'docs/tasks/github_map.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
