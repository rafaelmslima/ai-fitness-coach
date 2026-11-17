# Arquitetura v2.0 — React + FastAPI

Decisão: [ADR-0002](adr/0002-react-fastapi.md). Esta entrega prepara contratos,
estrutura e backlog. Não implementa a aplicação web nem a API completa. O plano
anterior foi preservado integralmente em [architecture_v1.md](history/architecture_v1.md)
e no histórico Git. Relatórios científicos e módulos existentes não são reorganizados.

## Componentes e responsabilidades

| Componente | Responsável | Caminho / fronteira |
| --- | --- | --- |
| Frontend web | Emersom | frontend/: React, TypeScript, Vite, Tailwind, shadcn/ui, Lucide, Recharts e Motion. |
| API REST | Rafael | src/api/: FastAPI, Pydantic v2, upload, CORS e tradução HTTP. |
| Motor científico | Rafael | src/data, pose, features, models, counting, reporting e pipeline existentes. |
| Protótipo | Emersom | app/: Streamlit preservado, continua com chamada Python direta. |
| Contratos e integração | Ambos | AnalysisResult, OpenAPI, tipos TS e testes; revisão dos dois. |

```mermaid
flowchart LR
  User[Usuário] --> Web["React e TypeScript<br/>frontend/"]
  Web -->|REST multipart e JSON| API["FastAPI<br/>src/api/"]
  API -->|caminho temporário confiável| Facade["analyze_video<br/>src/pipeline/"]
  Facade --> Pose[OpenCV e MediaPipe]
  Pose --> Features[Qualidade e features XY]
  Features --> Model[Random Forest treinado]
  Model --> Count[Contagem temporal]
  Count --> Result[AnalysisResult]
  Result --> API
  API --> Web
  Proto[Streamlit app/ preservado] -. chamada Python .-> Facade
  Demo[Mock explícito e rotulado] -. desenvolvimento independente .-> Web
```

Modelo e contador respondem perguntas distintas. Não recalcular features ou contar
no navegador. API não expõe pastas internas nem treina por upload. Protótipo pode
continuar funcionando durante a migração; não fazer merge da branch de Emersom
automaticamente nem sobrescrever seus arquivos.

## Fluxo de análise futuro

```mermaid
flowchart TD
  Upload[Um MP4 até 50 MiB e 30 s] --> Guard[Validação superficial no navegador]
  Guard --> HTTP[POST /api/v1/analyze]
  HTTP --> Technical[Validação técnica e temporário seguro]
  Technical -->|válido| Pipeline[Pose, qualidade, features, modelo e contador]
  Technical -->|inválido| Error[AnalysisResult error + HTTP apropriado]
  Pipeline --> Output["Resposta de nove campos<br/>null quando indisponível"]
  Pipeline -->|falha esperada| Error
  Output --> Cleanup[Fechar recursos e limpar temporário]
  Error --> Cleanup
  Cleanup --> UI[Renderização com modo real ou DEMONSTRAÇÃO]
```

Contrato detalhado em [api_contract.md](api_contract.md). MVP síncrono; não há jobs,
fila ou polling. RA-08 medirá a requisição completa antes de propor outra arquitetura.
Não existem métricas de classificação ou séries temporais novas nesta entrega.

## Estrutura e estado implementado

```text
frontend/
  src/{assets,components,pages,layouts,hooks,services,types,mocks,styles}/
  public/  package.json  package-lock.json  vite.config.ts  .env.example
src/
  api/             # contratos preparados; rotas RA-07 e integração RA-08 pendentes
  data/ pose/ features/ models/ counting/ reporting/ pipeline/
app/               # Streamlit original preservado
scripts/ tests/ docs/ .github/
data/ models/      # arquivos locais, fora do Git; código não reside aqui
```

Há tipos TS, cliente multipart validado, mock separado, tokens e página estática
provisória. Não há raiz React/telas, autenticação, pagamentos, banco ou histórico
persistente. Pydantic/JSON/OpenAPI são contratos, não prova de servidor funcional.
O método Python em origin/main ainda retorna BACKEND_NOT_READY.

O contexto científico local mais recente registra 82 segmentos, dez participantes,
282 candidatas completas (328 janelas totais). Isso não comprova treinamento final.
Código de primeiro experimento/inferência estava sendo criado em outra execução,
fora da main publicada; esta tarefa não executa nem interrompe treinamento. Verifique
seus recibos e aceite em RA-02/03 antes de repetir o trabalho.

## Fronteiras, segurança e evolução

API em loopback:8000, Vite:5173, Streamlit:8501. CORS restringe origens configuradas.
Frontend recebe somente dados de resposta; nenhum acesso a joblib, CSVs, NPZ, paths
internos ou credenciais. Mock exige opt-in e banner persistente. Sem fallback demo
em falha real e sem transformar confiança em nota de postura.

O contrato Python permanece compatível; REST acrescenta health/exercises, códigos
HTTP e header de modo, sem novos campos fictícios em AnalysisResult. Alterações
incompatíveis exigem revisão conjunta e versionamento. Dados e relatórios históricos
permanecem protegidos por Git/ignore e pela separação da worktree.
