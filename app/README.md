# Frontend Streamlit

## Executar localmente

Na raiz do repositório, use Python 3.14. Crie o ambiente virtual se ele ainda não
existir e instale os requisitos de frontend.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-frontend.txt
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

Com o ambiente ativado, também é possível executar `streamlit run app/main.py`.
A tela e a demonstração funcionam com os requisitos de frontend. A análise
real também exige as dependências de `requirements.txt`, os artefatos em
`models/stage5_1/rf_v1/` e o Pose Landmarker oficial já obtido pelo projeto.
No ambiente local integrado esses componentes já estão disponíveis.

## Verificar o upload local

Abra o endereço local indicado pelo Streamlit. Selecione um MP4 de cerca de
30 segundos com uma pessoa e um exercício. Confira se o player aparece e reproduz
o vídeo. Remova ou troque o arquivo e confira se a prévia acompanha a seleção.

O teto provisório do frontend é de 50 MiB por arquivo (52.428.800 bytes). Tente
selecionar um arquivo vazio, com outra extensão ou acima do teto e confirme que
o app não o exibe no player. Os 30 segundos são uma recomendação. O limite
definitivo de tamanho e duração será alinhado com Rafael em EM-02/RA-05.

A prévia mantém MP4/H.264 quando disponível. Arquivos com outros codecs, como
os MP4V produzidos pelo OpenCV, recebem uma cópia WebM/VP8 para reprodução no
navegador, usando o conversor já existente e sem instalar dependências adicionais.
Essa cópia não contém áudio e fica em cache (até três uploads) para evitar
conversão a cada interação. Os temporários são removidos após a conversão.
O MP4 original é preservado e continua sendo o único arquivo enviado à análise.
Se a prévia falhar, a tela informa o problema sem bloquear a análise do original.

## Verificar a demonstração

Ative **Usar demonstração**, selecione um MP4, escolha um cenário e clique em **Analisar**. O aviso
**DEMONSTRAÇÃO** identifica os resultados fixos. A chamada síncrona recebe
um caminho temporário, removido ao terminar, inclusive em erro.

- **Sucesso** exibe Agachamento e 5 repetições.
- **Vídeo inválido** exibe a mensagem de erro sem exercício nem contagem.
- **Baixa qualidade** exibe Polichinelo, repetições indisponíveis e um aviso de
  enquadramento.

Troque o cenário ou o vídeo para apagar o resultado anterior e liberar o
botão para outra demonstração. Remova o vídeo para desabilitar o botão.

## Verificar a integração da análise

Com **Usar demonstração** desmarcado, selecione um MP4 e clique em **Analisar**.
O app chama a fachada pública `src.pipeline.analyze_video`, conectada localmente
ao motor de classificação e ao contador v2. Uma única extração de poses alimenta
os dois motores. A demonstração continua separada e não substitui uma falha real.
O resultado é limpo ao trocar o modo ou o vídeo. Para repetir uma tentativa
com o mesmo vídeo, remova o arquivo e selecione-o novamente.

Nesta versão, use MP4 com **30 FPS constantes**: vídeos com outra cadência são
recusados explicitamente para preservar a representação usada no treinamento.
O modelo reconhece somente agachamento, rosca bíceps e polichinelo. Use uma
pessoa e um exercício por vídeo, com o corpo visível durante ciclos completos.

A contagem v2 é preliminar e pode divergir da contagem humana. Quando a qualidade
não permitir contar, a classificação pode aparecer com repetições indisponíveis.
A confiança também aparece como indisponível: não há confiança calibrada para
exibir. Nenhum desses resultados certifica a técnica do movimento.

Para iniciar o servidor apenas neste computador, sem abrir o navegador:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app/main.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
```

Abra `http://127.0.0.1:8501`. A integração é síncrona e local, sem uma API FastAPI.
Para verificar o ambiente, rode `python -m pip check` e
`python -m pytest tests/test_streamlit_flow.py tests/test_real_analysis.py`.
