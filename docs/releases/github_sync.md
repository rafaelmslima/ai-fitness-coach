# Organização do GitHub por entrega do produto

Destino: `rafaelmslima/ai-fitness-coach`, confirmado por origin e pela conta autenticada.
Esta reorganização de Issues/milestones foi autorizada no pedido de 17/11/2026.
O planejamento atual é [release_plan.json](release_plan.json); o resultado efetivo e
as URLs ficam em [github_sync_result.json](github_sync_result.json) e no índice de tickets.

## Procedimento aplicado e regras para reaplicação

1. Conferir branch, workspace, fetch origin main e divergência. Quando usar a branch
   arquitetural ainda em revisão, comparar também sua base com a main atualizada.
2. Consultar Issues abertas **e encerradas**, responsáveis, comentários e milestones;
   guardar snapshot local em .local, sem credenciais.
3. Reservar RA-09..12 e EM-12 somente se livres ou equivalentes ao escopo. Em conflito,
   escolher os próximos IDs da família e registrar requested_id → id no mapa; nunca
   sobrescrever uma Issue de outro escopo.
4. Criar/reutilizar milestone 1.0 funcional e separar o milestone 2.0 futuro. Não confundir
   “Milestone 1 — Machine Learning” (recorte histórico) com o produto 1.0 completo.
5. Mover os 16 tickets ativos anteriores para a entrega 1.0, preservando seus estados,
   títulos, labels, assignees e comentários. Acrescentar nota de limite de release ao
   corpo atual, sem apagar texto/progresso. EM-01/02/03 mantêm corpo e milestone históricos.
6. Criar as cinco melhorias futuras com enhancement, machine-learning/backend ou
   frontend, future-release e priority-low. Atribuir somente contas confirmadas.
7. Ligar dependências somente no sentido MVP → melhorias futuras. Nenhum aceite ou
   dependência 1.0 pode apontar para RA-09..12/EM-12. Gate 1.0 exige revisão real da entrega.
8. Conferir via cada Issue suas milestones, referências e responsáveis, além das
   contagens do milestone (que podem levar tempo para refletir alterações).

O GitHub só permite um milestone por Issue. Os quatro recortes anteriores por área
continuam abertos como histórico, com descrição de encaminhamento; não foram
excluídos nem considerados concluídos. Backend/frontend/ML continuam identificados
pelas labels e pelos tickets. Nenhuma data de entrega foi inventada.

## Utilitários anteriores

scripts/publish_issues.py e scripts/sync_backlog_v2.py são utilitários da organização
anterior. **Não executar --apply/--publish para reaplicar este plano atual**: sua
configuração é histórica e pode restaurar recortes/corpos anteriores. Nenhum script
de implementação foi modificado nesta tarefa somente documental. Para uma alteração
posterior, partir do plano atual e de um novo snapshot remoto, com autorização própria.

## Contas e Project

Rafael foi confirmado pela sessão GitHub autenticada como rafaelmslima. A conta de
Emersom requer confirmação explícita antes de atribuir EM-12; autoria de branch ou
presença como colaborador é evidência para perguntar, não permissão para presumir.
As atribuições anteriores não são alteradas.

A consulta ao Project continua sem acesso: falta `read:project` no token. Nenhum
Project ou escopo de token foi alterado, e não foi criado quadro substituto. Essa
limitação não bloqueia o backlog/milestones autorizados nem a entrega do MVP.
