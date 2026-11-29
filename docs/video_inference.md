# Motor de inferência de vídeos — Etapa 5.2 / RA-03

O motor recebe um MP4 ou MOV local e aplica o Random Forest da Etapa 5.1, sem CSV de rótulos, treinamento, contagem ou dependência de frontend/HTTP. O código está em `src/models/video_engine.py`; a CLI está em `scripts/classify_video.py`. As funções existentes de pose, qualidade, geometria, agregação e classificação são reutilizadas.

## Arquitetura e função pública

```text
classify_video(caminho.mp4)
  -> existência/extensão + OpenCV: FPS, resolução, decodificação e timestamps
  -> integridade do RF, esquema e bundle oficial Pose Landmarker
  -> MediaPipe VIDEO/CPU nos quadros necessários à grade, BGR -> RGB
  -> grade temporal de poses de 30 Hz
  -> analyze_arrays: política estática e temporal anterior
  -> compute_frame_features: nove atributos XY e referência corporal causal
  -> aggregate_windows: 30 frames, passo 30, cobertura mínima 80%
  -> motion_review: observabilidade e pouco movimento como alertas
  -> FeatureClassifier.predict: somente janelas completas e elegíveis
  -> votação majoritária estrita
  -> VideoClassification com AnalysisResult, janelas, votos e diagnóstico
```

```python
from src.models.video_engine import classify_video

analysis = classify_video("caminho/local/video.mp4")
result = analysis.result       # AnalysisResult do contrato já existente
payload = analysis.to_dict()  # JSON estrito, sem NaN e sem arrays brutos
print(result.status, result.exercise)
print(analysis.votes, analysis.agreement)
```

`video_path` deve ser `str`; outro tipo gera `TypeError`, erro de programação. URLs não são aceitas. A extensão não é prova de validade: OpenCV precisa abrir e decodificar o arquivo. Erros esperados e resultados inconclusivos usam `AnalysisResult(status="error", exercise=None, repetitions=None, confidence=None)` com código na mensagem. Não acrescentamos um novo valor ao enum público de status.

`VideoClassification` contém:

- `result`: resposta do contrato existente, com classe quando conclusivo, duração e frames processados;
- `windows`: uma entrada por janela completa no tempo, incluindo frames, PTS, cobertura, 36 valores, máscara, motivos de inelegibilidade e previsão ou `None`;
- `votes`: quantidade de votos para cada classe;
- `agreement`: tamanho do maior bloco de votos dividido pelo número de janelas previstas; quando existe classificação final, é a fração que concorda com ela. Em empate/pluralidade inconclusiva, descreve apenas o maior bloco, sem atribuir classe;
- `metadata`: FPS/resolução, política temporal, hashes, versões, qualidade e referência corporal;
- `arrays`: valores numéricos brutos, máscaras e features, com NaN preservado. É diagnóstico interno; não entra em `to_dict()`.

Na representação JSON, valores ausentes das features aparecem como `null`, acompanhados da máscara. Isso é apenas serialização; o NPZ e os arrays mantêm NaN. Não existe preenchimento com zero.

A fachada `src.pipeline.analyze_video` integra o motor e o contador v2. FastAPI
e os clientes usam os mesmos oito campos de `AnalysisResult`. A RA-17 acrescenta
o argumento `temporal_mode` à fachada e à classificação local.

## Compatibilidade com o treinamento

São usados Pose Landmarker Full float16 oficial, SHA-256 `4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad`, MediaPipe **1.2.3**, modo VIDEO, CPU, `num_poses=1`, limiares 0,5 e sem máscaras de segmentação. O tracker é criado uma vez por vídeo e liberado ao terminar. Isso equivale ao reinício por segmento anterior quando a entrada é um recorte de um único exercício; não reiniciamos a cada janela.

O RF permanece com SHA-256 `fe74bece36c79d29e397fe7344f0977b40aa88d27f283a41c6991fabfc35e359`. Seu carregamento reutiliza a checagem de versão/hash existente. O motor também exige que o esquema inteiro corresponda a `make_schema()`, incluindo unidades, método geométrico e política de janelas, e confere as três classes. Os modelos são configuração local confiável do servidor; nunca devem vir do upload do cliente HTTP.

O mesmo `QualityPolicy`, `GeometryPolicy` e algoritmo `motion_review` são aplicados. Os mesmos nove atributos XY geram os 36 agregados na mesma ordem: média, desvio padrão populacional, mínimo e máximo. Não usamos Z como feature, não ajustamos scaler/imputador nem selecionamos atributos novos.

A resolução real é usada para converter XY normalizado em pixels antes dos ângulos e distâncias. Não é necessário que o vídeo tenha 1280×720, mas isso não garante invariância a câmera, perspectiva ou enquadramento. A referência corporal é o primeiro tronco geometricamente válido e permanece fixa no vídeo, como no segmento de treinamento. Preparação/pausa inicial ou mudança de pessoa/escala podem limitar sua utilidade.

## FPS, timestamps e duração das janelas

O padrão `grid30` aceita MP4 ou MOV de **15 FPS medidos ou mais**, constante ou
variável, com PTS finitos, não negativos e estritamente crescentes. O FPS
medido vem da mediana dos intervalos entre quadros. O limite é de 30 s.
O mínimo foi definido na [validação com MediaPipe real](reports/ra17_fps_validation_v1.md).

Em `grid30`, a contagem vem da primeira decodificação. O metadata de vídeo
registra `frame_count_reported` e `frame_count_decoded`. Uma divergência
com a estimativa do contêiner gera diagnóstico no log. A segunda passagem
confere a sequência de PTS para cada quadro da primeira. O modo `strict`
continua exigindo concordância com a contagem declarada.

Cada posição da grade usa o quadro real a até 0,5 ms, quando disponível. Em
fontes acima de 40 FPS, também pode usar o quadro mais próximo a até 8,33 ms.
Nas demais posições, o motor interpola as coordenadas entre duas poses
observadas com intervalo de até 70 ms e usa os menores escores de visibilidade
e presença. A posição fica sem pose quando falta uma detecção ou o intervalo
é maior que 70 ms. A cobertura mínima das janelas continua em 80%.

O MediaPipe recebe só os quadros necessários e o tempo decorrido medido na
fonte. O motor analisa o vídeo original e cria a grade no domínio da pose.
`metadata["resampling"]` registra FPS, lacunas e quantidades por tipo de
posição. `[FPS_RESAMPLED]` sinaliza posições ajustadas fora da tolerância de
0,5 ms. Nos modos `grid30` e `strict`, se o maior lado passar de 1280 px,
o motor reduz o quadro proporcionalmente com `INTER_AREA` antes do MediaPipe.
As features usam as dimensões de entrada da pose, registradas em
`metadata["video"]["pose_input_width"]` e `pose_input_height`.

Trinta posições correspondem a um segundo nominal, com 29 intervalos entre
as amostras. Em vídeos ajustados, `processed_frames` e `duration_seconds`
descrevem a grade. `temporal_mode="strict"` mantém a leitura RA-03 de 30 FPS
CFR com tolerâncias de 0,001 FPS e 0,5 ms e preserva os PTS do MP4.

## Elegibilidade, votação e inconclusivos

Uma janela só recebe previsão se os **36 agregados forem válidos e finitos** e não houver os alertas herdados de observabilidade/movimento. Um atributo pode ser agregado com 24 de seus 30 valores válidos; isso não significa que 24 frames validem biomecanicamente uma execução. Pontos exigidos, máscara e critérios geométricos continuam sendo verificados por atributo.

Janelas inelegíveis continuam listadas com previsão `None`, cobertura, máscara e motivos como `incomplete_features`, `insufficient_motion_observability` ou `low_motion_candidate_not_confirmed_pause`. Pouco movimento é um candidato de revisão, não uma classe de repouso reconhecida. Um problema isolado não elimina todas as outras janelas do vídeo. Frames finais que não completam uma janela ficam nos arrays e em `uncovered_frames`, sem previsão.

A votação considera somente janelas elegíveis, com pesos iguais. Para classificar o vídeo, uma classe deve ter **mais da metade dos votos**. Empates geram `TIED_VOTES`; uma maior pluralidade sem maioria absoluta gera `NO_STRICT_MAJORITY`. Nenhuma dessas situações escolhe uma classe por ordem alfabética. Toda divergência entre votos é registrada como aviso, sem inventar um percentual empiricamente validado de divergência relevante.

O mínimo estrutural é **uma janela elegível**, pois esse é o formato aprendido. Uma única janela gera um aviso explícito de evidência temporal limitada. Não apresentamos esse mínimo como um limiar de confiabilidade validado. Sem qualquer janela elegível, o resultado é `NO_ELIGIBLE_WINDOWS`.

`agreement=1.0` significa apenas que todos os votos elegíveis concordaram. Pode haver muitas janelas excluídas; `eligible_fraction` registra isso separadamente. **`confidence` continua `None` e não usamos `predict_proba`.** Concordância não é probabilidade calibrada, precisão de landmarks, reconhecimento de desconhecidos ou qualidade da técnica.

| Código | Situação |
| --- | --- |
| `INVALID_PATH` | Vazio ou URL em vez de caminho local |
| `INVALID_VIDEO` | Ausente, indecodificável, vazio, truncado, extensão ou sequência inválida |
| `UNSUPPORTED_FPS` | FPS diferente do esquema suportado |
| `UNRELIABLE_TIMESTAMPS` / `UNSUPPORTED_TIMING` | Relógio inválido ou temporalidade incompatível |
| `MODEL_UNAVAILABLE` | Modelo/SDK/receipt ausente, versão, classes, esquema ou hashes incompatíveis |
| `POSE_FAILURE` | Falha de execução do SDK, sem previsão fictícia |
| `NO_ELIGIBLE_WINDOWS` | Ausência de pose, pouco conteúdo ou nenhuma janela com dados suficientes |
| `TIED_VOTES` / `NO_STRICT_MAJORITY` | Votação inconclusiva |

Exceções inesperadas não viram sucesso nem acionam demonstração. Leitores e detector são fechados por context managers, inclusive em falhas. O motor não altera/apaga o MP4 e não escreve em modelos/datasets.

## CLI e exemplos

```powershell
.\.venv\Scripts\python.exe scripts/classify_video.py C:\caminho\video.mp4

# Escolha uma pasta nova; gera result.json e diagnostics.npz quando há extração.
.\.venv\Scripts\python.exe scripts/classify_video.py C:\caminho\video.mp4 --output .local\minha_inferencia_v1
```

A CLI retorna zero no sucesso e saída não zero para resultados inconclusivos/erros esperados; no processo Python esse código é 2. A pasta de saída existente é recusada, evitando sobrescrita. Logs do SDK podem aparecer em stderr; o JSON persistido é UTF-8 estrito.

O teste funcional usou uma **cópia MP4 reencodificada de 120 frames, 6026–6145 de w12**, participante 3 da validação, sem alterar a origem. O motor não recebeu a classe ou qualquer CSV. Resultado observado: `squats`, quatro janelas elegíveis, quatro votos concordantes, duração 4 s e `confidence=None`. A repetição integral produziu JSON e arrays idênticos no ambiente testado. Isso é um smoke test e uma verificação local de determinismo, não uma avaliação independente de generalização ou garantia bit a bit entre plataformas.

Um MP4 preto de 60 frames/2 s foi processado com o MediaPipe real: nenhuma pose, duas janelas inelegíveis, nenhuma previsão e resultado inconclusivo. Seus NaN foram preservados. Os materiais e recibos estão em `.local/ra03_functional/v1/`; dados locais não acompanham o clone.

Não foi usado o teste reservado para escolher esta política, nem foi retreinado o RF. Os resultados de classificação da Etapa 5.1 permanecem históricos e não devem ser apresentados como desempenho deste motor em vídeos novos.

## Testes e dependências

Foram adicionados 29 testes em `tests/test_video_engine.py`: voto/empate/pluralidade, nomes e ordem das features via classificador existente, ausência de janelas elegíveis, tipos/caminhos/MP4 inválido, FPS incompatível, PTS inválido/VFR, origem de PTS, RGB, ausência de pose, NaN, descarte só de uma janela, frames finais, paridade exata com as funções do treinamento, artefato real e preservação de entrada/modelo. Detectores e previsões sintéticos existem apenas nos testes unitários; os smoke tests descritos acima executaram o modelo real.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --tb=short
.\.venv\Scripts\python.exe -m pip check
```

Resultado: **348 testes passaram em 13,75 segundos**, `pip check` sem conflitos. Não houve instalação, download ou alteração de dependências. Ambiente: Python 3.14.7, MediaPipe 1.2.3, NumPy 2.5.4, opencv-contrib-python 5.0.0.93, scikit-learn 1.9.0 e joblib 1.6.0. A conferência final de hashes fica em `docs/reports/stage5_2_ra03_verification_v1.json`.

## Planejamento histórico da integração FastAPI na RA-03

A composição atual está no [guia RA-08](ra08_integration.md).

O motor é síncrono e independente de FastAPI. Uma futura rota deverá validar o upload, criar um MP4 temporário com nome gerado pelo servidor, fechar o handle de escrita no Windows e manter o arquivo até a inferência terminar. O servidor deve fixar os caminhos dos modelos confiáveis; nunca aceitar joblib, `.task`, receipt ou `model_dir` enviado pelo cliente.

Esboço da chamada futura, sem criar endpoint nesta etapa:

```python
from dataclasses import asdict
from starlette.concurrency import run_in_threadpool
from src.models.video_engine import classify_video

# Dentro de uma futura rota async, após validar e fechar o temporário:
analysis = await run_in_threadpool(classify_video, trusted_temporary_path)
response_body = asdict(analysis.result)  # campos do contrato atual
```

Essa importação Starlette só pertence ao futuro backend; o motor não depende dela. A futura camada HTTP deverá definir limites de bytes/duração, concorrência, timeouts e política de limpeza. O motor mantém arrays proporcionais ao tamanho do vídeo; não é um serviço de upload com limites de recurso já definidos. Não bloquear o event loop com inferência CPU síncrona nem compartilhar uma instância mutável do tracker entre pedidos.

O mapeamento de erros HTTP e um eventual envelope de diagnóstico precisarão respeitar os contratos REST acordados em RA-08/integração. Não devolver arrays e detalhes internos indiscriminadamente nem alterar os campos públicos nesta etapa. A fachada real RA-05 continua sem integração automática, e o frontend não foi modificado.

## Treinamento, inferência e limites

**Treinamento** usa exemplos rotulados para aprender parâmetros das árvores e avaliar o classificador em grupos separados. **Inferência** carrega essas árvores e aplica exatamente a representação compatível a dados de entrada; não precisa conhecer o rótulo nem ajustar novamente o modelo. O motor faz somente inferência.

O uso previsto é um vídeo curto de **uma pessoa executando um único exercício entre três conhecidos**. `num_poses=1` limita a saída do SDK, mas não certifica que há só uma pessoa na cena. Votos divergentes podem sinalizar ruído ou mistura de ações, sem localizar automaticamente suas fronteiras. Repouso, outros exercícios e técnica incorreta não são classes aprendidas; até votos unânimes podem ser inadequados fora desse domínio.

Persistem limitações de poucos participantes, enquadramento, câmera, ausência
de revisão individual de alguns overlays históricos e referência corporal por
início de vídeo. A [validação RA-17](reports/ra17_fps_validation_v1.md) mede o
efeito da grade em recortes MM-Fit regravados. Gravações nativas e pessoas
externas ao dataset fazem parte do
[protocolo externo](reports/external_eval_protocol_v1.md).
