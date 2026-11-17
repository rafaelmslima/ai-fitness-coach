# Registro do planejamento das entregas — 17/11/2026

## Base e preservação

Antes da análise: status, remotes, fetch origin main e comparação de commits. A main
local/remota estava em 2ca1fd06daa5a760eef26f1bec2acf940c9bb190, divergência 0/0.
O workspace principal contém código/relatórios científicos e RA-03 ainda não publicados.
Nenhuma dessas alterações foi sobrescrita, movida ou incorporada por este planejamento.

Lista de arquivos documentais desta mudança: [changed_files.json](changed_files.json).
Verificações estruturais e preservação do bundle: [validation_result.json](validation_result.json).

A preparação de stack está no PR #20, ainda draft/open. Sua branch
chore/architecture-v2 (14d344540759bb059391a4cc19b842000d6c6c4d) foi buscada e comparada
com a main atual: um commit à frente, zero atrás. Esta tarefa usa worktree própria
e branch docs/release-roadmap-1-2 baseada nela; não faz merge nem push na main.

Somente Markdown e JSON de planejamento são alterados. Código de modelos, API,
frontend, OpenAPI, dependências, dados e treinamento não mudam. Foi registrado SHA-256
dos seis arquivos do bundle RF antes do trabalho; a verificação final compara esses
mesmos arquivos sem carregar o modelo. Não houve inferência, treino ou novos downloads.

## Evidências e limitações

O relatório local da Etapa 5.1 confirma 200 árvores, dez participantes/282 janelas
no experimento, com treino em cinco pessoas/155 janelas. Teste reservado: 79/82,
96,34% de acurácia, macro-F1 0,9596. Os 319 testes de software são o resultado daquela
etapa, não uma nova execução desta tarefa. O classificador só conhece três exercícios,
sem classe de repouso; essas métricas não se transferem para atividade/repouso.

RA-03 possui evidência local posterior da Etapa 5.2 (348 testes e motor validado),
com publicação/revisão próprias. A Issue #3 contém registro de progresso; permanece
com o estado do GitHub preservado. Esta tarefa não refaz o motor nem encerra sua Issue.

Na conferência final, a outra execução já havia criado implementação preliminar de
RA-04 (Etapa 5.3, 381 testes registrados). Referências humanas dos clipes e avaliação
quantitativa continuam pendentes, com MAE/fração exata null. Isso não é aceite completo
do contador. A prioridade passa a ser concluir essa validação humana/publicação e
seguir para RA-05, sem refazer o trabalho local. Esses testes são da outra etapa.

## Organização remota

Repositório confirmado: rafaelmslima/ai-fitness-coach. Antes da atualização havia
19 Issues e o PR #20. Todos os IDs existentes foram consultados, inclusive encerrados;
RA-09..12 e EM-12 estavam livres. Comentários, estados, títulos e assignees anteriores
são preservados; corpo recebe somente nota delimitada de release. EM-01/02/03 mantêm
corpo e milestone históricos. Novas atribuições usam somente contas confirmadas.

Os 16 tickets ativos anteriores pertencem à entrega 1.0. As cinco melhorias futuras
pertencem à entrega 2.0 e têm gate de aceite do MVP, enhancement/future-release/
priority-low e dependências documentadas. Os quatro milestones antigos por área ficam
abertos como histórico, sem exclusão ou declaração automática de aceite. A associação
atual de cada Issue está em github_sync_result.json e no índice de tickets.

Projects não foi alterado: a consulta retornou ausência de escopo read:project. Não
foram ampliados tokens/permissões nem criado Project substituto. Backups remotos
completos ficam somente em .local, sem publicação de credenciais.

## Verificação deste planejamento

- 24 IDs de planejamento únicos; dependências conhecidas e grafo sem ciclos.
- Nenhuma dependência direta ou transitiva 1.0 aponta para ticket 2.0.
- As cinco melhorias futuras têm gate mvp-1.0-accepted e prioridade baixa.
- Quatro testes existentes de integridade/histórico de backlog passaram.
- Auditoria de arquivos e diff --check aprovados nas verificações da branch.
- Schema/runtime v1 preservado: nenhum rest ou indicador de atividade foi acrescentado.
- Históricos de arquitetura/roadmap/índice/mapa anteriores arquivados como documentos.

Os novos testes científicos não foram repetidos porque nenhuma implementação foi
alterada. A conferência remota final valida as associações e preservação por Issue,
evitando confiar somente em contadores de milestone que podem ter atualização tardia.

## Próximos tickets

Rafael: concluir publicação/revisão de RA-03 e priorizar RA-04, depois RA-05; RA-07
pode avançar em paralelo. Emersom: EM-06 e EM-07, depois as telas e integração 1.0.
RA-09..12/EM-12 ficam para depois do MVP entregue, sem interromper essas frentes.
