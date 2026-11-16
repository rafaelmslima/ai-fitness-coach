# Segunda rodada de revisão visual — MM-Fit

Antes de extrair novas poses, esta rodada amplia a revisão dos vídeos já disponíveis. O objetivo é ter mais séries por classe e participante, sem depender apenas de um clipe por exercício/pessoa. Nenhum classificador foi treinado e nenhum novo download foi realizado.

Abra a [segunda fila de revisão](../../data/processed/training_preparation/stage4_1/review_round2_v1/review.html). As aprovações registradas na [primeira revisão](stage4_1_human_review_v1.md) foram preservadas.

## Materiais preparados

A fila cobre **51 registros pendentes**, sendo **17 agachamentos, 17 roscas bíceps e 17 polichinelos**, nas oito sessões locais. São 50 registros ainda não examinados e uma reinspeção contextual de w18-row028, cujo clipe anterior continha execução seguida de pausa e conversa.

- **46 candidatos de 4 segundos:** mesmos frames centrais já propostos nos manifestos, sem alteração de limites.
- **3 candidatos novos de 3 segundos:** w05-row029, w05-row030 e w17-row031. Seus intervalos originais não comportavam a regra de uma janela de 4 segundos mais outra janela inteira de margem. A sugestão menor usa a mesma regra geométrica de margem; continua pendente.
- **2 vídeos de contexto:** w18-row028, para nova seleção, e w16-row030, cuja anotação tem somente 40 frames. Incluem dois segundos antes/depois da anotação, limitados ao vídeo. São materiais de inspeção, não exemplos puros aprovados da classe.

Nos dois casos de contexto, não foi escolhido automaticamente um novo trecho confiável. Os outros dois registros de polichinelo de w18 também estão incluídos como candidatos independentes para revisão. Nenhum offset temporal global foi inferido.

O contexto extra não altera os frames nem as repetições do CSV. Todos os itens da nova fila permanecem `pending_human`, com `usable_for_pose=false` e sem alvo de repetições. Os vídeos e as aprovações anteriores permanecem intactos.

## Como revisar e registrar

1. Assista a cada clipe e confira classe, execução ao longo do trecho e visibilidade do corpo.
2. Escolha **Aprovado**, **Aprovado com ressalvas**, **Reprovado** ou **Pendente**. Descreva o motivo nas observações quando houver ressalvas ou reprovação.
3. Nos dois vídeos de contexto, para aprovar um recorte é necessário informar os frames absolutos de início/fim, visíveis na faixa do vídeo. Se não houver um recorte útil ou limites claros, mantenha pendente ou reprove com justificativa. A aprovação não abrange o contexto inteiro.
4. Ao terminar uma sessão ou parte da revisão, clique em **Gerar resumo da revisão** e copie o texto para a conversa, ou use **Baixar revisão (JSON)**. É permitido revisar por partes: as demais decisões continuam pendentes.

**Os campos não são salvos automaticamente.** Copie o resumo ou baixe o JSON antes de fechar/recarregar a página. O arquivo exportado registra respostas e a versão da fila; não altera os manifestos nem envia dados pela rede. A decisão humana deverá ser registrada posteriormente em novas versões dos manifestos, com sua proveniência.

Uma resposta por texto também é suficiente, desde que identifique os segmentos. Exemplo de formato, sem representar decisão real:

```text
w05-row002: aprovado
w05-row029: aprovado_com_ressalvas | descrever a ressalva observada
```

## Arquivos e reprodução

- `src/data/review_queue.py`: planeja somente entradas pendentes e valida respostas explícitas, sem gravar aprovações.
- `scripts/prepare_review_round2.py`: verifica as fontes locais, extrai prévias WebM/VP8, confere sua decodificação e gera a página com formulário local.
- `tests/test_review_queue.py`: testa exclusão de aprovados, preservação das fontes, propostas curtas/contextuais, limites das respostas e extração de uma prévia pequena.
- `data/processed/training_preparation/stage4_1/review_round2_v1/queue_plan.json`: plano anterior à geração de vídeos.
- `queue_manifest.json`, na mesma pasta: intervalos, hashes, FPS, codec, timestamps reportados por frame e proveniência das prévias concluídas.
- `clips/`: 51 vídeos derivados e imagens iniciais. Os vídeos originais são somente lidos.

As prévias usam WebM/VP8, com o mesmo formato que o usuário conseguiu assistir na rodada anterior. O OpenCV pode imprimir um aviso sobre a tag FOURCC `VP80` no contêiner WebM; a gravação é aceita somente após a conferência do codec real, FPS, resolução e decodificação de todos os frames. Isso não equivale a aprovação visual do movimento.

Comandos:

```powershell
.\.venv\Scripts\python.exe scripts/prepare_review_round2.py
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pip check

# Depois de receber um JSON exportado, apenas validar, sem alterar manifestos:
.\.venv\Scripts\python.exe scripts/prepare_review_round2.py --validate-response CAMINHO_DO_JSON
```

O gerador recusa sobrescrever uma rodada existente. As respostas devem corresponder ao hash da fila, sem IDs duplicados ou registros não exibidos. Um recorte aprovado deve estar dentro do vídeo assistido e continuar parcial; nenhuma resposta pode atribuir repetições de uma série inteira ao trecho.

## Verificações e limites

Foram revalidados os hashes dos vídeos/CSVs das oito sessões, os metadados e as anotações com o validador existente. **221 testes passaram em 5,42 segundos** e `pip check` retornou `No broken requirements found.` A sintaxe do JavaScript do formulário foi verificada com o Node já instalado. Não foram instaladas dependências.

O registro final da geração e das verificações locais fica em `review_round2_v1/verification.json`. Os testes locais de decodificação e sintaxe não substituem a revisão humana no navegador. Nenhuma resposta humana desta segunda rodada foi presumida.

A pasta continua sem repositório Git identificado: os comandos iniciais de status/remotos retornaram `not a git repository`; não foi possível verificar uma main remota.

Após a revisão, as decisões serão registradas em versões novas dos manifestos. Só então os trechos efetivamente liberados poderão entrar na extração de poses e na política de qualidade, preservando a divisão por participante e sem incorporar pendências ao conjunto aprovado.
