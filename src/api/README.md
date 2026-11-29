# API FastAPI — RA-07 e RA-08

Clone o repositório. Na raiz do clone, use Python 3.14 e um ambiente separado:

```powershell
py -3.14 -m venv .venv-api
.\.venv-api\Scripts\python.exe -m pip install -r requirements-api.txt -r requirements.txt numpy==2.5.4
.\.venv-api\Scripts\python.exe -m src.api.main
```

O servidor inicia em `127.0.0.1:8000`. O clone inclui o bundle RF congelado e o Pose
Landmarker nos caminhos usados pela API. Confira os recibos e hashes no [relatório RA-08](../../docs/ra08_integration.md#provisionamento).
`GET /api/v1/health` deve informar `engine_available: true` em modo real.
Se a inicialização ou o carregamento posterior detectar um artefato ausente ou
incompatível, a API mantém o health acessível e responde `503 MODEL_UNAVAILABLE`
ao upload válido. Após corrigir o provisionamento, reinicie o servidor.

Envie o arquivo por `POST /api/v1/analyze` ou pelo React. Use MP4 ou MOV de **15 FPS
medidos ou mais**, constante ou variável, até **30 s** e **100 MiB**. A API
valida decodificação, duração e proveniência do motor. `TEMPORAL_MODE=grid30`
é o padrão e ajusta as poses à grade de 30 Hz. Configure `TEMPORAL_MODE=strict`
para exigir 30 FPS constantes e o relógio original da RA-03.

Para testar o servidor demo em desenvolvimento, pare a instância real e
defina `$env:ANALYSIS_MODE = "demo"` antes de iniciar. A API ainda valida o
upload. Os dados de demonstração usam `X-Analysis-Mode: demo` e avisos
explícitos. Use `$env:ANALYSIS_MODE = "real"` para voltar ao padrão.

`API_HOST`, `API_PORT` e `API_CORS_ORIGINS` são lidos do ambiente pelo
inicializador acima. Use `src/api/.env.example` como referência. Para um
teste futuro no celular, configure um IP privado específico da máquina
e a origem exata do React. CORS controla o acesso do navegador e não oferece
autenticação. O padrão de loopback mantém o servidor no computador local.

Para testes e regeneração do OpenAPI, instale Node 24 para executar também
o validador TypeScript existente. O [verificador da RA-06](../../docs/ra06_backend_validation.md)
separa a regressão, o smoke com o recorte real e a demonstração.

```powershell
.\.venv-api\Scripts\python.exe -m pip install -r requirements-api-dev.txt
.\.venv-api\Scripts\python.exe -m pytest tests/test_api_http.py tests/test_api_contract.py tests/test_integration_contract.py -q -p no:cacheprovider
.\.venv-api\Scripts\python.exe scripts/export_openapi.py
.\.venv-api\Scripts\python.exe -m pip check
```

Veja o [contrato REST](../../docs/api_contract.md) e o
[OpenAPI exportado da aplicação](../../docs/openapi.json).
