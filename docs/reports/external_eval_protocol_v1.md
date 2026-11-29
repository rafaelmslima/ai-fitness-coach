# Protocolo pré-registrado de avaliação externa v1

A avaliação mede generalização para vídeos de celular de pessoas fora do
MM-Fit. Registre o conjunto e as contagens humanas antes da primeira
inferência. Preserve o manifesto original e use seu SHA-256 para identificar
a execução. Este protocolo fixa a coleta e o cálculo das métricas antes que
os resultados sejam conhecidos.

## Coleta

- Inclua ao menos duas pessoas externas ao MM-Fit, com consentimento para
  gravação, análise e uso acadêmico. Identifique cada pessoa por pseudônimo.
- Grave pelo menos dois vídeos distintos por pessoa e exercício, com um
  mínimo de 12 vídeos no total. Os exercícios são agachamento (`squats`),
  rosca bíceps (`bicep_curls`) e polichinelo (`jumping_jacks`).
- Use ao menos dois modelos de celular na coleta. Registre modelo, FPS de
  captura e orientação de cada vídeo. Preserve a orientação e o FPS do
  arquivo original.
- Use MP4 de 5 a 20 segundos, com uma pessoa e um único exercício por vídeo.
  Enquadre o corpo inteiro. Guarde os arquivos em `data/external/`, ignorado
  pelo Git, e mantenha os registros de consentimento fora do repositório.
- Reserve o conjunto cego para vídeos cuja saída ainda será observada pela
  primeira vez após a anotação. Exclua os três clipes já analisados no
  [smoke de formato](mvp_1_0_phone_smoke_v1.md).

## Referência humana

Faça a anotação independentemente da saída do sistema. Conte os ciclos
completos visíveis. Um ciclo retorna à posição inicial do exercício. Exclua
ciclos cortados no início ou no fim da gravação. Registre zero quando nenhum
ciclo estiver completo.

Para rosca, registre a modalidade e os ciclos completos do braço esquerdo
e do direito. Em rosca bilateral, cada par simultâneo completo vale uma
repetição e os dois totais por braço coincidem com o total humano. Em rosca
alternada, cada ciclo completo de um braço vale uma repetição e o total
humano é a soma dos braços.

Copie o [manifesto de exemplo](../manifests/external_eval_v1.template.json)
para `data/external/manifest.json`. Substitua a entrada EXEMPLO pelo conjunto
preenchido de acordo com o [schema](../manifests/external_eval_v1.schema.json).
Se usar validação de schema em editor, ajuste o caminho de `$schema` para
`../../docs/manifests/external_eval_v1.schema.json`. O avaliador também verifica
os requisitos que envolvem múltiplos vídeos e a consistência dos totais de
rosca. Revise as anotações antes de rodar o motor.

## Execução

Na raiz do projeto, instale as dependências científicas e confira os modelos
seguindo as [instruções de integração](../ra08_integration.md). Use o ambiente
Python correspondente. O mesmo manifesto serve para inferência local ou
via uma API em modo real. Antes de enviar vídeos a uma API pela rede,
confirme que o consentimento cobre o destino.

```powershell
python scripts/evaluate_external.py --manifest data/external/manifest.json --videos data/external
python scripts/evaluate_external.py --manifest data/external/manifest.json --videos data/external --api http://127.0.0.1:8000/api/v1
```

Cada execução gera `report.md` e `report.json` em
`.local/external_eval/<timestamp>/`. A tabela registra o resultado, a
mensagem, os avisos e o tempo de cada vídeo. No modo API, o tempo inclui a
requisição de upload e resposta. O FPS medido usa a mediana dos intervalos
entre PTS válidos do vídeo e fica indisponível quando essa medida falha.
Essa leitura ocorre fora do intervalo cronometrado para a inferência.

## Métricas

Calcule os indicadores sobre o conjunto completo e por exercício anotado.
Mantenha todos os vídeos registrados no denominador e registre os motivos
de erro e abstenção.

| Indicador | Cálculo |
| --- | --- |
| Acurácia de classificação | Classes corretas divididas por todos os vídeos do grupo. |
| Classe inconclusiva | Número de vídeos sem classe prevista, com o motivo na tabela por vídeo. |
| Cobertura da contagem | Saídas com contagem numérica divididas por todos os vídeos do grupo. Zero é uma saída numérica. |
| Contagem inconclusiva | Número de vídeos com classe prevista e contagem indisponível. |
| Percentual de contagens exatas | Saídas iguais à anotação, divididas pelas comparáveis. Uma saída é comparável quando a classe está correta e a contagem é numérica. |
| MAE | Média do erro absoluto em ciclos nas saídas comparáveis. |
| Tempo de processamento | Segundos por vídeo, medidos pelo relógio monotônico do avaliador. |

Quando não houver saídas comparáveis, o percentual de exatas e o MAE
ficam indisponíveis. O protocolo registra as métricas para o aceite
conjunto e a documentação das limitações observadas.
