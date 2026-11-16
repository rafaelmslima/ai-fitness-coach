# Entrega — preparação do workspace, 16/11/2026

Este relatório registra a preparação anterior ao primeiro push. A publicação posterior
autorizada e as verificações do clone estão em [github.md](github.md).

Preparação local para Rafael (ML + Backend) e Emersom (Frontend), baseada na arquitetura
v1.0 fornecida em PDF. Nenhuma funcionalidade futura de ML, contagem, upload ou tela de
resultados foi implementada. A entrada Streamlit é provisória; o classificador continua
em desenvolvimento. A auditoria e a identificação da fonte estão em
[workspace_audit.md](workspace_audit.md).

## Estrutura final

```text
.github/pull_request_template.md
AGENTS.md
README.md
.gitignore
requirements.txt                     # científico existente, preservado
requirements-frontend.txt            # Streamlit + pytest, ambiente independente
app/main.py                         # entrada provisória executável
src/
  data/                             # módulos científicos existentes e trabalho paralelo
  pose/                             # MediaPipe/qualidade existentes
  features/                         # geometria e agregação existentes
  models/                           # código de treino/inferência futuro
  counting/                         # contadores futuros
  reporting/                        # relatórios científicos existentes
  pipeline/
    __init__.py                     # fachada pública
    contract.py                     # AnalysisResult, tipos e invariantes
    service.py                      # analyze_video: indisponibilidade explícita
    demo.py                         # mock DEMONSTRAÇÃO, opt-in
scripts/
  audit_repository.py               # candidatos ao commit e arquivos rastreados
  publish_issues.py                 # plano local; publicação exige --publish
  ...                               # scripts científicos preservados
tests/
  test_integration_contract.py
  test_repository_preparation.py
  ...                               # suíte científica e novos testes de outra execução
docs/
  architecture.md
  development.md
  integration_contract.md
  team_workflow.md
  workspace_audit.md
  publication.md
  workspace_preparation.md
  examples/analysis_{success,error,low_quality}.json
  tasks/README.md + RA-01..RA-06.md + EM-01..EM-05.md
  reports/, manifests/, models/, ... # documentação/proveniência existentes preservadas
data/raw/, data/processed/           # locais; somente .gitkeep é publicável
models/                             # binários locais; somente .gitkeep é publicável
.venv/                              # ambiente científico preservado, ignorado
.venv-frontend/                     # ambiente novo de verificação, ignorado
.local/                             # verificações/temporários locais ignorados
.git/                               # Git local inicializado, sem remoto/commits
```

## Arquivos desta preparação

Modificados: `.gitignore`, `README.md` e `docs/architecture.md`. O texto científico
anterior de README/arquitetura foi mantido e identificado como histórico; a seção de
versionamento do README foi atualizada. Nenhum relatório/manifesto foi reescrito.

Criados (33 arquivos publicáveis):

- `AGENTS.md`, `.github/pull_request_template.md`, `app/main.py`, `requirements-frontend.txt`.
- `src/pipeline/__init__.py`, `contract.py`, `service.py`, `demo.py`.
- `scripts/audit_repository.py`, `scripts/publish_issues.py`.
- `tests/test_integration_contract.py`, `tests/test_repository_preparation.py`.
- `docs/development.md`, `integration_contract.md`, `team_workflow.md`,
  `workspace_audit.md`, `publication.md`, `workspace_preparation.md`.
- Os três JSONs em `docs/examples/`.
- `docs/tasks/README.md` e os 11 tickets Markdown.

Também foram criados Git local, ambiente `.venv-frontend` e verificações locais
ignoradas. O ambiente científico original e `requirements.txt` foram preservados.

## Preservação e alterações simultâneas

O inventário inicial registra 2.084 arquivos/10.181.186.298 bytes, com SHA-256,
excluindo caches/ambientes virtuais. Na conferência: **2.079 inalterados**, três
modificados nesta preparação e dois scripts modificados simultaneamente por outra
execução: `scripts/expand_dataset.py` e `scripts/prepare_review_round2.py`.
**Nenhum arquivo inicial foi removido**. Dados, modelos, `docs/reports/`,
`docs/manifests/` e `docs/models/` do inventário mantiveram os mesmos hashes.
Resumo local: `.local/preservation_check.json`; baseline completo fica no temporário
local, sem publicar o inventário de caminhos/dados.

Também surgiram `src/data/parallel_acquisition.py`, `src/data/expansion_review.py`,
testes de ampliação/aquisição e arquivos de download/estado em `data/raw/`.
Essas mudanças não foram feitas por esta tarefa e não foram revertidas. A aquisição
simultânea não significa que a Etapa 4.3.1 está concluída. Revise com o responsável
antes de incluir todo o workspace no primeiro commit. Não há staging/commit real.
Rafael confirmou a separação: as alterações da outra execução ficam fora da revisão
funcional desta preparação. A suíte completa e a auditoria de segurança abrangem o
workspace observado, sem substituir a revisão própria dessas alterações. O guia de
publicação oferece staging explícito somente dos 36 arquivos desta preparação.

## Contrato e início do frontend

Fachada: `from src.pipeline import AnalysisResult, analyze_video`.
Assinatura: `analyze_video(video_path: str) -> AnalysisResult`, com nove campos:
status, exercise, repetitions, confidence, warnings, message, duration_seconds,
processed_frames. A função real retorna `BACKEND_NOT_READY`; não lê arquivos nem
aciona mock. O mock explícito é `src.pipeline.demo.analyze_video_demo`, com sucesso,
erro e baixa qualidade rotulados DEMONSTRAÇÃO e `confidence=None`.
Tipos, convenções de erro, JSONs e troca pela implementação real estão no
[contrato](integration_contract.md).

Emersom começa pelo [guia de desenvolvimento](development.md). Em clone novo, crie
`.venv` com Python 3.14, instale `requirements-frontend.txt` e execute:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

Nesta máquina, a instalação de teste independente usa:

```powershell
.\.venv-frontend\Scripts\python.exe -m streamlit run app/main.py
```

Isso abre a entrada provisória; a implementação da interface continua em EM-01/02/03.

## Tickets preparados

| Rafael | Emersom |
| --- | --- |
| RA-01 — dados elegíveis | EM-01 — estrutura Streamlit |
| RA-02 — baseline/Random Forest | EM-02 — upload MP4 e temporários |
| RA-03 — inferência | EM-03 — processamento e resultados com mock |
| RA-04 — contagem | EM-04 — integração real |
| RA-05 — pipeline analyze_video | EM-05 — polimento e documentação |
| RA-06 — testes e handoff | |

Todos têm responsável, descrição, dependências, entregáveis e checklist de aceite.
[Índice e dependências](tasks/README.md). O script sem argumentos apenas imprime o
plano local, sem chamadas ao GitHub. A publicação posterior exige destino confirmado,
autenticação válida, autorização e `--publish`; compara origin/main e evita duplicatas
por ID em Issues abertas/fechadas, sem atribuir contas desconhecidas.

## Validações

- Baseline existente: **235 testes passaram**; temporário padrão inacessível foi
  substituído por diretório novo em `.local`, sem modificar o código científico.
- Testes novos de contrato/preparação: **38 passaram** no backend e no frontend.
- Suíte completa mais recente: **288 testes passaram em 11,17 s**, incluindo novos
  testes da execução simultânea. Uma execução anterior teve 285; o número aumentou
  porque testes foram acrescentados durante a preparação.
- `pip check`: aprovado no `.venv` científico e no `.venv-frontend`.
- Imports públicos e mock funcionaram com `python -S`, sem bibliotecas de terceiros.
- Streamlit 1.67.0 instalado em Python 3.14.7; `AppTest.from_file('app/main.py').run()`
  renderizou a entrada provisória sem exceções. Aviso de contexto em modo de teste
  foi emitido, sem falha.
- JSONs de sucesso/erro/baixa qualidade foram gerados do mock e são serializáveis
  sem NaN. Valores de confiança, duração e frames permanecem ausentes no mock.
- Auditoria de candidatos: sem alertas de tamanho/binários/segredos/caminhos pessoais
  na última execução. É busca por padrões, complementada por revisão humana do diff.
- Revisão final: **148 arquivos candidatos, 1.545.839 bytes**. `git diff --check`
  passou; o diff completo dos candidatos também passou em `git diff --cached --check`
  usando índice e objetos temporários em `.local/`. O índice real permaneceu vazio.
  O tamanho acima é o snapshot antes de acrescentar estas linhas de relatório; poderá
  variar com a execução simultânea. Nenhum vídeo, array ou binário de modelo é candidato.
- Dados/modelos locais excluídos; manifestos/relatórios/proveniências leves incluídos.
- Plano local de Issues verificado sem rede; nenhuma publicação foi testada no remoto.

## Git, primeiro commit e pendências

Git local: `main`, sem commits, índice real vazio, sem origin. Não existem histórico
ou arquivos já rastreados; por isso não há histórico de segredos a limpar. Sem URL
oficial, main remota não foi verificada. GitHub CLI instalado, autenticação inválida.
Nenhum push, Issue, label, convite, permissão ou configuração de branch foi alterado.

Os comandos exatos para revisar, adicionar arquivos, criar o primeiro commit,
autenticar, conferir remoto vazio/existente e publicar estão em
[publication.md](publication.md), junto da sugestão de três commits organizados.
Publicação, inclusive Issues, permanece condicionada à autorização explícita posterior.
URL/visibilidade, conta de Emersom, convite, aceite e permissões ainda precisam de
definição. Contrato e arquivos compartilhados precisam de revisão de ambos.
