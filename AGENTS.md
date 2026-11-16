# Regras de colaboração

Antes de analisar, diagnosticar, planejar ou implementar em um repositório Git:

1. Execute `git status --short --branch` e `git remote -v`.
2. Identifique o remoto correto e execute `git fetch origin main` (ou equivalente).
3. Compare `HEAD` com `origin/main`: `git log --oneline --left-right HEAD...origin/main`
   e `git rev-list --left-right --count HEAD...origin/main`.
4. Se a base estiver atrasada, preserve as alterações locais e use branch/worktree isolada
   criada da main remota atualizada. Não diagnostique usando base antiga. Se houver uma
   branch exigida pela tarefa, confira e concilie sua diferença antes de prosseguir.
5. Repita a verificação antes de merge, migrations, deploy ou OTA. Confira numeração e
   dependências das migrations contra a main e o banco de destino, quando existirem.
6. Se fetch não for possível, declare que a main remota não foi verificada. Não afirme
   que a base está atualizada. Sem remoto ou sem primeiro commit, registre essa condição.

Nunca sobrescreva ou descarte alterações do usuário. Não use automaticamente `git rm`,
`git reset --hard`, `git clean` ou force push. Preserve dados, resultados científicos,
relatórios, manifestos e históricos; não mova arquivos sem necessidade.

Rafael: `src/`, `scripts/`, processamento e testes correspondentes.
Emersom: `app/`, interface e testes correspondentes.
Contrato público, dependências e arquivos compartilhados requerem revisão dos dois.
Não implemente treinamento ou funcionalidades futuras como parte de tarefas de preparação.
Não publique, faça push, crie Issues ou altere permissões remotas sem autorização explícita.
