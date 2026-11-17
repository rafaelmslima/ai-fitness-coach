# Fronteira REST — Rafael

`contracts.py` é importável com `requirements-api.txt`. Reutiliza as invariantes de
`src.pipeline.contract.AnalysisResult`, sem importar NumPy, MediaPipe ou modelos.
As rotas ainda não existem. RA-07 implementará o aplicativo FastAPI, uploads,
tratadores de erros e CORS; RA-08 conectará o pipeline real.
Não usar o mock automaticamente quando o motor estiver indisponível.

Contrato normativo: `docs/api_contract.md` e `docs/openapi.json`.
