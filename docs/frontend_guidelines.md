# Frontend web — identidade visual e experiência

Responsável: Emersom. `frontend/` é a nova aplicação; `app/` continua sendo o protótipo
Streamlit. A estrutura mínima e os contratos não concluem EM-06 nem implementam telas.

## Identidade visual

Tecnologia esportiva premium: foco no vídeo e na leitura da análise. Fundo #0B0F14,
superfícies #151B23, destaque #BEF264, texto #F8FAFC, secundário #94A3B8.
Erro #F87171 e aviso #FBBF24 sobre fundo escuro; botões com fundo lime devem usar texto
escuro, não branco. Tokens iniciais em `src/styles/tokens.css`. Usar Inter ou Manrope,
com fallback system-ui; fonte local/licenciada antes de depender de rede externa.

Tailwind CSS 4, componentes shadcn/ui gerados como código-fonte, ícones Lucide,
gráficos Recharts e animações Motion (`motion/react`). shadcn/ui não é um pacote
runtime chamado `shadcn/ui`: EM-07 usará a CLI `shadcn@4.23.0` e revisará os arquivos
gerados. Não executar geração sobrescrevendo componentes existentes sem revisão.

## Componentes e estados

Cards, botões primário/secundário, área drag and drop, badges de estado, tooltips,
estados vazios, mensagens de erro, skeletons quando pertinentes e gráficos responsivos
somente se houver dados reais correspondentes. Não usar gráfico decorativo para
inventar evolução temporal, score corporal, velocidade ou acurácia.

Estados de análise: sem arquivo → arquivo válido/prévia → processando → resultado
ou erro. Troca de arquivo limpa resultado anterior. Falha mantém opção clara de tentar
novamente e bloquear múltiplos cliques. Durante a espera, exibir um indicador
indeterminado e uma estimativa aproximada baseada na duração do vídeo.
A falta de contagem aparece como “Não foi possível contar”. Os detalhes técnicos
ficam nos registros da análise.

**DEMONSTRAÇÃO** deve permanecer visível no cabeçalho e no resultado quando a origem
for demo local ou servidor demo. O mock não lê vídeo e seus valores não são medidas.
Nenhuma falha real aciona mock automaticamente. A informação `mode` acompanha o
resultado em `services/api.ts`; EM-10 deve usar esse campo, não deduzir pelo conteúdo.

## Telas a implementar

| Tela | Conteúdo | Tickets |
| --- | --- | --- |
| Inicial | Marca, escopo acadêmico, três exercícios e CTA para análise. Sem estatísticas comerciais fictícias. | EM-08 |
| Análise | Quatro dicas de gravação, seleção por teclado ou arraste, limite de 100 MiB e 30 s, prévia e análise. | EM-09 |
| Resultados | Exercício, repetições, até três dicas para o próximo vídeo e ação de nova análise. Erros mostram um título e a próxima ação. | EM-10 |

O backend valida duração/decodificação novamente; extensão/MIME não provam validade.
Player usa URL de objeto e a libera ao trocar arquivo/desmontar a tela. Não salvar
uploads em localStorage, histórico persistente ou diretórios de treinamento.

## Acessibilidade e responsividade

Fluxo completo por teclado, labels nos controles, foco visível, estados anunciados
com região aria-live apropriada e tooltip sem depender só do mouse. Cor nunca é o
único indicador. Conferir contraste de texto normal (alvo 4,5:1), zoom de 200%,
larguras de celular e desktop e nomes acessíveis dos ícones. Respeitar
prefers-reduced-motion; Motion com transições discretas. Skeleton não substitui
mensagem de erro nem cria impressão de progresso medido.

EM-11 fará teste de usabilidade com colega: escolher vídeo, analisar, entender null/
avisos/erro e realizar nova análise sem orientação verbal. Registrar limitações sem
prometer correção biomecânica, diagnóstico ou segurança médica.

## Organização e limites

`pages/`: telas; `layouts/`: shell; `components/`: peças reutilizáveis; `hooks/`:
ciclo de vida; `services/`: HTTP; `types/`: contrato; `mocks/`: demonstração;
`styles/`: tokens/tema; `assets/` e `public/`: recursos sem dados pessoais.
Nenhum acesso direto a MediaPipe, dados de treino, arquivos joblib ou features internas.
Sem autenticação, pagamentos, banco de dados ou histórico persistente neste escopo.
