# Repositório GitHub e acesso do time

Repositório privado criado em 16/11/2026:
[rafaelmslima/ai-fitness-coach](https://github.com/rafaelmslima/ai-fitness-coach).
Branch principal: `main`. A publicação foi autorizada por Rafael nesta conversa.
Os registros de preparação em `workspace_audit.md`, `workspace_preparation.md` e
`publication.md` descrevem o estado histórico anterior ao primeiro push.

## Conteúdo publicado

Código científico e documentação existentes, contrato público, mock DEMONSTRAÇÃO,
entrada provisória Streamlit, testes, guias e tickets. A base científica, a preparação
e os 11 arquivos da execução simultânea foram preservados em commits separados.
Essa separação não substitui a revisão funcional própria do trabalho paralelo.

Vídeos, datasets, arrays, modelos binários, ambientes virtuais, caches e temporários
ficaram locais e não foram enviados. Relatórios científicos, manifestos leves e
proveniência foram mantidos. O classificador e o pipeline real continuam pendentes.

## Começar como Emersom

Rafael precisa confirmar a conta GitHub de Emersom e conceder acesso ao repositório
privado; nenhum convite ou permissão de colaborador foi alterado nesta publicação.
Após receber e aceitar o convite, Emersom pode clonar:

```powershell
git clone https://github.com/rafaelmslima/ai-fitness-coach.git
cd ai-fitness-coach
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-frontend.txt
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

Comece por EM-01, EM-02 e EM-03. Leia `AGENTS.md`, `docs/development.md`,
`docs/tasks/README.md` e `docs/integration_contract.md`. Ao usar um assistente de
programação, informe: “Estou trabalhando como Emersom, responsável pelo frontend;
leia as regras e implemente o ticket EM-01”. A documentação separa responsabilidades
e proíbe acoplamento da interface aos módulos internos de ML/pose/features.

## Verificação do snapshot publicado

- Workspace com os dados científicos locais: 288 testes passaram.
- Snapshot sem esses dados: 286 testes passaram; dois foram pulados explicitamente
  por dependerem do inventário/landmarks locais. As mesmas verificações continuam
  executando quando os dados estão disponíveis; nenhum dado foi publicado para isso.
- `pip check` aprovado; auditoria dos arquivos publicáveis sem alertas.
- O frontend com mock não precisa de dataset nem modelo treinado.

Os dois testes dependentes de dados ficam em `tests/test_supervised_processing.py`.
A identificação desses pré-requisitos foi feita no commit de validação do clone.
Os demais resultados históricos continuam preservados em seus relatórios originais.
