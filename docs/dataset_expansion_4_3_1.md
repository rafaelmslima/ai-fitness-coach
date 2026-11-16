# Ampliação direcionada — Etapa 4.3.1

Esta etapa acrescenta vídeos oficiais e materiais de revisão, sem executar MediaPipe ou treinar. O resultado final está no [relatório de aquisição](reports/stage4_3_1_expansion_v1.md). Os dados anteriores, inclusive a revisão parcial dos overlays e os manifestos v3, permanecem intactos.

## Teto acumulado e orçamento transportado

O limite autorizado passou a **15.000.000.000 bytes decimais acumulados**, incluindo a ampliação anterior. O contador da Etapa 4.1 registra 8.819.968.913 bytes de corpos HTTP efetivamente recebidos e 8.859.552.657 bytes cobrados conservadoramente. A diferença corresponde a reservas de uma retomada histórica, não a um download fictício.

`carry_forward_budget` reconcilia os totais com cada requisição anterior. Se houver transferência ainda reservada, status desconhecido ou totais divergentes, o planejamento recusa novos downloads grandes. O contador histórico é fixado por SHA-256 e não é regravado.

O contador novo recebe somente o saldo conservador: **6.140.447.343 bytes**, com uma margem global única de 100 MB. A margem antiga não é somada novamente como consumo real. O controle limita a soma do custo anterior, das novas reservas e da margem ao teto de 15 GB. Esse contador mede conteúdo HTTP; não é uma medição de pacotes TCP/TLS.

Arquivos já existentes e verificados não são baixados novamente. w16 e os 21 CSVs estavam disponíveis antes da ampliação de 10 GB e continuam excluídos dessa transferência adicional, conforme a base histórica. As etapas posteriores de poses e revisões registraram zero downloads. O recibo `budget_carry_forward.json` explicita essa fronteira e o hash do contador anterior.

## Seleção das sessões

Os vídeos locais representavam as pessoas 0, 1, 2, 5, 6, 7, 8 e 9. As únicas pessoas ausentes eram 3 e 4:

| Sessão | Pessoa | Bytes do MP4 | Squats | Bicep curls | Jumping jacks |
| --- | ---: | ---: | ---: | ---: | ---: |
| w13 | 4 | 2.458.296.787 | 3 | 3 | 3 |
| w12 | 3 | 3.090.983.399 | 3 | 1 | 0 |

w13 tem prioridade por cobrir as três classes e acrescentar polichinelos de uma pessoa nova. w12 tem utilidade secundária: diversidade adicional para agachamento/rosca e possibilidade de reforçar a validação, que tinha somente uma pessoa. Seu custo é maior e não resolve diretamente a falta de polichinelo; essa limitação não foi escondida na seleção. Ambos cabem no saldo autorizado. Não foi adquirida outra sessão de uma pessoa já representada apenas por conter mais séries.

Antes da rede havia aproximadamente 28,47 GB livres. Uma reserva lógica de 14 GB abrange até 6,2 GB de originais/metadados, 1,8 GB de temporários, 2 GB para futuros landmarks/features/relatórios e 4 GB de segurança. Os parciais são promovidos por renomeação após checksum, sem cópia integral adicional. Não foi criado um arquivo fictício para ocupar a reserva.

## Transferência e integridade

Os tamanhos e MD5 vêm do [registro oficial Zenodo 7672767](https://zenodo.org/records/7672767), cuja resposta JSON foi preservada novamente. Os vídeos têm licença CC BY 4.0 conforme esse registro. A licença específica dos CSVs/NPYs hospedados no ZIP S3 continua separada e não é presumida a partir da licença do código ou dos vídeos.

As respostas exigem HTTPS oficial, HTTP 206 para Range, Content-Range e Content-Length exatos. ETag/If-Match protegem contra mudança do objeto. Cada requisição reserva seu teto antes da rede e contabiliza bytes recebidos. O cliente compartilhado possui trava de threads e bloqueio entre controladores; antes de cada pedido confere também que o contador histórico não mudou.

A transferência começou serial por vídeo e foi retomada com três intervalos paralelos por arquivo. A interrupção controlada atingiu somente os processos identificados desta tarefa. Os prefixos contínuos foram preservados e reconciliados pelo tamanho real antes da pré-alocação; as reservas interrompidas foram mantidas integralmente na conta conservadora. O evento está em `parallel_resume_transition.json`.

Na transferência paralela, o `.part` é pré-alocado. **Seu tamanho não indica progresso.** O progresso é o prefixo preservado mais os bytes confirmados de cada Range no journal `.parallel.json`. Os intervalos não se sobrepõem. Falhas preservam o parcial e suas reservas; o arquivo só recebe o nome original depois de tamanho completo e MD5 oficial conferidos. Também é calculado SHA-256 local.

Os testes usam payloads pequenos para conferir que a retomada não repete o prefixo, não sobrepõe intervalos e não publica um original com checksum errado. O fechamento real confere se os GETs explicam todos os bytes de cada vídeo exatamente uma vez.

## Candidatos e revisão humana

Os 21 CSVs foram relidos preservando nomes de classe e números de registro. Nas duas sessões novas há **13 séries alvo**, que originam uma proposta central por série: seis agachamentos, quatro roscas e três polichinelos. As contagens referem-se a séries anotadas, não a repetições medidas pelo projeto.

O preparo reutiliza o inspetor, as folhas de fronteira e as funções de clipes já testadas. Novos arquivos ficam em:

- `data/raw/mm-fit/w12/` e `w13/`: MP4s oficiais originais e estados de aquisição.
- `data/raw/mmfit_acquisition/stage4_3_1/`: contador novo, transporte do orçamento, metadados oficiais, plano e recibos.
- `docs/manifests/stage4_3_1/`: novos manifestos pendentes, sem alterar v1/v2/v3 anteriores.
- `data/processed/dataset_expansion/stage4_3_1/v1/`: clipes WebM, posters, amostras temporais, relatórios de fronteira, inventários e resultados das verificações.

Na [página de revisão](../data/processed/dataset_expansion/stage4_3_1/v1/review.html), conferir:

1. O movimento mostrado corresponde ao rótulo sugerido pelo CSV?
2. Há execução suficiente ao longo do trecho, ou predominam preparação, pausa e transição?
3. Cabeça, braços/punhos, quadris, joelhos e tornozelos ficam visíveis o suficiente para o uso pretendido?
4. Há dúvida nas fronteiras ou na sincronização? Consultar as folhas de contexto em cada sessão.

Todos os novos itens permanecem `pending_human`, com `usable_for_pose=false`, sem contagem de repetições atribuída ao recorte. A hipótese de identidade dos números de frame serve para localizar a inspeção, não é calibração global. Bytes válidos e um CSV oficial não provam enquadramento adequado ou alinhamento correto.

É possível registrar decisões por clipe e copiar o resumo ou baixar o JSON. Os campos não são salvos automaticamente. A exportação não grava aprovações nos manifestos; uma decisão posterior deverá gerar versão nova com proveniência. Nenhum candidato novo entra no treinamento ou no pipeline de features antes disso.

## Grupos propostos e generalização

A divisão vigente continua: treino 0/1/2/5/8, validação 6 e teste 7/9. As pessoas novas ainda não têm grupo ativado.

Proposta recomendada: acrescentar **3 à validação e 4 ao teste**, preservando os grupos atuais das oito pessoas. Isso cria potencial para polichinelos de outra pessoa no teste, sem depender só de w20-row027. A pessoa 3 não tem rótulos de polichinelo; sua contribuição é em duas classes.

Alternativa: pessoa 3 no treino e 4 na validação. Melhora diversidade/qualidade potencial da validação, mas não acrescenta diretamente polichinelos ao teste. As duas alternativas estão registradas separadamente, sem ativação automática e sem uso de desempenho de classificadores para escolher grupos.

O inventário atribui o mesmo grupo proposto a todas as sessões de cada pessoa, inclusive as não baixadas. Mais janelas da mesma pessoa não criam pessoas independentes. Para generalização, precisamos de diversidade de corpos, enquadramentos e execução, além de cobertura das três classes por grupo. O equilíbrio deve ser conferido depois da revisão e das máscaras, não prometido apenas pelo número de séries.

O conjunto aprovado atual permanece com 69 segmentos e 236 janelas completas candidatas após a revisão dos overlays. Há dez candidatas adicionais com NaN e 30 janelas para revisão. Nenhuma dessas contagens melhora automaticamente por adquirir um MP4 novo.

## Comandos

```powershell
.\.venv\Scripts\python.exe scripts/expand_dataset.py plan
.\.venv\Scripts\python.exe scripts/expand_dataset.py acquire
.\.venv\Scripts\python.exe scripts/expand_dataset.py status
.\.venv\Scripts\python.exe scripts/expand_dataset.py prepare
.\.venv\Scripts\python.exe scripts/expand_dataset.py finalize

# Somente validar um JSON preenchido posteriormente, sem gravar aprovação:
.\.venv\Scripts\python.exe scripts/expand_dataset.py validate-review --response CAMINHO_DO_JSON
```

`acquire` retoma usando o mesmo contador e os mesmos journals, sem zerar o orçamento. Um arquivo final verificado é reutilizado; divergência é preservada e interrompe sua utilização. `prepare` pode preparar uma sessão já recebida enquanto outra ainda é baixada, mantendo um registro do que falta. `finalize` só aceita transferência encerrada e fila pronta; verifica hashes, histórico, inventários e executa pytest/pip check.

O fechamento gera o [relatório medido](reports/stage4_3_1_expansion_v1.md), sem resultados fictícios de modelos. Não houve novo ZIP, sensores, NPY, MediaPipe, contagem, interface Streamlit ou classificação nesta etapa. O próximo passo é a revisão dos candidatos e uma decisão explícita sobre os grupos propostos.
