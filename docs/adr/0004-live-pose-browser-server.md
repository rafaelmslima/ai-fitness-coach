# ADR 0004 — Divisão do processamento de pose ao vivo

**Estado:** proposta para revisão na RA-13. A classificação ao vivo depende das evidências da EN-01 e do ensaio incremental.

## Contexto

O MVP analisa MP4 no servidor. A modalidade ao vivo precisa preservar as 36 colunas, o Random Forest congelado, a política de qualidade e a privacidade da captura. O [protocolo live-pose/1](../live_pose_protocol_v1.md) fixa o formato de amostras e os limites iniciais do diagnóstico.

## Decisão

- **Navegador** gerencia permissão, captura, orientação, relógio, Pose Landmarker Web e prévia. Envia apenas landmarks e metadados mínimos quando um transporte for definido. Mede o suporte real dos campos, a cadência e o custo no dispositivo.
- **Servidor Python** mantém o cálculo canônico das máscaras, da geometria, da âncora do tronco e das janelas. O RF e o contador v2 permanecem no servidor. A RA-14 poderá experimentar a execução em sombra e a equivalência incremental antes de liberar resultados.
- **Privacidade** trata landmarks como dados sensíveis da sessão mesmo sem vídeo. Usa estado transitório com retenção limitada e evita registrar landmarks, imagens ou identificadores pessoais em logs. Exportações de bancada ficam locais, limitadas aos clipes autorizados. A captura deve ser encerrada e liberada quando o usuário parar ou a fonte se tornar indisponível.
- **Evolução** mantém o upload do MVP disponível se o navegador ficar abaixo dos requisitos de observabilidade ou de cadência. Extrair pose de vídeo contínuo no servidor teria outro custo de rede e privacidade e exigiria decisão e consentimento próprios. Alterar máscaras, adaptar FPS ou executar geometria no navegador exigiria evidência de equivalência ou nova validação. Nenhuma dessas alternativas faz parte desta entrega.

## Consequências

A divisão evita duas implementações concorrentes das features. O risco passa a ser a equivalência das entradas e da sequência temporal. O SDK Web pode omitir scores necessários ou ter timing e rastreamento diferentes. O filtro offline usa estatísticas de todo o bloco. O [ensaio de viabilidade](../live_pose_parity.md) mede esses fatores separadamente. O resultado do RF continua restrito às três classes e não avalia técnica biomecânica.
