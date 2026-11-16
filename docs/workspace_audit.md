# Diagnóstico inicial — 16/11/2026

Auditoria realizada antes de alterar arquivos. A pasta não era um repositório Git:
`git status --short --branch` e `git remote -v` retornaram “not a git repository”.
Não existiam branch, arquivos rastreados, histórico ou remoto; não havia `origin/main`
para buscar/comparar. A main remota **não foi verificada**. Preparação local inclui
inicialização em `main`, sem commit, staging, remoto ou publicação automática.

## Fontes e estado real

Fonte principal: **AI Fitness Coach — Arquitetura do sistema e divisão de tickets**,
v1.0, 16/11/2026, 6 páginas, arquivo fornecido por Rafael
`AI_Fitness_Coach_Arquitetura_e_Tickets_Equipe_v1.pdf`.
SHA-256: `06505064b4a997ec7301698b6e60eff77822297d38431792a606b1034d4b691f`.
O PDF foi lido no local informado; não foi copiado automaticamente para o repositório.
O pedido de preparação complementa essa fonte. Relatórios técnicos existentes são
evidência do estado implementado, sem sobrescrever registros anteriores.

| Área | Implementado/encontrado | Ainda pendente |
| --- | --- | --- |
| Dados | Inspeção, aquisição auditável, seleção, revisão e preparação supervisionada; planejamento de ampliação em `targeted_expansion.py`. | Concluir Etapa 4.3.1, revisar elegibilidade e congelar divisão (RA-01). |
| Poses | MediaPipe Tasks, extração, qualidade, máscaras e prévias. | Integração online e revisões humanas pendentes. |
| Features | 9 atributos XY/frame, 36 agregados/janela, ausências e metadados separados. | Esquema final compartilhado com inferência. |
| Modelos/contagem | Diretórios reservados. Modelo `.task` local é estimador de pose externo. | Random Forest, inferência de exercício e contadores (RA-02 a RA-04). |
| Reporting | Relatórios de processamento e mídia de revisão. | Relatório final do produto e pipeline real (RA-05/06). |
| Frontend | Apenas `app/.gitkeep` na entrada. | EM-01 a EM-05; será acrescentada somente entrada provisória executável. |

A Etapa 4.3 processou 69 segmentos, 8 participantes, 8.302 frames e 276 janelas.
Após a [revisão humana parcial](reports/stage4_3_overlay_human_review_v1.md), há
236 candidatas completas, mais 10 candidatas com NaN, e 30 incertas separadas.
52 overlays novos continuam sem aprovação individual. A execução anterior com 244
completas/22 incertas é histórica e permanece preservada. O teste de polichinelo tem
somente quatro candidatas completas, todas de um trecho com ressalva. Não há métricas
de classificação. O resultado final da ampliação 4.3.1 não foi localizado; não se
considera concluída pela existência do módulo de planejamento.

## Ambiente e acesso

- Windows, PowerShell; `.venv` existente: Python **3.14.7**.
- Requisitos existentes: pytest, numpy, OpenCV contrib 5.0.0.93, MediaPipe 1.2.3,
  Matplotlib 3.11.2. Instalados: pytest 9.2.0 e numpy 2.5.4.
- `pip check` inicial: sem dependências quebradas. Streamlit não estava instalado.
- Suíte inicial: **235 testes passaram em 7,66 s** com `--basetemp` local novo.
  A execução com temporário padrão falhou por permissão em `pytest-of-rafae`, antes
  dos testes afetados; o código existente não foi alterado para contornar o ambiente.
- GitHub CLI 2.97.0 instalado. `gh auth status` informou token inválido. Não há URL
  oficial nem conta de Emersom confirmada. Não foram criadas labels/Issues remotas.
- O sandbox exige exceção `safe.directory` limitada ao comando para inspecionar Git
  como outro usuário. Nenhuma configuração global de confiança foi alterada.

## Preservação, volume e segurança

Antes das alterações, foram registrados tamanho e SHA-256 de **2.084 arquivos**,
**10.181.186.298 bytes**, excluindo ambientes virtuais e caches. O inventário completo
fica apenas em armazenamento temporário local; a verificação final registra o resumo.
Nada foi movido, renomeado ou apagado. Dados brutos, derivados, modelos, manifestos e
relatórios históricos serão comparados novamente pelos hashes.

Oito MP4 originais têm aproximadamente 396 a 1.823 MiB cada. Há dois NPY de cerca de
22/32 MiB, arquivos comprimidos, NPZ, JSONL, imagens e vídeos derivados. O modelo de
pose externo tem cerca de 9 MiB. Esses arquivos ficam locais, fora do Git; os pequenos
manifestos de `docs/manifests/`, relatórios de `docs/reports/` e recibo de
`docs/models/` permanecem candidatos ao versionamento. Relatórios que apontam para
`data/` terão links locais indisponíveis em um clone sem os dados — isso é esperado.

A busca inicial no código/documentação publicáveis não encontrou credenciais ou
caminhos pessoais absolutos. Isso é uma verificação por padrões, não garantia contra
todo segredo possível. Não havia arquivos rastreados nem histórico a sanear. A revisão
final usa a lista efetiva de candidatos do Git e bloqueia binários grandes/segredos.

## Observação durante a execução

O workspace continuou recebendo alterações de outra execução após o inventário inicial.
Foram observadas mudanças em `scripts/expand_dataset.py` e
`scripts/prepare_review_round2.py`, novos módulos/testes de ampliação e aquisição
em andamento em `data/raw/`. Esses arquivos foram preservados; esta preparação não
executou aquisição nem alterou esses scripts. A comparação de hashes distingue essas
mudanças das três modificações feitas nesta tarefa. Os arquivos científicos protegidos
presentes no inventário inicial permaneceram com os mesmos hashes. O inventário inicial
não é uma trava contra gravações simultâneas; revise a ampliação antes do primeiro commit.
