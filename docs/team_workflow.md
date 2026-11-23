# Colaboração v2.0 — Rafael e Emersom

Rafael: src/, scripts/, ML, backend/API e respectivos testes. Emersom: frontend/,
testes web e documentação; app/ permanece o protótipo Streamlit. Contratos Python/TS/
OpenAPI, requirements e arquivos compartilhados são revisados pelos dois. Não editar
arquivos da outra frente sem combinar. O [fluxo v1](history/team_workflow_v1.md) é histórico.


## Prioridade por entrega do produto

O MVP 1.0 é a prioridade absoluta. Os atuais tickets de inferência/contagem/API/React
seguem em paralelo conforme dependências; RA-09..12 e EM-12 só começam depois da
entrega comprovada 1.0. Nenhum requisito de 1.0 depende da evolução hierárquica.
Baixa qualidade não é rótulo de repouso. Aprendizado ativo/retreinamento periódico
não são requisitos de nenhuma dessas entregas.

O plano atual é docs/releases/release_plan.json. Os quatro milestones anteriores eram
recortes por área e ficam como histórico; a execução agora é agrupada por release.
Os utilitários antigos scripts/sync_backlog_v2.py e scripts/publish_issues.py refletem
o backlog anterior: **não reaplicá-los para esta reorganização**, pois restaurariam
milestones/corpos antigos. Use docs/releases/github_sync.md para o procedimento atual.

Responsáveis por função não mudam. Contas precisam ser confirmadas antes de atribuir;
assignees/comentários/estados existentes são preservados. Publicação de código científico
e revisão de aceite não são substituídas por uma atualização de planejamento.

## Regra obrigatória antes de qualquer tarefa

```powershell
git status --short --branch
git remote -v
git fetch origin main
git log --oneline --left-right HEAD...origin/main
git rev-list --left-right --count HEAD...origin/main
```

Identifique o remoto correto. Se fetch falhar, declare a main não verificada. Não
analisar/implementar em base atrasada. Preserve alterações e use worktree nova:

```powershell
New-Item -ItemType Directory -Force .local/worktrees | Out-Null
git worktree add -b feature/em-06-react-foundation .local/worktrees/em-06 origin/main
```

Escolha nome/diretório novos se existirem. Nunca usar reset --hard, clean, git rm ou
force push automaticamente. Se a tarefa exigir branch específica, confira e concilie
sua divergência. A worktree desta preparação é chore/architecture-v2; não agrega o
treinamento local nem a branch feature/em-01-streamlit por merge automático.

## Trabalhar por ticket

1. Leia docs/tasks/README.md e o ticket; confirme dependências/estado real.
2. Crie branch de origin/main atualizada, com workspace limpo ou worktree isolada.
3. Faça só o escopo e teste os estados reais/demo/erro; não duplicar ciência na UI.
4. Confira diff --check e auditoria de arquivos; adicione caminhos explícitos.
5. Commit claro com ID; publique branch quando autorizado e abra PR para main.
6. Outro integrante revisa; ambos revisam contratos/dependências. Nenhuma Issue é
   concluída apenas pela presença de código ou pela migração.

Branches sugeridas: feature/ra-07-fastapi, feature/ra-08-api-integration,
feature/em-06-react-foundation, feature/em-07-design-system,
feature/em-09-video-upload e feature/em-10-results-dashboard.

Antes de merge, migration, deploy ou OTA, repita fetch/comparação; confira migrations
contra main e banco de destino se vierem a existir. Esta preparação não cria banco,
migrations ou deploy. Não publicar código na main sem autorização.

## Ambientes e verificação

- Web: frontend/README.md, npm.cmd ci, typecheck, test e build. Node 24.19.0 validado.
- Contratos API: requirements-api.txt em .venv-api separado; Pydantic v2, Python 3.14.
- Ciência: requirements.txt e ambiente existentes; não instalar/atualizar dependências
  sobre um treino ativo. Novas dependências/artefatos científicos seguem revisão própria.
- Streamlit: requirements-frontend.txt e app/ preservados. A branch de Emersom contém
  a implementação mais recente auditada; não presumir que ela está integrada na main.

Não publicar vídeos, dados, modelos binários, .env ou credenciais. .env.example contém
apenas configuração pública. A exceção para frontend/**/*.ts mantém TypeScript
versionável sem remover a proteção histórica de vídeos MPEG-TS.

## Backlog GitHub e revisão

IDs RA/EM preservados, Issues abertas e fechadas consultadas antes de criar novas.
EM-01/02/03 mantêm corpo/histórico de Streamlit; EM-04/05 evoluem para web/REST.
Não alterar responsáveis sem contas confirmadas. Comentários e estados existentes
não são modificados pelo script de sincronização. Confira o mapa em docs/tasks/.

O procedimento atual é docs/releases/github_sync.md, com plano por entrega em
docs/releases/release_plan.json. scripts/sync_backlog_v2.py e scripts/publish_issues.py
ficam como utilitários históricos da organização anterior; não reaplicar suas mutações
sobre o plano atual. Toda atualização posterior exige snapshot remoto, verificação de
IDs abertos/encerrados e autorização própria, sem exclusão de histórico.

Projects só será alterado quando houver acesso/capacidade: o token auditado não tem
read:project. Não ampliar escopos ou permissões de colaboradores automaticamente.
