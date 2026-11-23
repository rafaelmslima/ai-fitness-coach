# Auditoria e entrega da arquitetura v2.0

Data: 16/11/2026. Fonte de escopo: pedido de evolução v2.0 anexado pelo usuário.
Nenhum dado foi baixado e nenhum treinamento foi executado por esta tarefa.

## Git e preservação

Antes da análise foi executado status, identificado origin e feito fetch origin main.
HEAD e origin/main estavam em `2ca1fd06daa5a760eef26f1bec2acf940c9bb190`, divergência
0/0. O workspace principal estava sujo, com relatórios, manifestos e código científico
não publicado. Durante a tarefa surgiram ainda arquivos de primeiro experimento.

A implementação arquitetural foi isolada em `chore/architecture-v2`, worktree
`.local/worktrees/architecture-v2`, criada da main remota atualizada. Não foram
incorporadas as alterações científicas paralelas nem alterados seus arquivos,
requirements, dados ou ambientes. Sem merge, reset, clean, exclusão ou force push.
Nenhuma alteração de código desta tarefa é publicada diretamente na main.

## Estado real encontrado

| Área | Evidência | Limite da conclusão |
| --- | --- | --- |
| Streamlit na main | Entrada provisória app/main.py. | Não representa o código mais recente de Emersom. |
| Streamlit na branch | feature/em-01-streamlit, commit 4d7d0c01787a1570f048899af34f5dbe2b210426: upload MP4/50 MiB, prévia, temporários, resultado e modo demo; seis arquivos. | Nenhum PR encontrado na auditoria; não foi feito merge nem encerrado ticket por presença de código. |
| Ciência local | 82 segmentos, dez participantes, 328 janelas, 282 completas candidatas; revisão dos 13 overlays novos registrada. | Não implica API ou pipeline de produto disponíveis. |
| Treinamento local | Código de primeiro experimento/inferência e bundle com random_forest.joblib, dummy.joblib, esquema e artifact_receipt.json surgiram em outra execução. | Não repetir treino; revisão/publicação e aceite de RA-02/03 continuam próprios. Nenhuma métrica foi inventada nesta tarefa. |
| Backend publicado | src.pipeline.analyze_video retorna BACKEND_NOT_READY. | HTTP real e motor integrado ainda dependem dos tickets. |

O contexto é temporal: o trabalho científico continua fora desta worktree. O bundle
local foi apenas inspecionado por metadados, sem executar inferência/treino. Esta
auditoria não certifica avaliação final ou transforma existência de artefato em aceite.
Os hashes/tamanhos dos três arquivos do recibo local (Random Forest, baseline e
esquema) foram conferidos e coincidiram. Há, portanto, artefato treinado **local**, mas
isso não equivale a pipeline online integrado nem a modelo publicado nesta branch.

## GitHub antes da reorganização

Destino confirmado: repositório privado
[rafaelmslima/ai-fitness-coach](https://github.com/rafaelmslima/ai-fitness-coach).
O conector GitHub não tem acesso a esse repositório; GitHub CLI autenticado foi usado.
Issues RA-01..06 = #1..6; EM-01..05 = #7..11. Todas abertas, sem assignees e sem
milestones na auditoria. Não foram encontrados PRs. Havia main e a branch Streamlit.

As contas não foram inferidas para atribuição: Rafael é o proprietário autenticado
rafaelmslima; a conta de Emersom não foi confirmada. Responsáveis por função constam
nos tickets; as atribuições GitHub existentes são preservadas.

Projects: consulta indisponível porque o token não possui `read:project`. Nenhum
Project, convite, permissão, escopo de token ou configuração de branch é alterado.
Isso não bloqueia atualização das Issues/labels/milestones autorizadas.

## Entrega preparada

- Arquitetura/ADR, fluxo, roadmap e diagramas Mermaid; versões anteriores arquivadas.
- Contratos Pydantic, OpenAPI 3.1, tipos TS equivalentes e cliente multipart validado.
- `.env.example` sem credenciais, limites/CORS/portas documentados.
- Mock explícito sem métricas fictícias; procedência acompanha o resultado.
- Estrutura frontend, dependências/lockfile, tokens e entrada estática provisória.
- 19 tickets locais com todos os campos; oito novos e onze IDs preservados.
- Sincronizador com simulação, backup, deduplicação, histórico e referências cruzadas.

Não há servidor FastAPI executável, telas React, fila, autenticação, banco, pagamentos
ou histórico persistente implementados. A existência de build não conclui EM-06.

## Verificações

- 44 testes de contrato Python passaram; com os quatro testes do backlog, 48 passaram.
- Suíte científica/publicada na worktree: 290 passaram, três pulados (dois exigem
  dados locais; o módulo API exige ambiente com requirements-api.txt).
- Cinco testes TypeScript passaram, incluindo multipart, erros e ausência de fallback.
- Typecheck e build do placeholder Vite passaram; pip check do ambiente API aprovado.
- OpenAPI validado por openapi-spec-validator e comparado à exportação dos modelos.
- Auditoria de candidatos sem alertas de segredo/tamanho/binário/caminho pessoal.
- A proteção histórica para vídeo .ts foi mantida e ganhou exceção para fonte TypeScript
  sob frontend/. Dados, modelos, node_modules, dist, ambientes e temporários ficam fora.

Os resultados finais do GitHub, URLs e milestones estão em docs/tasks/github_map.json
e no índice de tickets após a sincronização. Consulte também o PR da branch para a
lista efetiva dos arquivos criados/modificados e os resultados finais da revisão.

Reorganização efetivada: oito Issues existentes tiveram escopo atualizado, três
históricas Streamlit ficaram com corpo intacto, oito novas foram criadas (#12 a #19)
e quatro milestones foram organizadas. As 19 permanecem abertas, sem mudanças nos
assignees/comentários. A verificação está em
[github_sync_verification.json](tasks/github_sync_verification.json).
Arquivos desta mudança: [architecture_v2_changes.json](architecture_v2_changes.json).

## Próximos tickets

Rafael: concluir revisão/publicação do experimento RA-02 em andamento e validar RA-03;
RA-07 pode começar em paralelo. Emersom: EM-06, seguido de EM-07, preservando Streamlit.
Integração real depende de RA-08 e EM-04. Estados/aceites não são alterados por migração.
