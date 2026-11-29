# Tickets e dependências

## Atualização local — Etapa 5.2

Etapa 5.3.1: as nove referências humanas da RA-04 foram registradas e comparadas
em uma única rodada v2. Há suporte preliminar à rosca alternada, 406 testes e
cinco divergências de contagem ainda documentadas. [Comparação](../counting_refinement_v2.md).
A Issue permanece aberta para aceite/publicação; não é avaliação externa independente.

Etapa 5.3: RA-04 tem contador preliminar e 381 testes passando, com revisão de
contagens humanas dos recortes exatos ainda pendente. [Detalhes](RA-04.md).
A Issue permanece aberta; não há precisão quantitativa de contagem demonstrada.

RA-03 possui implementação e validação local do motor de vídeo, com 348 testes e
`pip check` sem conflitos; veja [RA-03](RA-03.md) e [motor de inferência](../video_inference.md).
O código desta etapa ainda não foi publicado/mesclado. A Issue permanece aberta,
e isso não conclui a integração RA-05, a API ou o frontend. A descrição de todos os
tickets como planejados abaixo é o registro histórico da preparação inicial.

Fonte: arquitetura v1.0 de 16/11/2026, identificada em [workspace_audit.md](../workspace_audit.md).
Todos os tickets estão **planejados**. Preparar contrato/mock/entrada provisória não
encerra nenhum ticket. Responsáveis são nomes do time; contas GitHub não foram
confirmadas para atribuição. Os tickets foram publicados nas
[Issues do repositório](https://github.com/rafaelmslima/ai-fitness-coach/issues).

| Ticket | Responsável | Dependências | Entrega |
| --- | --- | --- | --- |
| [RA-01](RA-01.md) | Rafael | Etapa 4.3.1 + revisão humana | Dados elegíveis congelados |
| [RA-02](RA-02.md) | Rafael | RA-01 | Baseline e Random Forest avaliados |
| [RA-03](RA-03.md) | Rafael | RA-02 | Inferência e esquema de features |
| [RA-04](RA-04.md) | Rafael | Poses/features; paralelo a RA-03 | Contadores das três classes |
| [RA-05](RA-05.md) | Rafael | RA-03 + RA-04 | Pipeline real analyze_video |
| [RA-06](RA-06.md) | Rafael | RA-05 | Testes e handoff real |
| [EM-01](EM-01.md) | Emersom | Contrato preliminar (disponível) | Estrutura Streamlit |
| [EM-02](EM-02.md) | Emersom | EM-01 | Upload e temporários |
| [EM-03](EM-03.md) | Emersom | EM-02 + contrato (disponível) | Resultados com mock |
| [EM-04](EM-04.md) | Emersom | EM-03 + RA-05 + RA-06 | Integração real |
| [EM-05](EM-05.md) | Emersom | EM-04 | Polimento e demonstração |

RA-04 pode começar com as poses/features existentes; a escolha automática do contador
depende de RA-03 na integração RA-05. Emersom começa EM-01/02 agora e EM-03 com o
mock; treino e aquisição não bloqueiam esses tickets. O checkpoint para troca pelo
backend real ocorre após RA-06 e EM-03. Contrato e mudanças compartilhadas são revistos pelos dois.

## Publicação posterior de Issues

Os 11 tickets e as labels foram publicados após autorização de Rafael. Os corpos
Markdown continuam sendo a fonte versionada. A lista atual está nas Issues do
repositório; o script pode consultar o destino e pular os IDs já existentes.
O script usa arquivos locais como fonte; não cria PRs, não encerra Issues e não atribui
contas não confirmadas. Dependências usam IDs estáveis, sem números inventados.

```powershell
# Plano local, sem rede e sem alterar arquivos:
.\.venv\Scripts\python.exe scripts/publish_issues.py

# Após configurar origin e autenticar, simulação com consulta ao destino:
$repo = Read-Host 'Repositório oficial no formato OWNER/REPO'
.\.venv\Scripts\python.exe scripts/publish_issues.py --repo $repo

# Somente após autorização explícita posterior para publicar Issues:
.\.venv\Scripts\python.exe scripts/publish_issues.py --repo $repo --publish
```

Com `--repo`, o script compara identidade com origin de fetch/push e com GitHub.
Com `--publish`, atualiza/verifica a main antes de criar labels ausentes e Issues.
Lista Issues abertas **e fechadas** com paginação e pula IDs já existentes, inclusive
em retomadas. Não executar duas instâncias simultâneas: GitHub não oferece criação
atômica por ID; outro operador pode criar uma Issue entre consulta e criação.
Labels: frontend, backend, machine-learning, documentation e testing.
