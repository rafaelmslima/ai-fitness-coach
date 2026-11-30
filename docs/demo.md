# Demonstração no notebook e nos celulares

Uma porta só: a API FastAPI serve o app (React) em `/` e a análise em `/api/v1`.
O notebook faz toda a análise; o celular só grava, envia e mostra o resultado.

## Antes do dia (uma vez, com internet)

```powershell
py -3.14 -m venv .venv-api
.\.venv-api\Scripts\python.exe -m pip install -r requirements.txt -r requirements-api-dev.txt
```

Instale também o Node 22 ou mais novo. Os modelos do Random Forest e do MediaPipe
já vêm no repositório (`models/`); nada baixa na hora da apresentação.

## Passo a passo no dia

1. Conecte o notebook ao Wi-Fi (ou ao hotspot, veja o plano B) e feche outras análises.
2. Na raiz do projeto:

   ```powershell
   .\.venv-api\Scripts\python.exe scripts\run_demo.py
   ```

   O script detecta o IP do notebook na rede, gera o frontend se `frontend/dist`
   estiver ausente ou desatualizado (precisa do Node na primeira vez), sobe a API em
   modo real na porta 8000 e mostra o endereço e um QR code.
3. Confira a linha `Motor de análise: pronto (engine_available: true)`. Se aparecer
   `engine_available: false`, o motor não carregou (dependências ou modelos); o envio
   de vídeo vai responder erro até isso ser corrigido.
4. No celular, na mesma rede, aponte a câmera para o QR code ou digite o endereço
   mostrado (algo como `http://192.168.0.10:8000/`).
5. Escolha um vídeo da galeria (MP4 do Android ou MOV do iPhone), toque em
   **Analisar vídeo** e aguarde.
6. `Ctrl+C` no terminal encerra o servidor.

Opções: `--host IP` força o IP (útil com várias placas de rede), `--port` troca a
porta, `--rebuild` força novo build do frontend e `--no-build` usa o `dist` atual.

## Firewall do Windows

Na primeira execução o Windows pergunta se o Python pode se comunicar nas redes.
Marque **Redes privadas** e permita. Sem isso o celular não alcança o notebook. Se a
pergunta já foi negada: Windows Security, Firewall, "Permitir um aplicativo", e
marque Python em redes privadas. Defina a rede do Wi-Fi como "Privada" se estiver como "Pública".

## Mesma rede e plano B

O notebook e os celulares precisam estar **na mesma rede**. Algumas redes de faculdade
isolam os aparelhos entre si (o celular conecta, mas não abre o endereço). Nesse caso:

- ligue o **hotspot de um celular**, conecte o notebook e o outro celular a ele e rode
  `run_demo.py` de novo (o IP muda), ou
- use o **hotspot móvel do próprio Windows** (Configurações, Rede e Internet, Hotspot móvel)
  e conecte os celulares ao Wi-Fi do notebook.

Se o script escolher o IP errado, passe `--host` com o IP da rede certa (`ipconfig`).

## Tempos esperados

Medidos neste notebook, sem GPU, pelo HTTP: vídeos de 4 a 8 s levam de 4 a 10 s (w12:
4,7 s; vídeos de celular de 7 s: 7 a 10 s). Vídeos de 20 a 30 s levam proporcionalmente
mais, em torno de 30 a 60 s. A tela mostra "Analisando seus movimentos…" com uma
estimativa. Só uma análise roda por vez; um segundo envio simultâneo recebe "Estamos
analisando outro vídeo".

## O que gravar

Corpo inteiro no quadro, de frente ou de lado (na rosca, de lado), começar e terminar
parado, um exercício e uma pessoa, de 5 a 20 s, boa luz e celular apoiado.
O iPhone pode enviar `.mov` (HEVC); em alguns navegadores a prévia não aparece, mas a
análise funciona normalmente.

## Modo de desenvolvimento

Continua valendo: `npm run dev` em `frontend/` (porta 5173) e a API em 8000
(`python -m src.api.main`). O app servido pela API usa `/api/v1` relativo e não precisa de CORS.

## Câmera ao vivo no celular (https)

O navegador do celular só libera a câmera em endereço seguro (`https://`). Por `http://IP:8000`
a página de treino ao vivo (`/#/ao-vivo`) não abre a câmera. Use uma das opções:

### Opção 1: `--https` (mesma rede, certificado próprio)

```powershell
.\.venv-api\Scripts\python.exe scripts\run_demo.py --https
```

O script gera um certificado autoassinado em `.local/certs/` (válido para o IP do notebook,
`127.0.0.1` e `localhost`; reaproveitado nas próximas vezes e refeito se o IP mudar) e mostra o
QR code de `https://IP:8000/#/ao-vivo`. Precisa do `openssl`, que já vem com o Git for Windows.
Sem o `--host`, o servidor responde só no IP da rede (não em `localhost`); para testar no próprio
notebook abra o endereço com o IP mostrado.

Como o certificado é próprio, o celular mostra um aviso na primeira vez:

- **Android (Chrome):** "Sua conexão não é particular" → **Avançado** → **Ir para IP (não seguro)**.
- **iPhone (Safari):** "Esta conexão não é particular" → **Mostrar detalhes** → **visitar este site**
  → confirmar em **Visitar site**.

Depois do aviso a câmera pode ser liberada normalmente. Vale o mesmo Firewall (redes privadas) e a
mesma rede da seção anterior; a porta é a mesma (8000, ou a de `--port`).

### Opção 2: `--tunnel` (qualquer rede, sem aviso de certificado)

Usa o túnel gratuito da Cloudflare (precisa de internet no notebook e no celular). Instalação única:

```powershell
winget install --id Cloudflare.cloudflared
```

Abra um novo terminal e rode `scripts\run_demo.py --tunnel`. O script sobe o app só em
`127.0.0.1`, abre o túnel e imprime o endereço `https://...trycloudflare.com/#/ao-vivo` e o QR.
O endereço muda a cada execução e é público enquanto o programa estiver aberto: encerre com
Ctrl+C depois da demonstração. Se o `cloudflared` não estiver instalado, o script mostra o comando
acima e sai sem subir nada (o executável também pode ficar em `.local/tools/`).
