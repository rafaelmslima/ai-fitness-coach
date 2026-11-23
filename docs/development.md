# Desenvolvimento — Python 3.14

Para a arquitetura v2, consulte frontend/README.md, docs/api_contract.md e
docs/compatibility.md. Os comandos Streamlit abaixo continuam como histórico/protótipo;
não são a nova aplicação React. Não modificar o ambiente científico durante treino.

Execute na raiz do repositório. Use Python **3.14**; o backend existente foi validado
em 3.14.7. Não recrie nem atualize automaticamente o `.venv` científico existente.
Os dados locais não acompanham o clone. Contrato e mock não exigem dados nem modelo.

## Obter o repositório

Rafael ainda precisa fornecer a URL oficial e conceder acesso a Emersom.

```powershell
$repoUrl = Read-Host 'URL oficial informada por Rafael'
git clone $repoUrl ai-fitness-coach
Set-Location ai-fitness-coach
git status --short --branch
git remote -v
git fetch origin main
git log --oneline --left-right HEAD...origin/main
git rev-list --left-right --count HEAD...origin/main
py -3.14 --version
```

Confira a main antes de iniciar um ticket; siga [team_workflow.md](team_workflow.md)
se houver divergência/alterações locais. Nunca descarte trabalho para atualizar a base.

## Emersom — somente frontend e contrato

Em um clone novo, se `.venv` ainda não existir:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-frontend.txt
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

O comando pedido `streamlit run app/main.py` funciona após ativar o ambiente:

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app/main.py
```

Se a política de ativação bloquear, use o comando com `python.exe -m streamlit`.
**A tela atual é apenas uma entrada provisória** com avisos de desenvolvimento;
layout, upload, processamento e resultados ficam para EM-01 a EM-05. Comece pelos
[tickets](tasks/README.md) e pelo [contrato](integration_contract.md). Nenhum modelo
treinado, MediaPipe ou scikit-learn é necessário para desenvolver com o mock.

Streamlit 1.67.0 está fixado no arquivo frontend; pytest 9.2.0 permite testar o contrato.
Fontes de compatibilidade/execução consultadas em 16/11/2026:
[distribuição oficial no PyPI](https://pypi.org/project/streamlit/1.67.0/) e
[execução pela CLI oficial](https://docs.streamlit.io/get-started/installation/command-line).
A instalação real em Python 3.14 e a entrada provisória foram verificadas nesta entrega.

```powershell
New-Item -ItemType Directory -Force .local | Out-Null
$testDir = '.local/pytest-' + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe -m pytest -q tests/test_integration_contract.py tests/test_repository_preparation.py -p no:cacheprovider --basetemp $testDir
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/publish_issues.py
```

Nesta máquina o frontend foi instalado separadamente em `.venv-frontend`, preservando
`.venv`. Para reutilizar essa instalação local:

```powershell
.\.venv-frontend\Scripts\python.exe -m streamlit run app/main.py
```

## Rafael — backend científico

No ambiente de backend existente, ou em `.venv` novo criado com Python 3.14:

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
New-Item -ItemType Directory -Force .local | Out-Null
$testDir = '.local/pytest-' + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testDir
.\.venv\Scripts\python.exe -m pip check
```

Use sempre destino novo de `--basetemp`: pytest limpa o diretório indicado. Nunca
aponte para dados ou resultados existentes. A pasta `.local` é ignorada. A opção
contorna a permissão negada observada no temporário padrão do Windows. Não é mudança
do código científico. Em ambiente normal pode usar `python -m pytest -q`.

`requirements.txt` preserva as dependências científicas existentes; numpy e pytest
ainda são não fixados. As versões efetivamente verificadas estão na auditoria e no
relatório de entrega. Isso não é um lock completo para todos os sistemas. Mantenha
somente a distribuição `opencv-contrib-python`; não instale `opencv-python` junto.
Novas dependências de treino serão decididas em RA-02, com revisão conjunta.

Não execute scripts de aquisição, processamento ou treinamento como parte do setup
frontend. Os comandos científicos e a proveniência dos dados/modelo de pose ficam em
[training_data.md](training_data.md), [supervised_preparation.md](supervised_preparation.md)
e [pose_extraction.md](pose_extraction.md). Os links para `data/` dependem dos dados
locais e podem não abrir num clone limpo.

## Integração futura

EM-04 requer instalação de ambos os arquivos de requirements em um ambiente acordado
e validado com `pip check`, além do artefato de RA-02/06. Nesta preparação foram
validados ambientes separados; não se declara que o pipeline real já funciona.
Treinamento, inferência real e interface de produto continuam pendentes.
