# Passo 2: busca no YouTube e coleta de metadados (ytcollector)

Esta pasta contém o `ytcollector`. Ele busca vídeos no YouTube com as queries da
pesquisa, coleta os metadados dos vídeos e dos canais e grava o resultado nas
tabelas do schema `phd_pipeline`.

O código veio do repositório
[luizlpn/YouTube-collector](https://github.com/luizlpn/YouTube-collector), no
commit `3ad4ca5`. É a mesma versão que roda no servidor Greenwich. A pasta é um
projeto `uv` independente, e os comandos deste README rodam a partir dela.

O pacote também traz partes que não pertencem ao passo 2:

- **Pré-filtragem de idioma** (`src/ytcollector/lang_prefilter/`): faz parte da
  triagem do passo 4.
- **Análise temporal** (`src/ytcollector/temporal/`): serve à análise dos dados.
  O filtro de contexto desse módulo também é usado pela exportação para o banco,
  que calcula com ele a coluna `has_query_in_metadata`.

As migrations que a exportação exige já estão em
[`pipeline/migrations/`](../migrations/).

## Requisitos

- [uv](https://docs.astral.sh/uv/)
- Python ≥ 3.12 (o `uv` baixa a versão fixada em `.python-version` se necessário)

## Instalação

```bash
uv sync
```

## Configuração

Copie [configs/exemplo.yaml](configs/exemplo.yaml) para `configs/<seu-arquivo>.yaml`
e ajuste os campos. Cada query é um par `[termo, data de início]`. Chaves
desconhecidas, ou da config da coleta v1, abortam a execução.

### Chaves da YouTube Data API

As chaves não ficam no YAML. Elas são lidas da variável de ambiente cujo nome está
em `youtube_api_keys_env` (default `YOUTUBE_API_KEYS`), que deve conter uma
**lista JSON não vazia de strings**.

A forma mais simples é um arquivo `.env` na raiz do repositório (já ignorado pelo
`.gitignore`):

```dotenv
YOUTUBE_API_KEYS='["AIza...primeira", "AIza...segunda"]'
```

O comando `ytcollector` carrega esse `.env` automaticamente ao iniciar (via
`python-dotenv`). O arquivo é procurado a partir do diretório do pacote
(`src/ytcollector/`) subindo até a raiz, então é encontrado mesmo que o comando
seja executado de outro diretório. Também dá para definir a variável direto no
shell. Se ela já existir no ambiente, **esse valor prevalece sobre o do `.env`**:

```bash
# bash
export YOUTUBE_API_KEYS='["AIza...primeira", "AIza...segunda"]'
```

```powershell
# PowerShell
$env:YOUTUBE_API_KEYS = '["AIza...primeira", "AIza...segunda"]'
```

Se você mudar `youtube_api_keys_env` no YAML, use esse outro nome de variável no
`.env` ou no shell. Se a variável estiver ausente, vazia, não for JSON válido ou
não for uma lista de strings, a execução aborta com erro antes de qualquer
requisição. As chaves são usadas na ordem da lista: quando a quota diária da
chave se esgota, o coletor passa para a próxima. Quando todas se esgotam, ele
espera a virada diária da quota (abaixo), mais 10 minutos de folga, e recomeça
pela primeira. Se todas continuarem esgotadas na primeira hora depois da virada,
ele tenta de novo a cada 20 minutos em vez de esperar o dia seguinte, porque o
Google às vezes atrasa para zerar a quota.

A quota é **por projeto** do Google Cloud, não por chave. Cada projeto tem dois
limites diários, que zeram à meia-noite do horário do Pacífico (4h em Brasília
durante o horário de verão dos EUA, 5h no resto do ano):

| Cota no console | Limite padrão | O que conta |
| --- | --- | --- |
| Search Queries per day | 100 | cada página de `search.list` (até 50 resultados) |
| Queries per day | 10.000 unidades | as demais requisições (vídeos, canais, comentários) |

Na prática, o limite que trava a coleta é o de 100 buscas. Esgotado, a API
responde HTTP 429 `rateLimitExceeded` (e não `quotaExceeded`). O coletor trata
esse 429 como quota esgotada quando a mensagem fala em limite diário ("per day")
ou quando ele se repete 3 vezes seguidas na mesma chave. Duas chaves do mesmo
projeto dividem a mesma quota, então só adianta pôr na lista chaves de projetos
diferentes.

## Uso

O coletor faz uma **coleta** descrita num YAML (ver [configs/exemplo.yaml](configs/exemplo.yaml)
e [configs/coleta_v2.yaml](configs/coleta_v2.yaml)). Cada coleta tem um
`collection_id` e um `data_dir` próprios. A coleta v2 substitui a v1. O desenho e
a justificativa estão em [docs/plano-coleta-v2.md](docs/plano-coleta-v2.md).

**Como a coleta funciona.** Cada query é um par `[termo, data de início]` e é
buscada **mês a mês**, do mês da sua data de início até `end_date` (exclusivo). Os
meses são percorridos do mais recente para o mais antigo; dentro do mês, as
queries vão na ordem da config. Uma só busca, sem filtro de duração, traz Shorts e
vídeos regulares (RV). Para cada vídeo novo, o coletor:

1. busca os detalhes em lotes de 50 (`videos.list`), pedindo só os campos usados;
2. classifica o vídeo como `short`, `rv` ou `unknown`: pelo cache da v1, por
   duração acima de 4 min (RV) ou, por último, por um GET em
   `youtube.com/shorts/<id>`;
3. busca os detalhes do canal, uma vez por canal na coleta.

Vídeos `unknown` são reclassificados no fim da execução.

```bash
# (uma vez, opcional) cache de classificação Short/RV a partir da coleta v1
uv run ytcollector seed --config configs/coleta_v2.yaml

# coleta (ou retomada)
uv run ytcollector run --config configs/coleta_v2.yaml

# regera o manifest a partir do estado salvo
uv run ytcollector manifest --config configs/coleta_v2.yaml
```

O modo depende de `comments_collection_mode` no YAML:

- `false`: busca mensal, detalhes, classificação e canais.
- `true`: não busca vídeos novos. Coleta comentários e respostas dos vídeos já
  coletados nesta coleta, pulando os que constam em `state/comments_processed.txt`.

Opções de `run`:

- `--allow-config-change`: aceita retomar com uma config diferente da primeira
  execução da coleta. Sem a opção, o coletor recusa, para o manifest não descrever
  uma coleta com duas configs sem aviso. A mudança fica registrada no manifest.
  Comentários no YAML e a troca de `comments_collection_mode` não contam como
  mudança: a trava compara a config resolvida, sem o modo de execução.
- `--log-level`: `DEBUG`, `INFO` (default), `WARNING` ou `ERROR`.

Para recomeçar do zero, use outro `collection_id` e outro `data_dir`. O coletor
se recusa a rodar uma coleta num `data_dir` que pertence a outra.

### Reaproveitamento da coleta v1

A v2 é substitutiva: a amostra dela vem só das buscas da v2. Da v1 se reaproveita
só o rótulo Short/RV, que custou um GET por vídeo. O bloco `reuse` da config
aponta para os arquivos da coleta v1 **do servidor**:

- `v1_videos_parquet`: o dataset derivado da v1 (`video_id` + `collection_format`),
  com os vídeos salvos;
- `v1_processed_lists` (opcional): o `state/shorts/processed_videos.txt` e o
  `state/rv/processed_videos.txt` da v1. Eles listam também os vídeos descartados
  por formato errado, cujo rótulo é o oposto da passada. Sem eles, o cache cobre só
  os vídeos salvos.

`ytcollector seed` monta `state/classification_cache.jsonl` (idempotente). Se o
cache ainda não existir, `run` o monta sozinho na primeira execução.

### Saídas

Tudo fica sob o `data_dir` da coleta. Um `data_dir` relativo é resolvido a partir
do **diretório onde o comando é executado**, não da pasta do YAML.

- `raw/<tipo>/dt=<AAAA-MM-DD>.jsonl`: respostas cruas, append-only (nunca
  sobrescritas). Tipos: `search` (cada página de busca), `video` e `channel`
  (cada lote de detalhes), `classification` (o rótulo de cada vídeo, com o método
  e o status HTTP) e `commentThread`. Cada linha traz a query, a janela e o
  `search_id` da busca de origem.
- `state/`: estado da coleta.
  - `collection.json`: a trava da coleta (`collection_id` e hash da config);
  - `executions.jsonl`: início e fim de cada execução;
  - `windows.jsonl`: o ledger, uma linha por janela concluída, com os sinais de
    paginação, o status de truncamento e os IDs devolvidos, em ordem;
  - `processed_videos.txt`, `channels_fetched.txt` e `comments_processed.txt`;
  - `classification_cache.jsonl`: o cache da v1.
- `logs/`: logs e status (ver [Monitoramento](#monitoramento)).
- `manifest.json`: o manifest da coleta (abaixo).

Uma janela só entra no ledger depois que todos os seus vídeos foram detalhados e
classificados. Se a execução cair, basta rodar `run` de novo: as janelas do ledger
são puladas e a janela interrompida é refeita.

**Truncamento.** A Search API corta listas longas, às vezes bem abaixo de 500
resultados, e o `totalResults` dela é só uma estimativa. Uma janela é marcada como
`possivelmente_truncada` quando a última página veio cheia (50 vídeos) e a API não
deu outra, ou quando a busca chegou a `monthly_truncation.max_pages_complete`
páginas (default 8). Essas janelas geram um aviso no log. O `totalResults` só é
registrado, nunca decide nada. Se a quota de todas as chaves acabar no meio da
paginação de uma janela, a janela é refeita da página 1 depois da espera.

### Manifest

`<data_dir>/manifest.json` descreve **uma coleta** e reúne as execuções de
retomada dela. É gravado no fim de cada execução do modo vídeos (inclusive se ela
for interrompida) e pode ser regerado com `ytcollector manifest`. Traz:

- `collection`, a config resolvida e o hash do YAML, o commit git, as versões das
  libs e as chaves de API, só como quantidade e impressão digital (SHA-256
  truncado), nunca pelo valor;
- `executions`: cada execução, com início, fim, status, páginas, janelas e vídeos
  novos;
- `reuse`: a origem do cache da v1 e quantas classificações ele poupou;
- `totals`: vídeos, `short`/`rv`/`unknown`, indisponíveis, páginas de busca e
  janelas (feitas, planejadas, possivelmente truncadas);
- `queries`: para cada query, a data de início, quando foi buscada pela primeira e
  pela última vez, os totais e a série `months`, com uma entrada por janela mensal:
  páginas, vídeos, status de truncamento, vídeos novos e contagem por formato.
  Janelas ainda não buscadas aparecem como `pendente`, e o manifest fica com
  `"parcial": true`.

`hits` conta aparições: um vídeo achado por 3 queries conta uma vez em cada.
`unique_videos` conta vídeos distintos da query, e `first_found_here` atribui cada
vídeo à primeira busca que o achou, para que a soma entre queries bata com o total.
O manifest da coleta não traz campos de idioma: isso fica no manifest da
pré-filtragem.

### Datasets derivados

Para gerar os datasets derivados (Parquet) a partir do raw e do ledger (não precisa
de chaves de API):

```bash
uv run python scripts/build_dataset.py --config configs/coleta_v2.yaml
```

O script é determinístico e re-executável: sempre lê o raw inteiro, mantém a
versão mais recente de cada vídeo, canal e comentário e sobrescreve
`<data_dir>/derived/`:

| Arquivo | Conteúdo |
| --- | --- |
| `videos.parquet` | Um vídeo por linha: `video_id`, `channel_id`, `published_at`, `title`, `description`, `tags`, `category_id`, `duration`, `caption`, `format`, `live_status`, `default_language`, `default_audio_language`, `view_count`, `like_count`, `comment_count`, `queries`, `first_query`, `collected_at`. |
| `channels.parquet` | Um canal por linha: `channel_id`, `title`, `description`, `published_at`, `country`, `subscriber_count`, `video_count`, `view_count`, `collected_at`. |
| `comments.parquet` | Comentários e respostas, se coletados. |
| `search_hits.parquet` | Uma linha por vídeo devolvido em cada busca, com a query, a janela e a posição (`rank`). |
| `windows.parquet` | Uma linha por janela concluída (o ledger, sem os IDs). |

Use `format` (`short`, `rv` ou `unknown`) para separar Shorts e RV, não
`duration`: Shorts vão até 3 min e RVs podem ser mais curtos. `live_status` vale
`none`, `past` (foi ao ar como live ou estreia; a API não separa as duas),
`live` ou `upcoming`. Visualizações, curtidas, comentários e inscritos ficam
vazios quando a API não os devolve (ocultos), em vez de zero. A janela de busca de
um vídeo é o mês de `published_at`; o detalhe de cada busca está em
`search_hits.parquet`.

### Pré-filtragem de idioma

Filtro barato e de alta sensibilidade que marca cada vídeo do dataset derivado
da coleta (`<data_dir>/derived/videos.parquet`) como `keep` ou `discard` a partir do título, da
descrição e dos metadados. Ele só descarta vídeos que com segurança **não** têm
fala em português. Manter um vídeo em outro idioma é aceitável; descartar um
vídeo em português é o erro a evitar.

A pré-filtragem tem pasta própria, separada da coleta. Só a config é versionada:

```text
prefilter/
├── configs/
│   └── prefiltro_idioma.yaml        config da pré-filtragem
└── output/                          saídas (ignoradas pelo git)
    ├── language_prefilter.parquet   todos os vídeos, com a decisão
    ├── kept_video_ids.parquet       só os video_id dos mantidos
    ├── manifest.json                proveniência e resumo das contagens
    └── sample.csv                   amostra para auditoria manual
```

O código fica em `src/ytcollector/lang_prefilter/`, e o ponto de entrada é
`scripts/prefilter_language.py`.

**Regra de decisão.** Um vídeo é mantido se qualquer condição for verdadeira:

- **A (metadado):** `default_language` ou `default_audio_language` é `pt` ou
  começa com `pt-`, sem diferenciar maiúsculas (`pt-BR`, `PT-pt`). Códigos como
  `pts`, `pt_BR` ou `es-PT` não contam.
- **B (fastText):** `P(pt) >= limiar_pt`. `P(pt)` vem do modelo `lid.176.bin`
  aplicado ao título + descrição limpos e é lida mesmo quando `pt` não é o idioma
  mais provável. Se `pt` não aparece na predição, vale 0.
- **C (texto curto):** o texto limpo ficou vazio ou com menos de `min_chars`
  caracteres, curto demais para uma predição confiável.

O vídeo é descartado só quando nenhuma das três vale.

**Limpeza do texto.** Título e descrição são concatenados. Saem URLs, e-mails,
@menções, hashtags, timestamps (`00:00`, `1:23:45`), telefones, emojis e linhas
de boilerplate da descrição (rótulos como "Instagram:", chamadas para inscrição,
avisos de copyright, créditos de música). Uma hashtag no meio da frase perde só
o `#`; tags no fim da linha, em sequência ou grudadas numa palavra
(`Monjaro#shorts`) somem inteiras. @menções somem mesmo grudadas umas nas outras.
O texto final ocupa uma única linha e fica na saída, com a caixa original, para
auditoria. O fastText recebe esse texto em minúsculas, porque o modelo erra
muito em títulos todos em maiúsculas.

**Parâmetros** ([prefilter/configs/prefiltro_idioma.yaml](prefilter/configs/prefiltro_idioma.yaml)):

| Campo | Padrão | Uso |
| --- | --- | --- |
| `limiar_pt` | `0.05` | Limiar da condição B. **Provisório**: será calibrado num conjunto de desenvolvimento rotulado manualmente. |
| `min_chars` | `20` | Tamanho mínimo do texto limpo para confiar no fastText (condição C). |
| `model_path` | `models/lid.176.bin` | Modelo do fastText, baixado à parte e não versionado. |
| `input_path` | `derived/videos.parquet` | Entrada: o dataset derivado da coleta. A config versionada aponta para `coletas/v2/derived/videos.parquet`. |
| `output_dir` | `prefilter/output` | Pasta que recebe todos os arquivos de saída, sempre com os mesmos nomes. |
| `batch_size` | `5000` | Vídeos por lote. Afeta só memória e log de progresso. |
| `boilerplate_patterns` | lista em `lang_prefilter/cleaning.py` | Regex das linhas de boilerplate. Se definida no YAML, substitui a lista inteira. |
| `sample` | 100 por `decision`, seed `2026` | Amostra determinística para auditoria. `size_per_stratum: 0` desliga. |

Chaves desconhecidas no YAML abortam a execução, para que um erro de digitação
não faça o filtro rodar com o valor padrão sem aviso.

**Como rodar:**

```bash
# 1. Baixe o modelo uma vez (~126 MB; a pasta models/ é ignorada pelo git)
mkdir -p models
curl -L -o models/lid.176.bin https://dl.fbaipublicfiles.com/fasttext/supervised-models/lid.176.bin

# 2. Gere o dataset derivado (se ainda não existir ou se o raw mudou)
uv run python scripts/build_dataset.py --config configs/coleta_v2.yaml

# 3. Rode a pré-filtragem
uv run python scripts/prefilter_language.py --config prefilter/configs/prefiltro_idioma.yaml
```

No PowerShell, o passo 1 é
`Invoke-WebRequest -Uri https://dl.fbaipublicfiles.com/fasttext/supervised-models/lid.176.bin -OutFile models/lid.176.bin`.

A execução loga o progresso a cada lote e, no fim, um resumo: total, mantidos
por condição (com as combinações A+B, A+C...), descartados e a distribuição de
`top1_lang` entre os descartados. Ela grava em `prefilter/output/`,
sobrescrevendo a execução anterior:

- `language_prefilter.parquet`: **todos** os vídeos, mantidos e descartados.
  Traz `cleaned_text`, `cleaned_len`, os códigos de idioma, `p_pt`, `top1_lang`,
  `top1_prob`, `top3`, os booleanos `keep_by_metadata`, `keep_by_fasttext` e
  `keep_by_short_text`, a `decision`, o `format` do vídeo (da coluna `format`
  da v2 ou `collection_format` da v1) e a proveniência (`config_hash`,
  `model_sha256`, `module_version`). Quando o texto limpo é vazio, não há
  predição e `p_pt`, `top1_*` e `top3` ficam nulos.
- `kept_video_ids.parquet`: só a coluna `video_id` dos vídeos com decisão
  `keep`, na mesma ordem do arquivo completo. É a lista a usar nas etapas
  seguintes. A proveniência (`config_hash`, `model_sha256`, `module_version`)
  vai nos metadados do Parquet, não em colunas. Os dois Parquets são
  substituídos juntos no fim da execução, então nunca ficam dessincronizados.
- `manifest.json`: config, hashes do modelo e da entrada, commit git, versões
  das libs e o resumo das contagens. Em `summary.language_metadata`, traz a
  distribuição de `default_audio_language` e de `default_language` no total, por
  `decision` e por `format`, com os vídeos sem o campo contados como `"(ausente)"`.
- `sample.csv`: amostra para auditoria manual, com link do vídeo. Mesma seed e
  mesmos vídeos dão sempre a mesma amostra.

Os testes ficam em `tests/` e rodam com `uv run pytest`. Os que usam o modelo
real são pulados se `models/lid.176.bin` não existir.

### Análise temporal

Séries mensais de **vídeos**, **canais novos** e **engajamento** no geral, e só
de **vídeos** por query, em três recortes: `raw` (todos os vídeos), `lang` (mantidos pelo
pré-filtro de idioma) e `lang_context` (`lang` + filtro de contexto). Roda depois
do `build_dataset.py` e do `prefilter_language.py`. Todos os caminhos ficam em
[analysis/configs/analise_temporal.yaml](analysis/configs/analise_temporal.yaml).

```bash
uv sync --group analysis   # matplotlib e rapidfuzz
uv run --group analysis python scripts/temporal_analysis.py --config analysis/configs/analise_temporal.yaml
```

- **Vídeos**: vídeos únicos por mês de publicação (UTC).
- **Canais novos**: canais com pelo menos um vídeo no recorte, pelo mês de
  **criação** do canal (o eixo começa antes da coleta, se preciso).
- **Engajamento**: soma de views, likes e comentários por mês de publicação.
  São as contagens no dia da coleta, então vídeos antigos tiveram mais tempo
  para acumular. Contagens ocultas ficam fora da soma.

**Filtro de contexto.** Só serve às métricas; não exclui vídeos. Para cada par
(vídeo, query que o achou), verifica se o termo da query aparece em título +
descrição + tags, depois de normalizar o texto (entidades HTML, letras
estilizadas, caracteres invisíveis, maiúsculas, acentos e, opcionalmente,
URLs). Hashtags e @menções são mantidas. O resultado é `exact` (o termo aparece,
inclusive grudado, como em `#ozempicbrasil`), `variant` (aparece uma variante de
grafia da config, ou uma palavra a 1–2 letras do termo, como `monjaro` ou
`tizerpatida`) ou nenhum. Sinônimos não contam (semaglutida ≠ Ozempic). No
geral, um vídeo passa se citar pelo menos uma das queries que o acharam.

Saída em `output_dir` (`analysis/output/`, fora do git):

- `Análise Geral/Videos/`, `Análise Geral/Canais/` e `Análise Geral/Engajamento/`:
  um PNG por recorte, com o nome da pasta mais o sufixo do recorte
  (`_sem_filtros`, `_filtro_linguagem`, `_filtro_linguagem_contexto`), por
  exemplo `Canais_filtro_linguagem.png`.
- `Vídeos por query/<query>/`: só o gráfico de vídeos, com a mesma regra de
  nome (`ozempic_sem_filtros.png` etc.). No recorte sem filtros, os meses com
  janela possivelmente truncada ficam marcados.
- `Análise Geral/series.csv` e `Vídeos por query/series.csv`: as séries em
  formato longo (`[query,] recorte, mes, metrica, valor`); por query, só a
  métrica `videos`.
- `video_query_context.parquet`: o resultado do filtro para cada par (vídeo, query).
- `resumo.json`: totais por recorte e por query, contagens por método do filtro
  e avisos (vídeos fora do período, canais sem data etc.).

### Exportação para o banco do pipeline

`scripts/export_to_db.py` grava uma coleta no PostgreSQL compartilhado do pipeline
do doutorado (Greenwich; schema em `reference/schema.sql`). Ele preenche as Etapas
1 e 2 do schema a partir do raw, do ledger e da saída do pré-filtro de idioma, e
aplica o filtro de contexto a cada snapshot:

| Tabela | Origem |
| --- | --- |
| `pipeline_run` | A coleta inteira: config, commits e horários das execuções, proveniência do pré-filtro e config do filtro de contexto |
| `search_query` | Os termos da config |
| `search_run` | Uma linha por janela do ledger (query × mês), com os sinais de paginação e truncamento em `additional_parameters` |
| `search_result` | Cada vídeo de cada janela, com a posição na ordem da API |
| `video` | Todos os vídeos das buscas, inclusive os indisponíveis. `first_discovered_at` é a primeira busca que trouxe o vídeo |
| `video_metadata_snapshot` | O detalhe mais recente de cada vídeo, mais cinco colunas novas: `video_format`, `has_caption`, `language_prefilter_decision`, `language_prefilter_p_pt` e `has_query_in_metadata` |
| `tag`, `video_metadata_tag` | As tags de cada snapshot |

**`has_query_in_metadata`.** É `TRUE` quando o termo de qualquer uma das queries da
coleta aparece no título, na descrição ou nas tags do snapshot, seja qual for a
query que achou o vídeo. Caso contrário, é `FALSE`. Um vídeo achado só por "Wegovy"
que cita "Ozempic" fica com `TRUE`. O export usa as mesmas regras do filtro de
contexto da análise temporal (termo exato, variantes de grafia e fuzzy; links não
contam), com as variantes e o fuzzy da seção `context_filter` de
[analysis/configs/analise_temporal.yaml](analysis/configs/analise_temporal.yaml).

A regra é diferente da análise temporal. Lá, cada par (vídeo, query que o achou) é
avaliado separadamente, e o resultado fica em `video_query_context.parquet`. O
export não lê esse arquivo.

**Migrations.** As cinco colunas novas não existem no schema original. Elas vêm de
duas migrations no formato do Dbmate, que devem ser aplicadas nesta ordem:

1. [20261110180000_add_collection_fields_to_video_metadata_snapshot.sql](../migrations/20261110180000_add_collection_fields_to_video_metadata_snapshot.sql): as quatro primeiras colunas e os enums;
2. [20261128120000_add_has_query_in_metadata_to_video_metadata_snapshot.sql](../migrations/20261128120000_add_has_query_in_metadata_to_video_metadata_snapshot.sql): `has_query_in_metadata`.

As duas estão em `pipeline/migrations/` e são aplicadas pelo `docker compose ... up -d`
da Greenwich. Antes de gravar, o script confere tabelas,
colunas e enums no banco. Se faltar alguma migration, ele diz qual e para sem
gravar nada.

As migrations escrevem o schema explicitamente (`phd_pipeline.video_metadata_snapshot`,
`phd_pipeline.video_format_enum`...), para não depender do `search_path` da conexão.
Sem o prefixo, elas falhariam com o `search_path` padrão. Com `public, phd_pipeline`,
a primeira criaria os enums em `public`. Antes de copiar os arquivos, confira no
repositório do pipeline:

- que o número do arquivo vem depois do de todas as migrations existentes
  (`ls pipeline/migrations`). Se não vier, renomeie com um timestamp mais novo;
- que as tabelas estão mesmo em `phd_pipeline` e que os enums seguem o sufixo `_enum`
  (`grep -n "CREATE TYPE\|ALTER TABLE\|search_path" pipeline/migrations/*.sql`).

Se um enum da migration estiver num schema diferente do da tabela (por exemplo, por
uma versão sem prefixo aplicada antes), o script avisa no início da exportação.

**Conexão.** O script usa `--dsn` ou, sem ele, a variável `DATABASE_URL`, que pode ficar
no mesmo `.env` das chaves da API (nunca no Git):

```dotenv
DATABASE_URL=postgresql://<usuario>:<senha>@127.0.0.1:15432/<banco>
```

Sem as duas, valem as variáveis `PG*` da libpq (`PGHOST`, `PGPORT`...). Em Cuba,
abra o túnel antes (`pipeline/bootstrap/open-shared-tunnel`, no repositório do
pipeline). As tabelas são procuradas no schema `phd_pipeline` e depois em `public`.
Para usar outro schema, passe `--db-schema`.

**Como rodar:**

```bash
uv sync --group db   # psycopg e rapidfuzz
# 1. Dataset e pré-filtro atualizados (o pré-filtro lê o derived/videos.parquet)
uv run python scripts/build_dataset.py --config configs/coleta_v2.yaml
uv run python scripts/prefilter_language.py --config prefilter/configs/prefiltro_idioma.yaml
# 2. Ensaio: faz a exportação inteira, mostra o resumo e desfaz tudo
uv run --group db python scripts/export_to_db.py --config configs/coleta_v2.yaml --dry-run
# 3. Exportação de verdade
uv run --group db python scripts/export_to_db.py --config configs/coleta_v2.yaml
```

A saída do pré-filtro é lida de `prefilter/output/language_prefilter.parquet`, e a
config do filtro de contexto, de `analysis/configs/analise_temporal.yaml`. Para usar
outros arquivos, passe `--prefilter` e `--context-config`. Se as variantes ou o
`exclude_queries` citarem uma query que não está na coleta, o script para. A regra
e a config do filtro usadas vão para `pipeline_run.configuration`. O script só lê
os arquivos da coleta, do pré-filtro e essa config.

Tudo é gravado numa única transação: ou entra tudo, ou nada. No fim, o script mostra,
por tabela, quantas linhas foram preparadas, inseridas, já existiam e foram
atualizadas. Ele também mostra quantos snapshots ficaram com `has_query_in_metadata`
`TRUE` e `FALSE`, e avisa quando há snapshots sem decisão do pré-filtro, o que indica
um pré-filtro mais antigo que o raw.

Rodar de novo não duplica nada. Uma segunda execução sem dados novos insere 0
linhas, porque o script reconhece o que já está no banco:

- a coleta, pelo `collection_id`;
- cada busca, pelo `search_id` do ledger;
- cada vídeo, pelo ID do YouTube;
- cada snapshot, por (vídeo, `observed_at`).

Nos snapshots que já existem, só as cinco colunas novas são atualizadas. Assim, depois
de recalibrar o `limiar_pt`, basta rodar o pré-filtro e exportar de novo. Depois de
mudar as variantes ou o fuzzy do filtro de contexto, basta exportar de novo. O
`--dry-run` não grava linhas, mas consome números das sequências de ID, então os IDs
podem ter lacunas.

**Só os vídeos mantidos pelo pré-filtro.** Todos os vídeos vão para o banco. Para a
Etapa 3 trabalhar só com os mantidos, filtre pelo snapshot mais recente de cada vídeo:

```sql
SELECT v.id, v.youtube_video_id
FROM (
    SELECT DISTINCT ON (video_id) video_id, language_prefilter_decision
    FROM video_metadata_snapshot
    ORDER BY video_id, observed_at DESC
) latest
JOIN video v ON v.id = latest.video_id
WHERE latest.language_prefilter_decision = 'KEEP';
```

Os testes ficam em `tests/db_export/`. Os de integração rodam contra um PostgreSQL de
verdade só quando `TEST_DATABASE_URL` está definido. Cada um cria e apaga um schema
temporário:

```bash
TEST_DATABASE_URL=postgresql://... uv run --group db python -m pytest tests/db_export
```

## Operação

A coleta é de longa duração (rotação de chaves, esperas de quota, retomada
automática) e deve rodar sob um **processo persistente** — `tmux`/`screen` numa
sessão dedicada, ou um serviço `systemd`/`cron @reboot` no servidor — em vez de um
terminal interativo comum. Se o processo cair ou o servidor reiniciar, basta rodar
o mesmo comando `run` de novo: a coleta retoma do ledger em `state/`.

Mantenha cada coleta no seu diretório. Os arquivos da coleta v1 no servidor
(`raw/`, `state/`, `runs/`, `logs/`, `derived/`) devem ir para `coletas/v1/`, que é
onde o bloco `reuse` de [configs/coleta_v2.yaml](configs/coleta_v2.yaml) os procura.

### Monitoramento

Para ver como está a execução (em andamento ou a última), de qualquer terminal:

```bash
uv run ytcollector status --config configs/coleta_v2.yaml
# atualizando a cada 30 s até Ctrl+C:
uv run ytcollector status --config configs/coleta_v2.yaml --watch 30
```

O painel mostra:

- **Situação**: em execução, aguardando quota (e até quando), concluída,
  interrompida ou com falha. Também avisa quando o processo parece ter morrido
  (heartbeat parado) ou travado (sem atividade há mais de 15 min fora de uma
  espera).
- **Progresso**: no modo vídeos, as janelas concluídas sobre as planejadas; no modo
  comentários, os vídeos feitos sobre os pendentes.
- **Etapa atual**: mês, query (com a janela) e vídeo, cada um como `i/total`.
- **O que falta**: janelas e meses restantes.
- **Contadores** da execução (janelas, páginas, resultados, vídeos novos e já
  vistos, indisponíveis, janelas possivelmente truncadas, canais e classificações
  por método), **uso da API** (chave atual, buscas e requisições feitas com ela,
  comparadas aos limites diários do projeto), **avisos e erros recentes** e
  **últimos eventos** (meses concluídos, trocas de chave, fases).

Os arquivos ficam em `<data_dir>/logs/`:

| Arquivo | Conteúdo |
| --- | --- |
| `collector.log` | Log completo (nível de `--log-level`). Marcos, uma linha por janela e, a cada 10 min, uma linha `PROGRESSO`. |
| `errors.log` | Só avisos e erros (WARNING+), com traceback quando houver. É o primeiro lugar a olhar: inclui as janelas possivelmente truncadas. |
| `status.json` | Retrato atual da execução, regravado a cada 15 s (inclusive durante as esperas de quota). É o que o comando `status` lê. |

Os dois `.log` são acumulados entre execuções e rotacionados por tamanho
(`collector.log`: 10 × 20 MB; `errors.log`: 5 × 10 MB). Cada linha traz data e
hora completas e o modo em andamento, por exemplo:

```text
2026-11-02 14:02:11 INFO    [videos] runner: 'Ozempic' [2026-07-01, 2026-08-01): 312 vídeos em 7 páginas, completa | novos=280 já_vistos=30 indisponíveis=2 short=190 rv=88 indefinidos=0 cache_v1=140
```

Comandos úteis no servidor:

```bash
tail -F coletas/v2/logs/collector.log                 # acompanhar ao vivo
tail -F coletas/v2/logs/errors.log                    # só problemas
grep PROGRESSO coletas/v2/logs/collector.log | tail   # evolução ao longo do tempo
```

Use `tail -F` (maiúsculo), não `-f`. Na rotação, o `collector.log` é renomeado
para `collector.log.1` e um arquivo novo é criado. O `-f` continua preso ao
arquivo antigo e parece congelado, e o `-F` reabre o arquivo pelo nome.

Com `--log-level DEBUG`, o log também registra os tamanhos de página de cada busca e os vídeos sem detalhes. As
bibliotecas do Google continuam em WARNING mesmo assim, porque em DEBUG elas
gravariam a chave de API junto com a URL.

`Ctrl+C`, `kill`/`systemctl stop` (SIGTERM) e o fechamento do terminal (SIGHUP)
ficam registrados no log e no status como "interrompida". Um erro inesperado
fica registrado como "falhou", com o traceback em `errors.log`. Nos dois casos,
basta rodar o mesmo comando `run` para retomar.
