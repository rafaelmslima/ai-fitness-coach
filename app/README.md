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
real também exige as dependências de `requirements.txt` e o modelo que será
documentado em RA-06.

## Verificar o upload local

Abra o endereço local indicado pelo Streamlit. Selecione um MP4 de cerca de
30 segundos com uma pessoa e um exercício. Confira se o player aparece e reproduz
o vídeo. Remova ou troque o arquivo e confira se a prévia acompanha a seleção.

O teto provisório do frontend é de 50 MiB por arquivo (52.428.800 bytes). Tente
selecionar um arquivo vazio, com outra extensão ou acima do teto e confirme que
o app não o exibe no player. Os 30 segundos são uma recomendação. O limite
definitivo de tamanho e duração será alinhado com Rafael em EM-02/RA-05.

A prévia usa o arquivo em memória no Streamlit local. A checagem de extensão e
tamanho é superficial. A validação técnica fica para o backend.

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
O app chama a fachada pública `src.pipeline.analyze_video`. Na versão atual da
fachada, a resposta esperada é `BACKEND_NOT_READY`, exibida como erro na tela.
O resultado é limpo ao trocar o modo ou o vídeo. Para repetir uma tentativa
com o mesmo vídeo, remova o arquivo e selecione-o novamente.

Quando RA-05 e RA-06 estiverem disponíveis, instale ambos os arquivos de
requirements no ambiente combinado, siga as instruções de RA-06 para obter
o modelo e rode `python -m pip check`. Verifique com Rafael um MP4 autorizado
com resultado conhecido, um MP4 inválido e uma entrada de baixa qualidade.
