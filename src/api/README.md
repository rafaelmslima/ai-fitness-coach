# API FastAPI — RA-07

Na raiz da worktree, use Python 3.14 e um ambiente separado:

```powershell
py -3.14 -m venv .venv-api
.\.venv-api\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv-api\Scripts\python.exe -m src.api.main
```

O servidor inicia em `127.0.0.1:8000`. As rotas de saúde e exercícios,
o upload multipart e o Swagger em `/docs` já funcionam. Um MP4 válido
em modo real recebe `503 BACKEND_NOT_READY` até a ligação da RA-08.

Para testar o servidor demo em desenvolvimento, pare a instância real e
defina `$env:ANALYSIS_MODE = "demo"` antes de iniciar. A API ainda valida o
upload. Os dados de demonstração usam `X-Analysis-Mode: demo` e avisos
explícitos. Use `$env:ANALYSIS_MODE = "real"` para voltar ao padrão.

`API_HOST`, `API_PORT` e `API_CORS_ORIGINS` são lidos do ambiente pelo
inicializador acima. Use `src/api/.env.example` como referência. Para um
teste futuro no celular, configure um IP privado específico da máquina
e a origem exata do React. CORS controla o acesso do navegador e não oferece
autenticação. O padrão de loopback mantém o servidor no computador local.

Para testes e regeneração do OpenAPI. Instale Node 24 para executar também
o validador TypeScript existente:

```powershell
.\.venv-api\Scripts\python.exe -m pip install -r requirements-api-dev.txt
.\.venv-api\Scripts\python.exe -m pytest tests/test_api_http.py tests/test_api_contract.py tests/test_integration_contract.py -q -p no:cacheprovider
.\.venv-api\Scripts\python.exe scripts/export_openapi.py
.\.venv-api\Scripts\python.exe -m pip check
```

Veja o [contrato REST](../../docs/api_contract.md) e o
[OpenAPI exportado da aplicação](../../docs/openapi.json).
