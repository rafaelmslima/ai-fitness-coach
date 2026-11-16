# Primeiro commit e publicação segura

Registro histórico da preparação. O repositório já foi criado e recebeu publicação
autorizada; veja [github.md](github.md) para o estado atual. Os comandos abaixo ficam
como referência do processo do primeiro push, não devem ser repetidos em um clone.

Estado desta entrega: Git local inicializado em `main`, sem commits, sem staging e sem
remoto. Nenhum push, Issue, label, convite ou configuração de branch foi publicado.
O GitHub CLI está instalado, mas a autenticação observada estava inválida. A URL oficial
e a conta de Emersom ainda precisam ser confirmadas. Não existe main remota verificada.

Durante a preparação foram detectadas alterações simultâneas de outra execução em
scripts/testes de ampliação e novos dados de aquisição, preservados integralmente.
Antes de adicionar todo o workspace, revise também essas mudanças com seu responsável;
a auditoria de publicação não substitui a revisão funcional delas. Não foram incluídas
silenciosamente em um commit desta tarefa: nenhum commit foi criado.
Rafael confirmou que as mudanças simultâneas devem ficar separadas da revisão desta
preparação. Os comandos de staging abaixo selecionam apenas os 36 arquivos criados ou
modificados por esta tarefa; não adicionam scripts/testes científicos concorrentes.

## Revisão antes do primeiro commit

Comandos PowerShell na raiz. Eles não alteram o remoto. Execute testes conforme
[development.md](development.md); os comandos abaixo revisam o conteúdo do commit:

```powershell
git status --short --branch
git remote -v
git diff --check
git ls-files
.\.venv\Scripts\python.exe scripts/audit_repository.py
git ls-files --others --exclude-standard
git add --dry-run -- .
```

Sem primeiro commit, `git diff --check` sozinho não examina arquivos não rastreados.
Confira também a auditoria, a lista candidata e, depois do staging, o diff do índice.
Se houver alerta de segredo rastreado, interrompa a publicação e informe; não apague
histórico/dados automaticamente. Confirme que `data/` e `models/` oferecem somente
os marcadores `.gitkeep`. Manifestos/relatórios pequenos em `docs/` devem aparecer.

## Criar o primeiro commit local

Após revisar o conteúdo, adicione somente os caminhos desta preparação. `.gitignore`
protege os dados locais; a auditoria deve continuar sem alertas. Estes comandos são
sugestões, não foram executados no índice real:

```powershell
git add -- .gitignore AGENTS.md README.md requirements-frontend.txt .github/pull_request_template.md app/main.py src/pipeline scripts/audit_repository.py scripts/publish_issues.py tests/test_integration_contract.py tests/test_repository_preparation.py docs/architecture.md docs/development.md docs/integration_contract.md docs/team_workflow.md docs/workspace_audit.md docs/publication.md docs/workspace_preparation.md docs/examples docs/tasks
.\.venv\Scripts\python.exe scripts/audit_repository.py
git diff --cached --check
git diff --cached --stat
git diff --cached --name-only
git diff --cached
git commit -m 'chore: prepara contrato e colaboração frontend/backend'
git status --short --branch
```

Esse commit isola a preparação. A base científica preexistente, `requirements.txt`,
marcadores de dados/modelos e o trabalho simultâneo continuam não rastreados até sua
revisão e commits próprios. **Antes do primeiro push do workspace completo**, conclua
essas revisões separadas e confira que os módulos, testes e históricos científicos
necessários também foram versionados, sem binários locais. Não publicar uma base
incompleta por ter feito somente o commit de preparação.

Confirme identidade com `git var GIT_AUTHOR_IDENT` e `git var GIT_COMMITTER_IDENT`
antes do commit. Não invente nome/e-mail nem altere configuração global automaticamente.

Se preferir dividir a entrega, selecione arquivos/hunks explicitamente e use:

1. `chore: preserva base científica e protege dados locais` — módulos, testes e
   registros científicos existentes, requirements original, marcadores e `.gitignore`.
2. `feat: define contrato público e mock de demonstração` — `src/pipeline/`, exemplos
   JSON, testes de contrato e documentação do contrato.
3. `docs: prepara handoff e tickets de Rafael e Emersom` — guias, tickets, scripts de
   auditoria/publicação, testes de preparação, entrada provisória/requirements frontend,
   template de PR, README e AGENTS.

Como não havia histórico inicial, todos os arquivos publicáveis aparecem como novos
no Git, inclusive os científicos preexistentes. O relatório de entrega distingue o
que esta tarefa realmente criou/modificou.

## Publicar somente após autorização explícita posterior

Os próximos comandos alteram o remoto. **Não executar antes da autorização posterior
de Rafael**, de confirmar URL/visibilidade e de concluir a revisão acima. Crie o
repositório no destino confirmado, vazio, sem README inicial, se essa for a decisão do
responsável. Não inventamos URL nem criamos repositório remoto nesta tarefa.

```powershell
gh auth login --hostname github.com
gh auth status --hostname github.com
$repoUrl = Read-Host 'URL oficial do repositório GitHub confirmado'
git remote add origin $repoUrl
git remote -v
git ls-remote --heads origin
```

Se origin já existir, confira-o; não execute `remote add` novamente nem troque a URL
sem conciliar. Para um remoto confirmado **vazio**:

```powershell
git status --short --branch
# Deve falhar com ref inexistente se o remoto estiver realmente vazio:
git fetch origin main
# Confirme novamente ausência de refs; falha de rede/autenticação não prova vazio:
git ls-remote origin
git push --dry-run origin main
git push -u origin main
```

A exceção do primeiro push é ausência de `main` remota, não erro de conexão. Verifique
que `ls-remote` teve exit code zero e nenhuma ref antes de usar esse fluxo. Se existir
`main`, interrompa o fluxo de remoto vazio e concilie a base:

```powershell
git fetch origin main
git log --oneline --left-right HEAD...origin/main
git rev-list --left-right --count HEAD...origin/main
git diff --stat origin/main
```

Não faça merge automático de histórias não relacionadas nem force push. Preserve o
workspace e crie worktree/branch da main remota atualizada para reaplicar somente os
arquivos revisados e abrir PR, conforme [team_workflow.md](team_workflow.md).

Após publicar `main`, os [tickets](tasks/README.md) podem ser publicados com o script
opcional. Execute primeiro a simulação com destino confirmado e use `--publish` somente
com autorização explícita. Contas do time precisam de confirmação antes de atribuições.
Convite de Emersom, aceite e permissões serão feitos pelos responsáveis; esta tarefa
não modifica essas configurações.
