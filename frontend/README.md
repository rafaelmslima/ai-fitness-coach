# Frontend web — AI Fitness Coach

Responsável: Emersom. A base React + TypeScript + Vite permite navegar entre Início,
Análise e Componentes. A estrutura organiza telas em `src/pages/`, o layout em `src/layouts/`
e estilos e tokens em `src/styles/`. As pastas `src/components/`, `src/hooks/` e
`src/assets/` estão reservadas para componentes, hooks e recursos das próximas telas.

Clone o repositório. Para analisar vídeos em modo real, inicie a [API](../src/api/README.md).
Os modelos usados pela API já acompanham o clone.

Node validado: 24.19.0; npm 11.17.0. Dependências diretas e lockfile fixam o conjunto
resolvido. No PowerShell, use `npm.cmd` se a política bloquear npm.ps1; não altere a
política global. Na raiz do repositório:

```powershell
cd frontend
npm.cmd ci
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
npm.cmd run dev
```

Abra `http://127.0.0.1:5173`. Use o menu para alternar entre Início e Análise.
O endereço direto da análise é `http://127.0.0.1:5173/#/analise`. A navegação
funciona sem API, modelo ou arquivo de ambiente.

O tema escuro é o padrão. O botão de sol/lua no cabeçalho alterna para o claro;
a escolha fica salva neste navegador (`localStorage`, chave `ai-fitness-coach:theme`).

## Análise (EM-09)

A tela aceita arrastar ou escolher um MP4 (campo de arquivo comum, acessível por
teclado). A checagem local é superficial: extensão/MIME `.mp4`, arquivo não vazio,
até 100 MiB e, quando o navegador lê os metadados, até 30 s. A API valida de novo.
A prévia usa uma URL de objeto, revogada ao trocar, remover ou sair da tela.
O botão fica desabilitado sem arquivo válido e durante a chamada, sem percentual
de progresso. Falha de rede mostra erro com "Tentar de novo", sem cair em demo.

Para testar sem API, rode com `VITE_ANALYSIS_MODE=demo` (por exemplo em `.env.local`):
aparece o banner Demonstração e a escolha entre os cenários fixos.

Lógica testável em `src/hooks/analysisState.ts`; testes em `tests/upload.test.ts`.

## Resultados (EM-10)

O painel aparece abaixo do vídeo e recebe o foco ao chegar. Mostra o exercício,
o número de repetições em destaque, a confiança da classificação (com a nota de
que não avalia a execução), a duração do vídeo, os quadros processados, os
avisos e a mensagem. Campo `null` aparece como "Indisponível", nunca como zero.
A procedência vem de `mode` da resposta: com `mode=demo` o banner Demonstração
fica no topo da tela e dentro do painel. Erros da API mostram título, próximo
passo e o código; "Tentar de novo" só aparece quando a falha é do servidor
(`SERVICE_BUSY`, `MODEL_UNAVAILABLE`, `BACKEND_NOT_READY`, `INTERNAL_ERROR`).
"Analisar outro vídeo" limpa arquivo, prévia e resultado. Não há gráficos:
o contrato v1 não fornece séries temporais.

Lógica em `src/hooks/resultView.ts`; testes em `tests/results.test.ts`.

Para configurar o cliente HTTP quando ele for usado nas telas, consulte
`.env.example` e ajuste `.env.local` conforme seu ambiente. O endereço padrão
da API é `http://127.0.0.1:8000/api/v1` (`VITE_API_BASE_URL`). O modo padrão é
`real`. Defina `VITE_ANALYSIS_MODE=demo` para optar explicitamente pela demonstração.
Variáveis `VITE_` são públicas e não devem conter credenciais.

Contratos: `src/types/api.ts`, `src/services/api.ts`, `src/services/config.ts` e
`src/mocks/analysis.ts`. UI futura consome `{result, mode, httpStatus}` e mostra banner
DEMONSTRAÇÃO para toda origem demo. Erro de rede não gera resposta sintética.

## Design system

Abra `http://127.0.0.1:5173/#/componentes` para conferir a paleta, interagir com
os controles e simular carregamento. Os tokens e seu mapeamento para Tailwind
ficam em `src/styles/tokens.css`. A fonte Inter Variable é servida pelo próprio
frontend, com fallback para fontes do sistema.

- Importe os componentes de `@/components/ui/*`. Os arquivos são gerados com
  `npx shadcn@4.23.0 add <componente>` na pasta `frontend/`, usando
  `components.json`. Revise o diff e as dependências antes de aceitar uma nova geração.
- Use `Button` para ações e `Button asChild` com um link para navegação. Dê nome
  acessível a controles que só mostram um ícone Lucide.
- Use `Card` para agrupar conteúdo e `Badge` para estados curtos com texto.
  Mantenha avisos e erros legíveis com `AlertTitle` e `AlertDescription`.
- Use `Tooltip` dentro de `TooltipProvider` para ajuda complementar, disponível
  ao focar o controle. Deixe instruções essenciais visíveis na própria tela.
- Combine `Skeleton` decorativo com texto de status anunciado. A animação
  respeita a preferência por movimento reduzido.

Leia `../docs/api_contract.md`, `../docs/frontend_guidelines.md` e
`../docs/tasks/README.md`. Mudar o contrato Python/TypeScript exige revisão de
Rafael e Emersom.
