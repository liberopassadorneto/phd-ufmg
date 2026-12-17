# Telegram Extraction Bot (`bot`)

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![Telegram](https://img.shields.io/badge/python--telegram--bot-22.8+-26A5E4?logo=telegram&logoColor=white)
![uv](https://img.shields.io/badge/uv-Package%20Manager-DE5FE9?logo=uv&logoColor=white)
![Status](https://img.shields.io/badge/Status-Funcional%20(Em%20Evolu%C3%A7%C3%A3o)-d97706)

Bot do Telegram para controle remoto da pipeline [`yt-scraper`](../yt-scraper/README.md): inicia a extração em segundo plano no servidor e solicita a sua parada segura, com comandos restritos a um único `chat_id` autorizado.

O bot roda na mesma máquina que o `yt-scraper` e utiliza o `config.conf` daquele projeto. Ele apenas dispara e interrompe a extração: os alertas de bloqueio e os relatórios recebidos no Telegram são enviados diretamente pelo `manager.py`. Sua arquitetura atual ainda possui características de protótipo operacional: o caminho do projeto é fixo no código e não há comando para consultar o andamento da execução.

## Funcionalidades e Módulos

| Item | Descrição |
| :--- | :--- |
| `/start` | Verifica com `pgrep` se já existe um `src/manager.py` em execução. Se não houver, inicia o manager com `nohup` e responde com o nome do log gerado (`extracao_<data>_<hora>.log`, na pasta do `yt-scraper`). |
| `/stop` | Cria o arquivo-sinal `STOP_EXTRACTION` na pasta do `yt-scraper`. Cada *worker* termina o vídeo atual (download, S3 e PostgreSQL) e encerra; *workers* em espera por bloqueio encerram em até ~10 s. |
| `bot.py` | Código do bot: leitura da configuração, autorização por `chat_id`, comandos e conexão com o Telegram forçada em IPv4. Erros de rede são registrados no log sem derrubar o bot. |
| `../yt-scraper/config.conf` | Arquivo INI lido pelo bot. São usados apenas `bot_token` e `chat_id`, da seção `[TELEGRAM]`. |

Mensagens de qualquer outro chat são ignoradas sem resposta. Se `chat_id` estiver vazio, nenhum comando é aceito. Em grupos, todos os membros podem usar os comandos.

## Como Executar

### Pré-requisitos
- Python 3.12+ e gerenciador de pacotes `uv`
- Linux com `pgrep` e `nohup` disponíveis
- `yt-scraper` configurado e funcional na mesma máquina (ver [README](../yt-scraper/README.md))
- Token de um bot criado no [@BotFather](https://t.me/BotFather)
- `chat_id` da conversa autorizada a controlar a extração

### Passos gerais

```bash
# 1. Entrar na pasta do bot (a partir da raiz do repositório)
cd gabriel/bot

# 2. Instalar dependências com uv
uv sync

# 3. Ajustar em bot.py o caminho absoluto do yt-scraper no servidor
#    PROJECT_DIR = "/caminho/para/phd-ufmg/gabriel/yt-scraper"

# 4. Preencher a seção [TELEGRAM] em ../yt-scraper/config.conf
#    [TELEGRAM]
#    bot_token = seu_token
#    chat_id = seu_chat_id

# 5. Executar o bot em primeiro plano
uv run bot.py

# ou em segundo plano
nohup uv run bot.py > bot_output.log 2>&1 &
```

### Como obter o `chat_id`

Com o bot parado, envie uma mensagem para ele no Telegram e consulte a API. O valor está em `message.chat.id` (em grupos, é um número negativo):

```bash
read -rs TOKEN    # cole o token e pressione Enter
curl -s "https://api.telegram.org/bot${TOKEN}/getUpdates" | python3 -m json.tool
```

### Verificar e encerrar

```bash
# Verificar se o bot e a extração estão rodando
pgrep -af bot.py
pgrep -af src/manager.py

# Encerrar o bot, usando os PIDs exibidos acima
kill <PID>
```

Encerrar o bot não solicita a parada da extração. Para interrompê-la, envie `/stop` antes de encerrar o bot.

## Segurança

- Não versione `config.conf` nem arquivos `.log`: o primeiro contém credenciais, e os logs do bot podem registrar o token nas URLs da API do Telegram.
- Se o token for exposto, gere outro com `/revoke` no @BotFather, atualize o `config.conf` e reinicie o bot.
