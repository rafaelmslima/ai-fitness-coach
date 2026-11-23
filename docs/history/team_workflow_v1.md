# Colaboração, branches e Pull Requests

Rafael cuida principalmente de `src/`, `scripts/` e testes de processamento.
Emersom cuida de `app/`, testes de interface e sua documentação. Contrato público,
requirements, README e arquivos compartilhados exigem revisão dos dois.
Não criar lógica paralela de features/contagem no frontend.

## Antes de qualquer tarefa

```powershell
git status --short --branch
git remote -v
git fetch origin main
git log --oneline --left-right HEAD...origin/main
git rev-list --left-right --count HEAD...origin/main
```

Identifique o remoto correto antes do fetch. Os dois números são commits exclusivos
de HEAD e de origin/main. Se fetch falhar, a main não foi verificada: não afirmar
que está atualizada. Se estiver atrasado/divergente, não diagnosticar/implementar na
base antiga. Preserve a pasta atual e use uma worktree nova da referência atualizada:

```powershell
# Caminho novo dentro do workspace; worktrees/ fica ignorado.
New-Item -ItemType Directory -Force .local/worktrees | Out-Null
git worktree add -b feature/em-01-streamlit .local/worktrees/em-01 origin/main
Set-Location .local/worktrees/em-01
```

Não recriar a branch se já existir. Escolha nome/diretório novos ou concilie a branch
exigida pela tarefa. Não use reset/clean para sincronizar; não sobrescreva alterações.
Para iniciar de base já atualizada e workspace limpo:

```powershell
git switch -c feature/em-02-upload origin/main
```

Outros nomes: `feature/ra-02-random-forest`, `feature/em-01-streamlit`.
Consulte [o índice](tasks/README.md) e cite o ID do ticket nos commits/PRs.

## Desenvolver, revisar e publicar uma branch

1. Implemente somente o ticket e seus testes pertinentes; combine alterações compartilhadas.
2. Execute testes e `pip check` conforme [development.md](development.md).
3. Execute `python scripts/audit_repository.py`, confira `git diff --check` e revise o diff.
4. Adicione arquivos específicos e confira o índice, inclusive tamanhos/segredos.
5. Faça commit claro; exemplos: `feat: EM-01 cria estrutura Streamlit`,
   `test: RA-06 cobre vídeo sem pose`, `docs: esclarece confiança do contrato`.
6. Publique a branch quando autorizado e abra PR para `main`, usando o template.
7. O outro integrante revisa comportamento, diff, execução e limites; ambos revisam
   contrato/dependências. Após aprovação e verificações, o responsável integra.

```powershell
# Exemplo para EM-01; revise a lista antes de executar:
git add -- app/main.py
git diff --cached --check
git diff --cached
git commit -m 'feat: EM-01 cria estrutura Streamlit'
git push -u origin feature/em-01-streamlit
gh pr create --base main --head feature/em-01-streamlit --fill
```

Antes de merge, migration, deploy ou publicação OTA, repita fetch e comparação contra
a main atual. Se surgirem migrations, confira numeração/dependências também contra o
banco de destino. Esta preparação não inclui migrations, banco, deploy ou OTA.

Não versionar vídeos, datasets, modelos volumosos, `.env`, credenciais ou caminhos
pessoais. `.gitignore` não protege arquivos já rastreados nem remove o histórico.
Se encontrar segredo rastreado, interrompa publicação e informe; não reescreva histórico
automaticamente. Relatórios, manifestos pequenos e decisões humanas devem permanecer.

## Checkpoints do time

- Agora: Rafael inicia RA-01; Emersom inicia EM-01/02 com contrato/mock.
- Depois: RA-02/03 e RA-04 em paralelo; EM-03 exercita os três cenários.
- Integração: RA-05/06 + EM-04, com MP4 real autorizado e temporários verificados.
- Entrega: avaliação real/limitações de Rafael e EM-05, demonstração conjunta.

A URL oficial, convite/aceite de Emersom e permissão adequada ainda precisam ser
definidos pelos responsáveis. Não foram alteradas configurações de branches, permissões
ou colaboradores. O primeiro push tem instruções em [publication.md](publication.md).
