# Frente de Emersom

Leia primeiro as regras Git do AGENTS.md da raiz e o ticket solicitado em docs/tasks/.
Responsabilidade principal: frontend/ e seus testes. app/ preserva o protótipo Streamlit.
Não implementar tickets RA, treinar modelos ou duplicar features/contagem na interface.

Contratos: docs/api_contract.md, docs/openapi.json e src/types/api.ts. Chamadas HTTP
somente por src/services/. Variáveis VITE são públicas. Mock somente por escolha
explícita; exibir DEMONSTRAÇÃO de modo persistente para todo resultado com mode=demo.
Null é indisponível, não zero. Não inventar confiança, biomecânica ou gráficos temporais.

Design: docs/frontend_guidelines.md. Começar por EM-06 e depois EM-07; upload e
resultados pertencem a EM-09/10. Não considerar os placeholders como aceite desses
tickets. Não apagar Streamlit, publicar na main ou alterar contrato compartilhado sem
autorização/revisão conjunta. Sem autenticação, pagamentos, banco ou histórico persistente.
