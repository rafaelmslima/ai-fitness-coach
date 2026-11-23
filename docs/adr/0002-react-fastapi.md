# ADR-0002 — evoluir de Streamlit para React + FastAPI

Data: 16/11/2026. Status: decisão arquitetural adotada pelo usuário; implementação
pendente dos tickets. Não representa autorização de merge ou publicação de código na main.

## Contexto

O projeto precisa de frontend web independente, identidade visual e separação de
responsabilidades, preservando pipeline, dados, resultados e o protótipo Streamlit.
A v1 usa chamada Python direta. A branch de Emersom já contém upload/prévia/resultado
de demonstração; ela não deve ser apagada ou considerada entregue na main sem revisão.

## Decisão

Monorepo: `frontend/` React/TypeScript/Vite, backend Python 3.14/FastAPI/Pydantic em
`src/api/`, pipeline científico nos caminhos existentes. Manter `app/` como protótipo.
REST `/api/v1` com upload multipart e os nove campos de AnalysisResult. API síncrona
para MP4 limitado a 50 MiB/30 s; medir em RA-08 antes de propor fila/jobs/polling.
Mock opt-in separado, sempre rotulado. Sem banco, autenticação ou pagamentos.

## Alternativas

Continuar só no Streamlit reduz configuração, mas não atende a evolução web escolhida.
Reescrever processamento no JavaScript duplicaria ciência e validação. API pública,
workers/filas e armazenamento de sessões acrescentariam infraestrutura sem necessidade
demonstrada; só considerar com novos requisitos e ADR.

## Consequências

Contratos REST/TypeScript/OpenAPI passam a ser compartilhados e revisados pelos dois.
Dois ambientes de desenvolvimento, portas/CORS explícitos e testes de fronteira.
O frontend pode evoluir com mock antes do motor. RA-07 entrega HTTP; RA-08 conecta
pipeline real. EM-01/02/03 conservam o histórico Streamlit; EM-04/05 ganham escopo web,
sem fechar/reabrir Issues por migração. EM-06 a EM-11 implementam a nova interface.

RA-01 a RA-06 continuam com seus IDs e a ciência não é refeita. Resultados locais em
andamento não são incluídos por esta mudança. Não há downgrade do Python nem merge
automático da branch de Emersom. Reavaliar sincronismo somente após medir upload,
decodificação, pose, features, inferência, contagem, tempo total e memória em RA-08.
