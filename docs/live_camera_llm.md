# Câmera ao vivo com LLM local

O módulo `src/live_camera_llm/` é independente do upload, da API REST e do pipeline existente. Ele não envia frames brutos nem vídeos para um serviço externo.

## Execução

OpenAI:

```bash
export OPENAI_API_KEY=YOUR_OPENAI_API_KEY
python scripts/live_camera_llm.py --provider openai --model gpt-4.1-mini
```

API local compatível:

```bash
python scripts/live_camera_llm.py --provider compatible \
  --base-url http://127.0.0.1:11434/v1 --model llama3.2:3b
```

Pressione `Esc` para encerrar.

A configuração local pode ser mantida em `.env`, que é ignorado pelo Git:

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=YOUR_OPENAI_API_KEY
LLM_MODEL=gpt-4.1-mini
CAMERA_INDEX=0
```

O script carrega `.env` automaticamente com a biblioteca padrão do Python. Variáveis já definidas no ambiente têm precedência sobre o arquivo. O segredo não é salvo em código, exemplos ou documentação.

### Segurança da chave

A chave fornecida deve ser considerada exposta porque foi enviada em texto no chat. Revogue-a e crie uma nova chave no painel da OpenAI antes do uso externo. Não confirme `.env`, não cole a chave em Issues/PRs/logs e não reutilize chaves em múltiplos ambientes.

Pressione `Esc` para encerrar.

Variáveis opcionais:

- `LLM_PROVIDER`, `openai` ou `compatible`
- `OPENAI_API_KEY`, chave da API OpenAI; deve ser preenchida fora do Git
- `LLM_MODEL`, padrão por provedor: `gpt-4.1-mini` ou `llama3.2:3b`
- `LLM_BASE_URL`, padrão para API compatível: `http://127.0.0.1:11434/v1`
- `LLM_API_KEY`, chave opcional para API compatível
- `CAMERA_INDEX`, padrão `0`

## Funcionamento

O módulo captura 30 frames, executa MediaPipe localmente, reutiliza as 36 features de 1 segundo do motor científico existente e envia somente esse vetor agregado à API compatível com OpenAI configurada. O LLM recebe instruções para retornar uma das três classes conhecidas; JSON inválido, classe desconhecida ou modelo indisponível produz `INCONCLUSIVO`, sem fallback para o pipeline ou para demonstração.

Isso é um protótipo separado. O Random Forest continua responsável pela classificação do produto atual. A classificação por LLM não substitui o motor, não possui métricas calibradas e não deve ser integrada ao contrato `/api/v1` sem avaliação independente.

## Alterações implementadas

- Adicionado cliente HTTP padrão para APIs compatíveis com OpenAI, sem SDK adicional.
- Adicionado `OpenAIClient` com endpoint `https://api.openai.com/v1` e modelo `gpt-4.1-mini` como padrão.
- Adicionado seletor `--provider` para `openai` ou `compatible`.
- Adicionado suporte a `OPENAI_API_KEY`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_PROVIDER` e `CAMERA_INDEX`.
- Adicionado carregamento automático de `.env` ignorado pelo Git, sem dependência de `python-dotenv`.
- Mantida a integração local compatível com Ollama ou outro servidor compatível com `/v1/chat/completions`.
- Mantido o envio limitado a 36 atributos agregados por janela; frames brutos não são enviados ao LLM.
- Adicionado arquivo `.env.example` com placeholders seguros.
