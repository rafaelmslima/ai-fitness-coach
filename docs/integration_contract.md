# Contrato frontend/backend — preliminar v1

Import estável, somente biblioteca padrão, sem carregar MediaPipe, NumPy, scikit-learn
ou Streamlit:

```python
from src.pipeline import AnalysisResult, analyze_video

result: AnalysisResult = analyze_video(video_path="video-local.mp4")
```

Definição: `src/pipeline/contract.py`. Fachada: `src/pipeline/__init__.py`.
Implementação reservada: `src/pipeline/service.py`.
**Hoje a fachada real retorna `[BACKEND_NOT_READY]`; ela não analisa o vídeo.**
RA-05 implementará o pipeline, RA-06 estabilizará a entrega, EM-04 integrará a tela.
O MVP usa chamada Python síncrona no mesmo processo; não exige API HTTP.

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
Erros sempre têm classe, contagem e confiança `None`; duração/frames parciais podem
ser conhecidos numa futura implementação. Nunca tratar confidence como nota de
postura. Se RA-03 definir uma medida, documentar método/calibração e limitações antes
de preenchê-la. Mudanças no contrato exigem revisão de ambos.

## Erros e propriedade dos arquivos

Erros esperados retornam `AnalysisResult(status='error', message='[CODE] mensagem')`.
O código está no prefixo da mensagem para manter os nove campos acordados; a UI deve
usar `status` e exibir a mensagem, sem depender do texto traduzido para decisões.

| Código | Situação | Implementado hoje? |
| --- | --- | --- |
| `INVALID_PATH` | Caminho vazio. | Sim, sem ler disco. |
| `BACKEND_NOT_READY` | Pipeline/modelo ainda não implementados. | Sim, para qualquer caminho não vazio. |
| `INVALID_VIDEO` | MP4 ausente, indecodificável ou inválido. | Somente cenário demo; real em RA-05. |
| `VIDEO_LIMIT_EXCEEDED` | Excede limites acordados de duração/tamanho. | Planejado em RA-05/EM-02. |
| `INSUFFICIENT_POSE` | Sem pose/cobertura suficiente para classificar. | Planejado em RA-05. |
| `MODEL_UNAVAILABLE` | Artefato ausente/incompatível na implementação real. | Planejado em RA-03/05. |

`video_path` deve ser `str`: tipo incorreto gera `TypeError`, um erro de programação.
Construção inválida de resultado ou cenário demo desconhecido gera `ValueError`.
Exceções inesperadas não devem virar sucesso ou acionar demonstração; a futura UI
as trata com mensagem genérica e diagnóstico local, liberando recursos em `finally`.

O frontend é dono do upload temporário: cria caminho seguro, fecha o handle antes da
chamada no Windows, mantém o arquivo até o retorno e limpa em sucesso/erro. O backend
recebe caminho de arquivo local confiável, faz validação técnica, libera leitores antes
de retornar e não apaga/modifica a entrada. Não aceitar URL como entrada. MVP: MP4
curto (~30 s), uma pessoa, um exercício; limite exato de bytes/duração será acordado
entre EM-02/RA-05. A entrada provisória não implementa essas validações.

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

## Substituir mock pela implementação real

Durante EM-03, mantenha o import explícito no ponto de integração da interface:

```python
from src.pipeline.demo import analyze_video_demo

result = analyze_video_demo(video_path, scenario="success")
```

Após RA-05 e RA-06, em EM-04, altere somente esse ponto e remova escolhas de cenário:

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
