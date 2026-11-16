# Preparação supervisionada multissessão — Etapa 4.3

Esta etapa transforma **69 segmentos visualmente aprovados em oito manifestos v3** em poses, máscaras e atributos, sem treinar um modelo. São 8.302 frames de oito participantes, com 25 trechos de agachamento, 25 de rosca e 19 de polichinelo. Os três resultados iniciais de w16 são reutilizados; MediaPipe deve receber somente os outros 66 trechos, com 7.942 frames.

O resultado medido está no [relatório da execução](reports/stage4_3_processing_v1.md) e na pasta `data/processed/supervised_preparation/stage4_3/v1/`. As descrições das etapas anteriores continuam como histórico de seu escopo original.

## Fluxo e responsabilidades

1. O inventário da segunda revisão humana identifica as oito versões v3 e seus hashes. É a seleção principal, substituindo o escopo antigo de 22 segmentos. Manifestos anteriores só são lidos para conferir a proveniência de resultados reutilizados.
2. As fontes locais são verificadas por tamanho/metadados, SHA-256, MD5 e correspondência com CSVs. O mapeamento de participante vem do notebook oficial já preservado e fixado por hash. Erro em uma fonte é registrado para seus segmentos; não autoriza usar outra versão silenciosamente.
3. O mesmo bundle oficial Pose Landmarker Full float16 é conferido por SHA-256. Usamos CPU, VIDEO, `num_poses=1`, detecção/presença/rastreamento em 0,5, sem segmentação e um rastreador novo por segmento. Não há download de vídeos/modelos ou mudança para poses NPY do MM-Fit.
4. Os frames BGR são convertidos para RGB antes da inferência. A política `VideoClock` preserva PTS quando confiáveis e registra fallback absoluto frame/FPS e guarda monotônica quando necessário. Índices absolutos, PTS brutos e tempo efetivamente enviado ao MediaPipe ficam separados. Isso não calibra os números do CSV.
5. Os arrays/JSONL são validados entre si. A política `QualityPolicy` produz as mesmas máscaras estáticas e temporais da Etapa 3.2, sem corrigir coordenadas. Ausência permanece NaN com máscara.
6. Os mesmos nove atributos XY são calculados por `compute_frame_features`, com os mesmos nomes, ordem, fórmulas e unidades. X/Y são convertidos para pixels antes da geometria. As distâncias usam o primeiro tronco válido como referência causal por segmento, com vetores mínimos de 1 pixel e escala corporal mínima de 20 pixels. Z e coordenadas mundiais são preservados no bruto, mas não entram nas features.
7. Janelas completas de 30 frames, passo 30, agregam média, desvio padrão populacional, mínimo e máximo de cada atributo: **9 × 4 = 36 valores**. Cada atributo exige pelo menos 24 observações válidas em 30. Os quatro agregados do atributo ficam NaN quando essa cobertura não é alcançada. Uma janela não precisa ser apagada por ter algum atributo ausente.
8. Os 69 segmentos são consolidados com máscaras e metadados separados. Um inventário lista toda conclusão ou erro. Nenhum imputador, scaler, seletor ou classificador é ajustado.

As CLIs antigas de extração/qualidade/features continuam com sua barreira original de três trechos w16. A nova orquestração reutiliza as funções centrais por meio de `scripts/process_approved_segments.py`, sem enfraquecer silenciosamente as garantias históricas.

## Reúso dos três resultados antigos

Os IDs w16-row001, w16-row024 e w16-row031 precisam corresponder exatamente à classe e aos frames aprovados no v3. Conferimos os hashes dos NPZ/JSONL, máscaras, tabela de features, metadados e vínculos com revisões humanas anteriores. O modelo e as políticas também precisam corresponder.

Os valores antigos são lidos e copiados para a nova consolidação, sem nova inferência, nova máscara ou recálculo geométrico. Seus arquivos originais permanecem intactos. A etapa acrescenta somente diagnósticos de janelas e uma cópia WebM da prévia existente para o navegador; isso não modifica a representação numérica anterior. As três revisões de overlays anteriores são preservadas e não se estendem às outras 66 extrações.

## Pausa, preparação e transição

Os intervalos w17-row034 e w18-row028 continuam integralmente no inventário aprovado. A revisão humana relatou parada, mas não fixou todas as fronteiras exatas de execução e pausa. A confirmação do usuário mantém w18-row028 em **116951–117152**, inclusive a ressalva temporal.

Todas as janelas desses dois trechos recebem `human_reported_pause_or_transition_unlocalized`. O sistema não transforma um comentário aproximado em frames exatos, não corta os segmentos e não troca o rótulo original por uma nova classe de repouso.

Para os demais trechos, há um diagnóstico fixo e conservador de pouco movimento:

- Coordenadas XY em pixels são diferenciadas apenas entre pares consecutivos, válidos na máscara temporal XY, usando timestamps e a referência corporal causal.
- Consideramos ombros, cotovelos, punhos, quadris, joelhos e tornozelos. Um par requer pelo menos seis desses pontos e ao menos um punho observável; sem isso, não concluímos que o corpo está parado.
- A velocidade usada é a **máxima entre os pontos observáveis**, em comprimentos de tronco por segundo. Exigimos cobertura de 80% dos pares internos da janela e marcamos pouco movimento se pelo menos 80% deles estiverem abaixo de **0,15 troncos/s**.
- Falta de observabilidade também vai para revisão. Uma janela com pouco movimento pode ser postura estável, movimento lento ou falha da estimativa; o alerta não confirma pausa ou erro.

Esse diagnóstico não foi treinado nem ajustado pelas classes ou pelo desempenho em validação/teste. Sua política é registrada, e seus valores não entram em X. Os scores e as velocidades não geram aprovação humana.

`label_status=needs_review` significa incerteza sobre atribuir a classe do segmento a toda a janela. Essas janelas permanecem no conjunto integral e em um arquivo separado. `segment_label_candidate` indica somente que esses critérios não levantaram uma dúvida adicional; não certifica pureza de rótulo ou precisão dos landmarks.

## Saídas e esquema

| Caminho dentro da execução | Conteúdo |
| --- | --- |
| `started.json` | Seleção v3, hashes protegidos, modelo, ambiente, versões de código e políticas. |
| `progress.json`, `processing_summary.json` | Progresso, conclusões, erros e preservação dos arquivos anteriores. |
| `segments/ID/pose/` | Nas extrações novas: JSONL bruto, NPZ, metadados, WebM sobreposto e folhas/imagens para auditoria. |
| `segments/ID/quality/` | Máscaras, estatísticas, movimento diagnóstico e avaliação da elegibilidade de rótulos das janelas. |
| `segments/ID/features/` | Nove features por frame e 36 agregados por janela, com máscaras e proveniência. |
| `segments/ID/segment_result.json` | Recibo completo do segmento, fontes, limites, tempos, hashes e status de revisão. |
| `dataset/frame_features.npz` / `.csv` | Todos os frames e nove features; NaN e máscara preservados. |
| `dataset/window_features.npz` / `.csv` | Todas as janelas completas, 36 features, cobertura e metadados. |
| `dataset/all_windows.npz` | Interface numérica X/y para todas as janelas, inclusive as incertas. |
| `dataset/candidates_with_missing.npz` | Janelas sem alerta de rótulo e com ao menos um agregado válido; podem conter NaN. |
| `dataset/candidates_complete_case.npz` | Subconjunto explícito com todos os 36 agregados válidos e sem alerta de rótulo. Não é imputação. |
| `dataset/uncertain_windows.npz` | Janelas que precisam de revisão de rótulo; ficam fora dos candidatos. |
| `dataset/no_eligible_features.npz` | Janelas sem agregado elegível, mesmo quando o arquivo contém zero linhas. |
| `dataset/*inventory*` | Inventários por segmento, participante, classe e grupo proposto. |
| `dataset/*missing*`, `dataset/window_eligibility.*` | Ausências, causas primárias, cobertura e elegibilidade por feature/janela. |
| `dataset/windows_requiring_review.csv` / `.json` | Lista objetiva de janelas incertas, frames, razões, observabilidade e caminho da prévia. |
| `dataset_report.json`, `plots/`, `audit.html` | Métricas descritivas reais e materiais de auditoria. |
| `pose_review_template.json` | Modelo para uma revisão humana futura dos 66 overlays novos. Mantém as três revisões anteriores separadas. |
| `output_manifest.json`, `verification.json` | Hashes das saídas e verificações finais; não são métricas de classificação. |

O NPZ bruto das novas extrações estende de forma compatível o esquema anterior com `participant_id` inteiro por frame, também no JSONL. Os campos originais, 33 landmarks, scores, ausência explícita e coordenadas mundiais são preservados. As prévias agora usam WebM/VP8; o codec não muda a inferência ou o esquema de features.

Nos NPZ de interface de ML:

```python
import numpy as np

path = "data/processed/supervised_preparation/stage4_3/v1/dataset/candidates_complete_case.npz"
with np.load(path, allow_pickle=False) as data:
    X = data["X"]                 # somente 36 agregados numéricos
    y = data["y"]                 # classe em array separado
    valid = data["X_valid"]       # máscara, mesma forma de X
    people = data["participant_id"]
    split = data["split"]         # train / validation / test
    print(X.shape, y.shape, people.shape)
```

Os metadados também incluem sessão, segmento, registro CSV, frames, timestamps, revisão visual e `source_window_index`, que permite encontrar a linha no conjunto integral. Os CSVs são tabelas de auditoria com metadados; não se deve usar automaticamente todas as suas colunas como X.

NaN não é zero: zero pode ser um ângulo/deslocamento válido, enquanto NaN significa que a medida não pôde ser calculada com a política. A consolidação não preenche essas células. Se a etapa futura utilizar imputação, seus parâmetros devem ser ajustados somente no treino.

## Execução e retomada

Na raiz do projeto:

```powershell
.\.venv\Scripts\python.exe scripts/process_approved_segments.py --phase segments
.\.venv\Scripts\python.exe scripts/process_approved_segments.py --phase consolidate

# Para uma execução nova completa, sempre com outro destino:
.\.venv\Scripts\python.exe scripts/process_approved_segments.py --output data/processed/supervised_preparation/stage4_3/OUTRA_EXECUCAO

# Somente se a fase de segmentos tiver sido interrompida:
.\.venv\Scripts\python.exe scripts/process_approved_segments.py --phase segments --resume
```

O destino precisa ficar dentro de `data/processed`. A CLI recusa sobrescrever uma execução anterior. Na retomada, fontes e recibos concluídos são conferidos antes de pular resultados; pastas parciais são preservadas e viram erros documentados, sem regravar dados. Um erro local não autoriza processar reprovados ou outras sessões. O conjunto integral precisa explicar todos os segmentos como concluídos ou com erro documentado.

## Qualidade e primeiro treinamento

Detecção mede se uma pose foi retornada, não se suas articulações estão corretas. Cobertura de features mede se os pontos e cálculos passaram nas regras; também não mede precisão. Por isso, as prévias de possíveis problemas ficam acessíveis e os novos overlays permanecem pendentes de revisão humana.

A proposta por participante permanece: treino 0/1/2/5/8, validação 6 e teste 7/9. Nenhuma pessoa cruza grupos. As janelas dentro de uma série não são exemplos independentes. A generalização para pessoas novas depende desse isolamento, de dados suficientes e de uma avaliação futura; não é demonstrada pelo aumento do número de janelas.

O relatório distingue estrutura tecnicamente preparada para um experimento de aprovação visual e de desempenho. Antes do primeiro treino, revisar os overlays prioritários e escolher explicitamente um subconjunto: completo, ou com tratamento de ausências ajustado só no treino. Manter janelas de pausa/transição incertas fora dos rótulos confiáveis até uma decisão própria sobre elas.

## Verificações

Os testes novos cobrem planejamento v3, exclusão dos quatro reprovados, limites e sobras de janelas, ordem das features, reúso, ausência de pose, participante no JSONL/NPZ, WebM e incerteza temporal, sem baixar dados ou usar os dados de avaliação para ajuste estatístico. A suíte completa e `pip check` são registrados na execução final.

Os dados brutos, modelos locais, manifestos, revisões e todos os derivados anteriores têm hashes verificados antes/depois. O estado Git é consultado antes do trabalho; como a pasta não é um repositório, não há main remota verificável nesta execução.
