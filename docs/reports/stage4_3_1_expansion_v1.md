# Etapa 4.3.1 — ampliação direcionada do MM-Fit

Transferência HTTP adicional desta etapa: **5.549289562 GB decimais**. Acumulado: **14.369258475 GB de 15 GB**; saldo observado: **0.630741525 GB**.

A cobrança conservadora acumulada é 14499281899 bytes, com uma única margem adicional de 100000000 bytes. O saldo seguro depois dessas reservas é 400718101 bytes. O orçamento anterior não foi zerado nem regravado; seus 8.819.968.913 bytes observados e 8.859.552.657 bytes conservadores foram transportados com hash e reconciliação por requisição.

## Arquivos e pessoas acrescentados

| Sessão | Pessoa | Bytes do MP4 | Agachamentos | Roscas | Polichinelos |
| --- | ---: | ---: | ---: | ---: | ---: |
| w12 | 3 | 3090983399 | 3 | 1 | 0 |
| w13 | 4 | 2458296787 | 3 | 3 | 3 |

w13 foi priorizado por acrescentar uma pessoa ausente com as três classes, inclusive três séries de polichinelo. w12 acrescenta a outra pessoa ausente para agachamento/rosca e pode reforçar a validação, mas não possui polichinelos anotados. Ambos cabem no saldo; não foram adquiridas sessões repetidas de pessoas já representadas. w12 tem menor utilidade direta para o gargalo de polichinelo e foi selecionado como diversidade adicional, não como reforço fictício dessa classe.

Os vídeos locais passam a representar 10 pessoas. Os exemplos aprovados continuam representando oito: os novos dados ainda dependem de revisão. Os 21 CSVs foram relidos/verificados, e o inventário relaciona sessões, pessoas, classes e disponibilidade local.

## Integridade, condições de uso e retomada

Fonte: [Zenodo 7672767](https://zenodo.org/records/7672767), cuja resposta oficial foi obtida e preservada novamente. Licença dos vídeos informada pelo registro: CC BY 4.0. URL, tamanho, MD5 oficial, SHA-256 local, ETag e identificação do registro constam dos recibos e inventários. A licença específica dos CSVs/NPYs do ZIP continua uma questão separada, não inferida de MIT do código ou CC BY dos vídeos.

As respostas Range exigem HTTP 206, Content-Range e tamanho exatos, com If-Match/ETag. Os MP4s completos passaram na conferência de tamanho e MD5 oficial. SHA-256 local foi registrado. A lista de GETs recebidos cobre cada byte de cada vídeo exatamente uma vez; não houve download redundante de payload. Não foram baixados novos NPYs, ZIP completo ou sensores; poses de representações distintas não foram misturadas.

Houve uma pausa controlada para trocar a transferência serial por intervalos paralelos. Os prefixos recebidos foram preservados, os bytes confirmados no disco reconciliados e as reservas incompletas mantidas conservadoramente. Esse histórico está em parallel_resume_transition.json; não é classificado como falha de integridade. Erros novos de HTTP/aquisição registrados pelo contador: 0. O .part paralelo é pré-alocado: seu tamanho não indica bytes transferidos. A publicação como original ocorre somente após todos os intervalos e MD5 conferirem.

Antes da aquisição foram conferidos cerca de 28,47 GB livres e reservados logicamente 14 GB para originais, temporários, derivados futuros e margem de disco. Espaço livre final observado: 20.31 GB. Não foi criado arquivo fictício de reserva.

## Revisão pendente e cobertura

Foram criados **13 candidatos centrais**, um por série alvo: seis agachamentos, quatro roscas e três polichinelos. As prévias WebM/VP8 contêm frames reais, preservam o índice absoluto e têm amostras temporais e folhas de fronteira/contexto. Todos permanecem pending_human, sem contagem de repetições de série atribuída aos recortes. A identidade de frame CSV/vídeo é hipótese de inspeção, não uma correção global validada.

A revisão deve confirmar classe, execução ao longo do clipe, enquadramento e possíveis pausas/transições. Geometria central, tamanho do arquivo ou rótulo oficial não garantem boa imagem. Se houver problema, usar as folhas de contexto e registrar dúvida/reprovação; não corrigir um offset automaticamente.

Na inspeção amostral do assistente dos três polichinelos w13, mãos tocam/ultrapassam a borda superior em fases de braços elevados. As observações estão em stage4_3_1_sampled_framing_notes_v1.json e não são aprovação humana. Essa ressalva pode afetar punhos, ângulos e observabilidade do movimento; não há garantia de resolver o gargalo após as máscaras. A maior diversidade de pessoas é verificada; a melhoria da qualidade das features ainda não foi medida.

[Abrir a nova fila de revisão](../../data/processed/dataset_expansion/stage4_3_1/v1/review.html). É possível preencher decisões e copiar o resumo ou baixar o JSON. Os campos não são salvos automaticamente. Nenhuma seleção no HTML altera os manifestos antes de um registro posterior com proveniência.

## Divisão por participante: somente propostas

A divisão atual foi preservada: treino 0/1/2/5/8, validação 6, teste 7/9. A proposta recomendada acrescenta **3 à validação e 4 ao teste**, sem mover ninguém: treino com cinco pessoas, validação com duas e teste com três. Se os clipes e as poses de w13 forem aprovados, o teste poderá receber polichinelos de outra pessoa e deixar de depender apenas de w20-row027. w12 melhora diversidade em duas classes; a cobertura de polichinelo da validação ainda dependerá de pessoa 6.

Uma alternativa coloca 3 no treino e 4 na validação, mantendo o teste em 7/9. Isso fortalece a validação, mas não resolve diretamente o gargalo atual de polichinelo no teste. Nenhuma alternativa foi ativada, escolhida por desempenho de classificador ou usada para ajustar features/hiperparâmetros. Todas as sessões da mesma pessoa recebem o mesmo grupo em cada proposta; janelas vizinhas não são observações independentes.

Mais frames da mesma pessoa não substituem diversidade de pessoas. Equilíbrio de classes significa conferir também a distribuição por pessoa/grupo e a qualidade dos exemplos, não duplicar janelas para igualar contagens. Os novos candidatos não mudam os 69 segmentos ou as 236 janelas completas atuais antes de aprovação e processamento.

## Verificações e próximo passo

Pytest: **288 testes passaram**, exit code 0; pip check: No broken requirements found., exit code 0. Foram conferidos 1999 arquivos históricos, preservados integralmente. Logs, hashes e inventários estão na pasta desta execução e em data/raw/mmfit_acquisition/stage4_3_1/.

Próximo passo: revisar os 13 candidatos, registrar novas aprovações versionadas e decidir explicitamente a inclusão dos participantes nos grupos. Depois aplicar o mesmo MediaPipe, máscaras e nove features XY apenas aos intervalos aprovados. As janelas de pausa/instabilidade atuais continuam uma oportunidade de refinamento com custo de download zero. Ainda não existe garantia de novos exemplos elegíveis de polichinelo: a aquisição é real, mas sua qualidade e sincronização dependem da revisão e da extração futura.

A pasta não é um repositório Git; a verificação inicial de status/remotos não permitiu consultar uma main remota.
