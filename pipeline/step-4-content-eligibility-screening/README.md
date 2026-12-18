# Passo 4: triagem de elegibilidade do conteúdo

Esta pasta tem as duas verificações que decidem se um vídeo segue no pipeline:

| Verificação | Pacote | Ponto de entrada | Config | Estado |
| --- | --- | --- | --- | --- |
| [Pré-filtragem de idioma](#pré-filtragem-de-idioma) | `src/lang_prefilter/` | `scripts/prefilter_language.py` | `prefilter/configs/prefiltro_idioma.yaml` | em uso |
| [Filtro de contexto (tema)](#filtro-de-contexto-tema) | `src/context_screen/` | `scripts/screen_context.py` | `context/configs/filtro_contexto.yaml` | piloto |

Os dois pacotes vieram do `ytcollector` do passo 2. A pasta é um projeto `uv`
independente (`content-screening`), e os comandos deste README rodam a partir
dela. O projeto usa o `ytcollector` do passo 2 como dependência local
(`[tool.uv.sources]` no `pyproject.toml`). De lá vêm a `ConfigError`, o logging, a
limpeza de texto comum (`ytcollector.text_cleaning`) e o matcher do filtro de
contexto (`ytcollector.temporal.context_filter`), o mesmo que calcula
`has_query_in_metadata` na exportação para o banco.

```bash
uv sync
uv run pytest   # testes em tests/lang_prefilter/ e tests/context_screen/
```

## Pré-filtragem de idioma

Filtro barato e de alta sensibilidade que marca cada vídeo do dataset derivado
da coleta do passo 2 (`<data_dir>/derived/videos.parquet`) como `keep` ou `discard` a partir do título, da
descrição e dos metadados. Ele só descarta vídeos que com segurança **não** têm
fala em português. Manter um vídeo em outro idioma é aceitável; descartar um
vídeo em português é o erro a evitar.

Só a config é versionada:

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

O código fica em `src/lang_prefilter/`, e o ponto de entrada é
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
| `input_path` | `derived/videos.parquet` | Entrada: o dataset derivado da coleta. A config versionada aponta para a coleta v2 do passo 2, em `../step-2-youtube-search-metadata-collection/coletas/v2/derived/videos.parquet`. |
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

# 2. Gere o dataset derivado no passo 2 (se ainda não existir ou se o raw mudou)
(cd ../step-2-youtube-search-metadata-collection && uv run python scripts/build_dataset.py --config configs/coleta_v2.yaml)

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

A exportação para o banco e a análise temporal, ambas na pasta do passo 2, leem o
`language_prefilter.parquet` desta pasta.

Os testes ficam em `tests/lang_prefilter/`. Os que usam o modelo
real são pulados se `models/lid.176.bin` não existir.

## Filtro de contexto (tema)

**Estado: piloto.** O dicionário ainda não está congelado, e a regra final ainda
não foi escolhida.

O filtro procura os termos do dicionário em duas fontes, de forma independente:

1. **Metadados** (título + descrição + tags), com o mesmo tratamento de texto e as
   mesmas regras de `has_query_in_metadata`: termo exato, variantes de grafia da
   config e fuzzy (distância de Damerau-Levenshtein). Links não contam.
2. **Transcrição inteira**, com as mesmas regras, sem remover links e com espaços
   repetidos reduzidos a um.

As duas verificações rodam em todos os vídeos e guardam as evidências. Assim, a
regra final (metadados OU transcrição, as duas, ou só a transcrição) pode ser
escolhida com a tabela cruzada em mãos.

**Dicionário** ([context/configs/filtro_contexto.yaml](context/configs/filtro_contexto.yaml)):

- `collection_terms`: as 16 queries da coleta. As variantes de grafia e o fuzzy
  delas vêm de `base_context_config`, a config da análise temporal do passo 2, a
  mesma usada no `has_query_in_metadata`.
- `extra_terms`: termos que não são queries, cada um com as suas variantes. Hoje
  são "caneta emagrecedora" e "canetinha emagrecedora", com plural e "para/pra
  emagrecer". Termos de mais de uma palavra só casam como texto exato, sem fuzzy.

Termos repetidos e chaves desconhecidas no YAML abortam a execução.

**Entradas.** A pasta `context/input/` é ignorada pelo git.

- `--metadata`: JSONL com `video_id`, `title`, `description` e `tags` (lista). Os
  outros campos escalares vão para a saída. A consulta
  [context/sql/metadados_filtro_atual.sql](context/sql/metadados_filtro_atual.sql)
  gera esse arquivo a partir do banco para o filtro atual: vídeos com KEEP no
  pré-filtro de idioma, publicados a partir de 2022 e com legenda extraída.
- `--transcripts`: pasta com um arquivo por vídeo, `<video_id>.txt` (texto puro,
  como o do Whisper) ou `<video_id>.srt` (legenda do YouTube). Se os dois
  existirem, vale o `.txt`. Do `.srt` saem a numeração, os horários, as marcações
  e as linhas repetidas. No S3, as legendas ficam em
  `youtube-assets-bucket/data/<id>/{automatic|manual}_<id>.srt` e as transcrições
  do Whisper em `youtube-transcripts/whisper/<id>.txt`; as tabelas `extraction` e
  `whisper_transcript` apontam para elas. Ainda não há script para baixá-las.

**Como rodar**, numa máquina com acesso ao banco compartilhado:

```bash
mkdir -p context/input/transcricoes
# 1. Metadados do filtro atual, direto do banco (sessão só de leitura)
PGOPTIONS='-c default_transaction_read_only=on' ../../bootstrap/with-shared-env \
  sh -c 'psql "$DATABASE_URL" -qAt -v ON_ERROR_STOP=1 -f context/sql/metadados_filtro_atual.sql' \
  > context/input/metadados.jsonl
# 2. Transcrições: baixe do S3 para context/input/transcricoes/
# 3. Triagem
uv run python scripts/screen_context.py --config context/configs/filtro_contexto.yaml \
  --metadata context/input/metadados.jsonl --transcripts context/input/transcricoes \
  --out context/output
```

**Saídas**, em `--out` (`context/output/` é ignorada pelo git):

- `triagem.csv`: uma linha por vídeo, com estas colunas:
  - os campos escalares da entrada;
  - metadados: `meta_match`, `meta_termos`, `meta_evidencias` e `meta_so_fuzzy`,
    mais `meta_queries_coleta`, que considera só as 16 queries e serve para
    conferir com `has_query_in_metadata`;
  - transcrição: `tx_status` (`ok`, `vazia` ou `sem_transcricao`), `tx_palavras`,
    `tx_match`, `tx_termos`, `tx_mencoes`, `tx_evidencias` e `tx_so_fuzzy`;
  - as três regras candidatas: `passa_meta_ou_tx`, `passa_meta_e_tx` e `passa_tx`.

  As evidências têm a forma `Ozempic: ozempic×2, ozempi~×1`, em que `*` marca uma
  variante da config e `~` marca um casamento fuzzy.
- `resumo.json`: o dicionário usado, a tabela cruzada metadados × transcrição,
  quantos vídeos passam em cada regra e as contagens por termo. Se a entrada traz
  `has_query_in_metadata`, mostra também quantos vídeos divergem dele (o esperado
  é 0).

**Resultados do piloto (dezembro de 2026).** Foram dois testes:

| Teste | Exclui (metadados OU transcrição) | Excluiria (metadados E transcrição) | Resgatados pela transcrição |
| --- | --- | --- | --- |
| 633 vídeos com transcrição do Whisper (97% Shorts) | 28,6% | 74% | 2 |
| 1.000 vídeos sorteados, com a legenda do YouTube | 18,5% | 44% | 26 (19 longos) |

Nos dois testes, a verificação dos metadados reproduziu `has_query_in_metadata`
sem nenhuma divergência. A recomendação provisória é usar a transcrição só para
resgatar vídeos, nunca como condição. O reconhecimento de fala distorce os nomes
dos remédios ("mon jaro", "tirhepatida", "sacsenda"), e muitos vídeos do tema não
dizem o nome na fala.

**Pendências:**

- congelar o dicionário; no piloto apareceram Semavy, Zepbound, "GLP-1" e
  "ozempill", que ainda não estão nele;
- medir o erro com anotação humana numa amostra nova;
- decidir, junto com o filtro de idioma, o que fazer com vídeos sem fala;
- escrever o download das transcrições do S3.

Os testes ficam em `tests/context_screen/`.
