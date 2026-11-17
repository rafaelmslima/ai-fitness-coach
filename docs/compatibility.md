# Compatibilidade observada — arquitetura v2

Verificado em 16/11/2026 no Windows. Metadados oficiais foram consultados antes da
instalação; testes usaram ambientes isolados na worktree. Nenhum downgrade do Python
ou atualização do ambiente científico em uso foi feito.

| Item | Versão verificada | Evidência |
| --- | --- | --- |
| Python | 3.14.7 | Interpretador existente e novo ambiente API. |
| FastAPI / Uvicorn | 0.163.1 / 0.54.0 | Instalados/importados; pip check aprovado. |
| Pydantic / python-multipart | 2.14.3 / 0.0.34 | Wheel pydantic-core cp314 instalado; modelos/OpenAPI testados. |
| Node / npm | 24.19.0 / 11.17.0 | Node existente; npm.cmd no PowerShell. |
| React / React DOM | 19.3.1 | Dependências/peers resolvidos pelo npm. |
| TypeScript / Vite | 7.0.2 / 8.3.8 | Typecheck e build do placeholder aprovados. |
| plugin-react / Tailwind / plugin Tailwind | 6.3.0 / 4.3.5 / 4.3.5 | Configuração de build carregada e compilada. |
| Lucide / Recharts / Motion | 1.73.0 / 3.10.1 / 14.14.0 | Instalados com peers compatíveis; uso visual pertence aos tickets. |
| shadcn CLI | 4.23.0 | Metadados/engine consultados; geração de componentes fica para EM-07. |

O lockfile npm fixa as transitivas resolvidas. TypeScript 7 removeu baseUrl: o scaffold
usa paths relativos e alias equivalente no Vite, verificados pelo compilador.
Vite requer Node ^20.19.0 ou >=22.12.0; este projeto fixa a faixa Node 24 no package.json
para o ambiente validado. A API usa Pydantic v2; v1 não é opção para Python 3.14.

No ambiente científico existente foram observados NumPy 2.5.4, MediaPipe 1.2.3,
OpenCV contrib 5.0.0.93, Matplotlib 3.11.2, scikit-learn 1.9.0 e joblib 1.6.0.
As duas últimas dependências estavam sendo adicionadas pelo trabalho científico
paralelo e não foram incorporadas ao requirements.txt desta branch automaticamente.

Uma **resolução simulada** de requirements científicos locais + requirements-api.txt
foi aceita por pip em Python 3.14. Isso verifica dependências, não comprova integração
do pipeline/servidor. Instalação e execução do motor completo continuam em RA-06/08.
Não misturar opencv-python com opencv-contrib-python. Não modificar ambiente de treino ativo.

## Fontes oficiais

- [FastAPI: notas de versão](https://fastapi.tiangolo.com/release-notes/) e
  [Pydantic v2/Python 3.14](https://fastapi.tiangolo.com/how-to/migrate-from-pydantic-v1-to-pydantic-v2/).
- Metadados do [FastAPI](https://pypi.org/pypi/fastapi/0.163.1/json),
  [Pydantic](https://pypi.org/pypi/pydantic/2.14.3/json),
  [Uvicorn](https://pypi.org/pypi/uvicorn/0.54.0/json) e
  [multipart](https://pypi.org/pypi/python-multipart/0.0.34/json).
- [Vite e Node](https://vite.dev/guide/),
  [Tailwind com Vite](https://tailwindcss.com/docs/installation/using-vite),
  [Motion React](https://motion.dev/docs/react-installation) e
  [shadcn/ui com Vite](https://ui.shadcn.com/docs/installation/vite).
- Versões npm/peers consultados no registro oficial antes de instalar; URLs de
  resolução e integridade ficam em frontend/package-lock.json.
