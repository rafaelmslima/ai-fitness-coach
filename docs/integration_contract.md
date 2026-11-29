# Contrato frontend/backend — preliminar v1

Import estável, somente biblioteca padrão, sem carregar MediaPipe, NumPy, scikit-learn
ou Streamlit:

```python
from src.pipeline import AnalysisResult, analyze_video

result: AnalysisResult = analyze_video(video_path="video-local.mp4")
```

Definição: `src/pipeline/contract.py`. Fachada: `src/pipeline/__init__.py`.
Implementação: `src/pipeline/service.py` e `src/pipeline/real_analysis.py`.
No workspace da RA-05, o Streamlit usa uma chamada Python síncrona. A interface
React em outra branch precisa do adaptador REST de RA-07 e RA-08.
Veja [a auditoria e o fluxo local](pipeline_analysis.md).

## Campos e convenções

`AnalysisResult` é uma dataclass com argumentos nomeados e validação na construção.
Use `dataclasses.asdict(result)` para JSON; objetos não são dicionários.

| Campo | Tipo | Semântica |
| --- | --- | --- |
| `status` | `Literal['success', 'error']` | Resultado da solicitação; aviso não implica erro. |
| `exercise` | `Literal['squats', 'bicep_curls', 'jumping_jacks'] \| None` | Classe identificada; obrigatória em sucesso, ausente em erro. |
| `repetitions` | `int \| None` | Inteiro não negativo; `None` se não estimável. Zero significa zero observado. |
| `confidence` | `float \| None` | Finito em [0, 1], apenas se a medida estiver definida/validada. Hoje sempre `None`. |
| `warnings` | `list[str]` | Lista própria por resultado, strings não vazias; pode estar vazia. |
| `message` | `str` | Mensagem amigável não vazia; erros usam prefixo `[CODE]`. |
| `duration_seconds` | `float \| None` | Duração do conteúdo do vídeo, em segundos; não é tempo de execução. |
| `processed_frames` | `int \| None` | Frames efetivamente processados; não é total presumido do vídeo. |

Ausência usa `None`/`null`; não usar NaN, infinito, strings vazias ou números fictícios.
Floats devem ser passados como `float`, e inteiros como `int`; booleanos são recusados.
Uma classe pode estar disponível e a contagem indisponível: sucesso com warning e
`repetitions=None`. Se não houver classe confiável, retornar erro, sem inventar classe.
Erros sempre têm classe, contagem e confiança `None`. Duração e frames podem
estar disponíveis quando houve processamento. Nunca tratar confidence como nota de
postura. Se RA-03 definir uma medida, documentar método/calibração e limitações antes
de preenchê-la. Mudanças no contrato exigem revisão de ambos.

## Erros e propriedade dos arquivos

Erros esperados retornam `AnalysisResult(status='error', message='[CODE] mensagem')`.
O código está no prefixo da mensagem para manter os oito campos acordados. A UI deve
usar `status` e exibir a mensagem, sem depender do texto traduzido para decisões.

| Código | Situação | Implementado hoje? |
| --- | --- | --- |
| `INVALID_PATH` | Caminho vazio ou URL. | Sim. |
| `INVALID_VIDEO` | MP4 ausente, inacessível, indecodificável ou inválido. | Sim. |
| `UNSUPPORTED_FPS`, `UNSUPPORTED_TIMING`, `UNRELIABLE_TIMESTAMPS` | Entrada incompatível com 30 FPS CFR e timestamps regulares. | Sim. |
| `INSUFFICIENT_POSE` | Nenhuma pose detectada. | Sim. |
| `NO_ELIGIBLE_WINDOWS` | Houve pose, mas nenhuma janela elegível. | Sim. |
| `TIED_VOTES`, `NO_STRICT_MAJORITY` | A votação não definiu uma classe. | Sim. |
| `POSE_FAILURE`, `MODEL_UNAVAILABLE` | SDK falhou ou dependências/artefatos estão ausentes ou incompatíveis. | Sim. |
| `INTERNAL_ERROR` | Falha inesperada. O detalhe fica no log local. | Sim. |

`video_path` deve ser `str`: tipo incorreto gera `TypeError`, um erro de programação.
Construção inválida de resultado ou cenário demo desconhecido gera `ValueError`.
Exceções inesperadas retornam erro genérico na fachada. O modo demo tem um ponto de
entrada separado, acionado explicitamente pela interface.

O frontend é dono do upload temporário: cria caminho seguro, fecha o handle antes da
chamada no Windows, mantém o arquivo até o retorno e limpa em sucesso/erro. O backend
recebe caminho de arquivo local confiável, faz validação técnica, libera leitores antes
de retornar e não apaga/modifica a entrada. Não aceitar URL como entrada. MVP: MP4
curto (~30 s), uma pessoa e um exercício. O Streamlit limita o upload a 50 MiB.
A fachada Python recebe um caminho confiável. Os limites de upload HTTP de 100 MiB
e 30 s pertencem à fronteira REST, ainda pendente nesta etapa.

## Demonstração separada e exemplos

Mock: `src/pipeline/demo.py`, função `analyze_video_demo`. É opt-in, nunca fallback da
fachada real. Não lê nem valida arquivo e não extrai informação do nome/caminho. Os
resultados fixos servem apenas para exercitar a tela; não representam avaliações reais.
Classe/contagem sintéticas aparecem somente com marcação DEMONSTRAÇÃO.

```python
from dataclasses import asdict
import json
from src.pipeline.demo import analyze_video_demo

for scenario in ("success", "error", "low_quality"):
    result = analyze_video_demo("ignorado.mp4", scenario=scenario)
    print(json.dumps(asdict(result), ensure_ascii=False, allow_nan=False))
```

| Cenário | Status | Classe | Repetições | Confiança | Avisos |
| --- | --- | --- | --- | --- | --- |
| success | success | squats | 5 (fixas, sintéticas) | null | DEMONSTRAÇÃO |
| error | error | null | null | null | DEMONSTRAÇÃO; mensagem INVALID_VIDEO |
| low_quality | success | jumping_jacks | null | null | DEMONSTRAÇÃO e enquadramento sintético insuficiente |

Nos três cenários duração e frames são `None`, pois nenhum vídeo foi processado.
Os [JSONs versionados](examples/) contêm exatamente essas saídas. O banner da UI
deve permanecer visível em todas as telas/estados de demonstração.

## Chamadas de demonstração e análise real

A demonstração usa um import explícito:

```python
from src.pipeline.demo import analyze_video_demo

result = analyze_video_demo(video_path, scenario="success")
```

O modo real do Streamlit usa:

```python
from src.pipeline import analyze_video

result = analyze_video(video_path)
```

Mantenha a renderização baseada no mesmo objeto. Instale também requirements do
backend e obtenha o artefato documentado. Faça smoke test real conjunto. Se mantiver
modo demo opcional, rotule-o sempre; modo real não deve usar valores fixos.

Verificação isolada, inclusive no ambiente frontend:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_integration_contract.py -p no:cacheprovider
```
