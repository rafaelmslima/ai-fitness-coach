# RA-06 — Validação reproduzível do backend

A RA-06 acrescenta verificações ao backend integrado na RA-08 e um
comando que registra os resultados de cada execução. O comportamento
do pipeline, os oito campos públicos, as 36 características, os modelos
e o contador v2 são os da base consolidada.

| Cenário | Cobertura |
| --- | --- |
| MP4 inválido, limites, FPS incompatível, inconsistência temporal e resultado inconclusivo | Reutiliza as regressões da RA-03/05/07/08 para decodificação, entrada HTTP, máscaras e decisão por janela. |
| Erro interno, concorrência, temporários e cancelamento durante o processamento | Reutiliza testes de HTTP existentes. A RA-06 acrescenta a desconexão durante o multipart, com fechamento do arquivo parcial e liberação da vaga. |
| Motor indisponível | A RA-06 verifica a inicialização real com bundle ausente e com hash de esquema divergente. O segundo caso modifica somente uma cópia temporária. Em ambos, espera health indisponível e HTTP 503. |
| Vídeo sem pose | O smoke real agora processa um MP4 preto de 60 frames criado no teste e confirma HTTP 422 `INSUFFICIENT_POSE`. |
| Contrato de oito campos | O smoke real passa os corpos 200 e 422 recebidos pelo schema fornecido em `/openapi.json` e pelo mesmo validador TypeScript usado no React. Os testes preservam a distinção entre zero e `null` e verificam a marcação demo separadamente. |

## Ambiente e artefatos

Na raiz da worktree, use Python 3.14 e Node 24. O ambiente de referência
usou Python 3.14.7, Node 24.19.0, MediaPipe 1.2.3, NumPy 2.5.4,
scikit-learn 1.9.0, OpenCV 5.0.0.93 e FastAPI 0.163.1.

```powershell
py -3.14 -m venv .venv-ra06
.\.venv-ra06\Scripts\python.exe -m pip install -r requirements.txt -r requirements-api-dev.txt -r requirements-frontend.txt numpy==2.5.4
```

Para o smoke real, provisione o bundle RF congelado e o Pose Landmarker
conforme o [guia de provisionamento e hashes da RA-08](ra08_integration.md#provisionamento).
O comando lê as referências de SHA-256 do
[recibo versionado da RA-03](reports/stage5_2_ra03_verification_v1.json),
incluindo RF, esquema, recibo do bundle, modelo de pose e manifesto. Se o
arquivo histórico de métricas estiver presente, seu hash também é conferido.
Os artefatos e o vídeo de w12 ficam locais. Use o recorte autorizado com
SHA-256 `86774536a06ddd83390a374a0520497f8954b482a1049495dd9e000eac7ce75c`.
As suítes que dependem de outros arquivos científicos locais podem pular
esses casos em um clone sem os dados derivados. Não há necessidade de baixar
o MM-Fit para rodar os testes sintéticos.

## Comandos e evidências

Execute cada modo separadamente. O modo real usa o recorte indicado; em
regressão ou demo, o comando limpa a configuração herdada desse recorte.

```powershell
.\.venv-ra06\Scripts\python.exe scripts/verify_backend.py --mode regression
.\.venv-ra06\Scripts\python.exe scripts/verify_backend.py --mode real --reference-clip "C:\caminho\w12_reviewed_squat.mp4"
.\.venv-ra06\Scripts\python.exe scripts/verify_backend.py --mode demo
```

- **Regressão** executa `pytest` completo e registra os casos pulados,
  incluindo o smoke opt-in de w12. Os modos real e demo usam casos focados.
- **Real** exige os artefatos conferidos e o recorte de referência.
  Executa sucesso, ausência de pose e dois controles de indisponibilidade.
- **Demo** verifica exclusivamente a resposta explicitamente simulada.
  O servidor de demonstração usa o contrato sem carregar modelos.

Cada execução roda `pip check` e grava um JSON novo em `.local/ra06/`,
com versão das bibliotecas, SHA do HEAD, indicador de worktree alterada,
tempos, códigos de saída e contagens do pytest. Real e regressão também
registram hashes dos artefatos presentes. Use uma worktree
limpa para associar as evidências ao SHA do PR. O JSON é local e pode conter
diagnósticos do ambiente. Os modos real e demo falham se algum caso da
suíte focada for pulado.

O smoke confirma o fluxo técnico com um recorte MM-Fit de desenvolvimento.
O [checklist de aceite do MVP](mvp_final_validation_checklist.md) mantém
separadas as pendências de aparelho físico, vídeos externos ao MM-Fit,
revisão conjunta e validação independente da contagem.
