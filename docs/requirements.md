# Requisitos do AI Fitness Coach

## Contexto e estado

Projeto acadêmico local, com prazo de 1 a 3 semanas. Python **3.14** foi adotado após a inspeção do ambiente e a decisão do responsável pelo projeto. MM-Fit é o dataset adotado; há 21 CSVs e o vídeo w16 locais, com inspeção documentada em [dataset.md](dataset.md). O reconhecimento por modelo ainda não foi implementado.

Os requisitos abaixo descrevem o sistema a desenvolver. Sua documentação não significa que as funcionalidades já estão implementadas.

## Requisitos funcionais do MVP

| ID | Requisito | Critério de aceitação planejado |
| --- | --- | --- |
| RF01 | Receber um arquivo de vídeo local para análise. | Um arquivo válido inicia a análise; entrada inválida produz mensagem compreensível. Os formatos aceitos serão definidos na implementação. |
| RF02 | Extrair poses corporais dos frames relevantes. | Os pontos extraídos mantêm associação temporal; ausência de pose é sinalizada e não tratada como dado válido. |
| RF03 | Transformar poses em características para classificação. | Treinamento e inferência usam a mesma definição e ordem de características. |
| RF04 | Reconhecer agachamento, rosca bíceps e polichinelo. | A classificação é avaliada nas três classes usando dados de teste separados do treinamento. |
| RF05 | Apresentar o exercício reconhecido e limitações da análise. | A saída informa a classe ou a impossibilidade de análise quando faltarem dados válidos. |
| RF06 | Preparar os dados e treinar o classificador em um fluxo separado. | A inferência carrega artefatos existentes sem treinar novamente a cada vídeo. |

## Requisitos não funcionais

| ID | Requisito |
| --- | --- |
| RNF01 | Executar localmente em Python 3.14, inicialmente em CPU, sem exigir CUDA ou GPU. |
| RNF02 | Separar interface, IA e resposta, mantendo código independente da interface sempre que possível. |
| RNF03 | Manter vídeos, datasets, modelos e ambientes virtuais fora do versionamento. |
| RNF04 | Processar os vídeos localmente, sem envio automático a serviços externos. |
| RNF05 | Documentar comandos, dependências e procedimentos. Adicionar dependências de ML somente quando necessárias e validar sua compatibilidade. |
| RNF06 | Separar treino, validação e teste por participante ou sessão, conforme os metadados permitirem, evitando frames do mesmo vídeo em grupos distintos. Ajustar transformações aprendidas somente no treino. |
| RNF07 | Relatar métricas por classe, matriz de confusão, divisão dos dados e limitações, sem inventar resultados ou prometer acurácia antes da avaliação. |
| RNF08 | Tratar entradas inválidas e falhas de extração de pose com mensagens claras. |
| RNF09 | Medir tempo de processamento no hardware disponível durante a implementação; não exigir processamento em tempo real no MVP. |
| RNF10 | Manter testes automatizados proporcionais às funcionalidades implementadas. Atualmente, validar a versão do ambiente e a inspeção local de dados/vídeo com arquivos sintéticos pequenos. |

## Escopo proposto do MVP

- Análise local de vídeos com uma pessoa e um exercício por trecho, em condições controladas de enquadramento e iluminação.
- Reconhecimento das três classes iniciais e apresentação do resultado.
- Pipeline de pose, características e classificador simples, com treinamento separado da execução de análise.
- Uso planejado do MM-Fit, condicionado à verificação de acesso, licença, modalidades disponíveis e correspondência dos rótulos às três classes.
- Avaliação acadêmica com dados separados e registro das limitações. Metas numéricas serão definidas após conhecer os dados e estabelecer uma linha de base.

Não se assume que o MM-Fit forneça exatamente o tipo de vídeo, os rótulos ou as poses necessários. Essa verificação é uma tarefa posterior e pode exigir revisão do plano de dados.

## Funcionalidades futuras, fora do MVP inicial

- Contagem de repetições, com regras específicas por exercício.
- Reconhecimento de mais exercícios e de transições entre eles.
- Captura por webcam e processamento em tempo real.
- Relatórios exportáveis e histórico de sessões.
- Avaliação de execução e feedback técnico, sujeitos a validação própria.
- Reconhecimento de atividades fora das três classes e suporte a cenários menos controlados.

O sistema tem finalidade acadêmica e não oferece diagnóstico ou prescrição de exercícios.

## Entrega da Etapa 1

Somente diretórios, README, documentação de requisitos e arquitetura, `.gitignore`, `requirements.txt` com `pytest` e teste de versão do Python. Não inclui dataset, interface, processamento de vídeo, treinamento, modelos, resultados ou configuração de GPU.

## Entrega da Etapa 2

Exploração das fontes oficiais em [dataset.md](dataset.md), ferramenta de inspeção local de diretórios/CSVs/arrays NPY e testes com arquivos sintéticos pequenos. NumPy foi adicionado para a leitura de NPY. Não há download do dataset, transformação em exemplos, treinamento, classificação, MediaPipe ou interface. A correspondência das três classes foi confirmada no código dos autores; a existência e a qualidade de registros locais ainda dependem da obtenção e inspeção dos arquivos reais.

## Entrega da Etapa 2.3

Após obter os CSVs na Etapa 2.2, somente w16 foi baixado com autorização e validado por tamanho/MD5. OpenCV foi adicionado para metadados, decodificação e prévias; a suíte tem 44 testes aprovados. Há exemplos internos visuais das três classes, mas as discrepâncias de fronteira exigem calibração/revisão antes de formar exemplos de treinamento. Os originais foram preservados. Não há MediaPipe, modelo, interface ou contagem automática de repetições.

## Entrega da Etapa 2.4

Materiais estáticos de revisão das dez séries, manifesto com nove candidatos parciais e validação das decisões. Há 71 testes aprovados, sem novas dependências ou downloads. Após revisão explícita do usuário, o manifesto v2 contém três interiores aprovados e sete pendentes, com ressalva de mãos momentaneamente fora do enquadramento no polichinelo. Nenhum trecho foi automaticamente aprovado e nenhuma contagem de série foi herdada por uma janela parcial. A extração futura de poses deverá consultar somente seleções humanamente aprovadas.
