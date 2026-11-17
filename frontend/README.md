# Frontend web — preparação v2

Responsável: Emersom. A arquitetura é React + TypeScript + Vite, Tailwind 4, shadcn/ui,
Lucide, Recharts e Motion. Há contratos, serviço HTTP/mock, tokens e entrada estática
provisória; ainda não há aplicação React, navegação, upload ou dashboard implementados.
EM-06 a EM-11 continuam abertos. O protótipo Streamlit em `app/` é preservado.

Node validado: 24.19.0; npm 11.17.0. Dependências diretas e lockfile fixam o conjunto
resolvido. No PowerShell, use `npm.cmd` se a política bloquear npm.ps1; não altere a
política global. Em um clone da branch de arquitetura:

```powershell
cd frontend
npm.cmd ci
Copy-Item .env.example .env.local
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
npm.cmd run dev
```

Não sobrescreva `.env.local` existente. A página provisória abre em
`http://127.0.0.1:5173`; não faz análise. A API futura usará porta 8000 e Streamlit 8501.
Modo demo é opt-in pela cópia de referência; ausência de variável usa real. Não há
backend HTTP executável nesta preparação. RA-07/08 o entregarão.

Contratos: `src/types/api.ts`, `src/services/api.ts`, `src/services/config.ts` e
`src/mocks/analysis.ts`. UI futura consome `{result, mode, httpStatus}` e mostra banner
DEMONSTRAÇÃO para toda origem demo. Erro de rede não gera resposta sintética.

Leia `../docs/api_contract.md`, `../docs/frontend_guidelines.md` e
`../docs/tasks/README.md`. EM-06 implementará a raiz React e navegação; EM-07 iniciará
shadcn/ui com CLI fixada (4.23.0), revisando os componentes gerados. Mudar o contrato
Python/TypeScript exige revisão de Rafael e Emersom.
