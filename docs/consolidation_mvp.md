# Etapa 5.7 — Consolidação do MVP antes da RA-08

O repositório autenticado é `rafaelmslima/ai-fitness-coach`. Na auditoria,
`origin/main` estava em `2ca1fd0` e a `main` local em `4d7d0c0`, com
64 arquivos alterados ou não rastreados. As worktrees de arquitetura, roadmap
e RA-07 estavam limpas. Os PRs #20 e #26 eram os únicos abertos e seguiam
em rascunho. A branch de Emersom já continha os commits dos dois PRs.

| Origem | Base e commits exclusivos antes da integração | Entrega e verificações | Dependência e resolução | Destino e revisão |
| --- | --- | --- | --- | --- |
| [PR #20](https://github.com/rafaelmslima/ai-fitness-coach/pull/20), `chore/architecture-v2` | `2ca1fd0`; `14d3445` | Contratos Python, TypeScript, OpenAPI e backlog | Base compartilhada pelo React, roadmap e RA-07 | Ancestral da integração. Contratos e dependências para revisão conjunta |
| [PR #26](https://github.com/rafaelmslima/ai-fitness-coach/pull/26), `docs/release-roadmap-1-2` | `14d3445`; `2fa3c57`, `06b109c` | Roadmap, entregas, critérios do MVP, testes do backlog | Preserva o escopo futuro. A redação do contrato passa a dizer oito campos | Ancestral da integração. Conferir escopo da entrega |
| `codex/em-06-react-foundation` | `06b109c`; `07b1738`, `e4586f3`, `5246ccd`, `854b131`, `f758228` | React, upload, resultados, cliente multipart e 18 testes | Já contém #20 e #26. A análise HTTP real aguarda RA-08 | Base da worktree, preservada byte a byte. Emersom revisa a jornada |
| `feature/em-01-streamlit` e `main` local | `2ca1fd0`; `4d7d0c0` | Interface de Emersom, upload e testes | Merge único. A correção local de prévia reaproveita WebM e mantém o MP4 na análise | Integração. Revisão de interface com Emersom |
| `main` local, ciência e RA-03/04/05 | `4d7d0c0`; mudanças sem commit | `src/data`, `src/models`, `src/counting`, `src/pipeline`, scripts, testes e proveniência | Commits por responsabilidade. RA-05 usa RA-03 e RA-04. Recibos com hash preservam bytes | Integração. Rafael revisa ciência e validação externa da contagem v2 |
| `feature/ra-07-fastapi` | `14d3445`; `535be41` | FastAPI, CORS, upload, modo demo, 75 testes na entrega original | Merge que preserva o commit. O teste de contrato Python agora usa o código de entrada inválida da RA-05; o 503 é testado na API | Integração. Revisão conjunta da fronteira REST |

A sequência começa pelo React porque seu histórico já traz arquitetura e
roadmap. O Streamlit e a RA-07 entram por merges separados. A ciência local
entra em commits temáticos, sem repetir arquivos já presentes nas branches.
A API continua em `503 BACKEND_NOT_READY` após validar MP4 no modo real.
O Streamlit chama diretamente `analyze_video()`. O contador v2 segue
preliminar e a RA-08 fica para a próxima etapa.

O bundle RF, o Pose Landmarker e os dados ficam fora do Git. Os recibos e o
manifesto congelado permitem conferir o bundle fornecido por fonte confiável.
O RF de referência tem SHA-256
`fe74bece36c79d29e397fe7344f0977b40aa88d27f283a41c6991fabfc35e359`
e o manifesto
`40079661ac14ff48fca69a3aa8883e06d59f7618fc46042109d65517eb44a899`.
Os guias de [inferência](video_inference.md), [API](../src/api/README.md) e
[Streamlit](../app/README.md) explicam a preparação de cada ambiente.

Para a revisão no GitHub, usar a branch de integração como head e `main`
como base. O diff é cumulativo, mas os commits mantêm a separação por
responsabilidade. Coordenar o destino dos rascunhos #20 e #26 com a equipe
para evitar revisar ou integrar o mesmo histórico duas vezes.
