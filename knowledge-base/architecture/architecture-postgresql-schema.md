# Architecture — PostgreSQL Database Schema

**Status: schema histórico, revisão necessária.** A especificação abaixo preserva os campos, constraints e relações do desenho anterior. Os D2 atualizados definem o fluxo científico, mas não fornecem DDL ou schema revisado. Portanto, esta seção não deve ser usada como contrato vigente de implementação sem reconciliação.

## Lacunas frente à pipeline oficial

| Tema | Desenho anterior | Adequação pendente |
|---|---|---|
| Screening | `content_screening.transcript_id`; checks PASS/FAIL/UNCERTAIN | Screening antes do Whisper, vinculado ao vídeo/entrada efetiva; outputs oficiais distintos por etapa; registrar regras determinísticas e execução LLM |
| Transcrição | `YOUTUBE_MANUAL`, `YOUTUBE_AUTOMATIC` | Representar Whisper como fonte oficial, versão/modelo/parâmetros, áudio de entrada e proveniência; política de armazenamento a definir |
| Extração | `claim_extraction_run.screening_id` | Rastrear a transcrição Whisper efetivamente processada; representar A/B/C e versões |
| Classificação | `claim_classification_run.model_run_id`, `label TEXT`, unicidade por run e claim | Representar separadamente anotações humanas, guidelines, adjudicação e predições por LLM; não assumir uma única anotação humana por claim |

Não foi criada uma migration SQL; as alterações acima são lacunas, não decisões de modelagem aprovadas. As seções a seguir mantêm a numeração e os exemplos da arquitetura anterior.

O PostgreSQL armazena dados estruturados, relações, resultados e proveniência. A política física de armazenamento está em [S3 Object Storage](architecture-s3-storage.md). A aplicação é responsável pela orquestração, controle de fluxo, reutilização dos registros, download e upload; o banco preserva identidade, integridade referencial e resultados sem sobrescrever execuções anteriores.

Fluxo metodológico: [Research Pipeline](../pipeline/research-pipeline-overview.md). As regras atuais são definidas em [Language Screening](../pipeline/02-language-screening/language-screening-methodology.md) e [Context Screening](../pipeline/03-context-screening/context-screening-methodology.md).

## 2. Princípios de modelagem

### 2.1 IDs internos como Primary Keys

As entidades principais usam uma chave interna gerada pelo PostgreSQL:

```sql
id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY
```

O objetivo é desacoplar a identidade interna do banco dos identificadores fornecidos por sistemas externos.

Por exemplo, um vídeo possui:

```text
video.id               = 829                # ID interno do PostgreSQL
video.youtube_video_id  = "dQw4w9WgXcQ"     # ID externo do YouTube
```

O ID do YouTube é armazenado como `UNIQUE`, mas não é usado como PK ou FK interna.

### 2.2 Foreign Keys usam IDs internos

As relações internas utilizam `BIGINT` apontando para as PKs internas.

Exemplo:

```text
video.id = 829

search_result.video_id = 829
transcript.video_id = 829
video_metadata_snapshot.video_id = 829
```

Isso mantém os joins compactos e evita espalhar IDs externos por todo o schema.

### 2.3 IDs externos são alternate keys

Identificadores vindos de APIs ou ferramentas externas são tratados como dados externos.

Exemplo:

```sql
youtube_video_id TEXT NOT NULL UNIQUE
```

O mesmo princípio se aplica a campos como:

```text
youtube_channel_id
youtube_category_id
```

Esses campos não são FKs internas enquanto não existir uma entidade própria correspondente no banco.

### 2.4 Tabelas de associação podem usar PK composta

Nem toda tabela precisa de um `id` artificial.

Quando a própria relação identifica naturalmente o registro, usa-se uma chave composta.

Exemplo:

```sql
PRIMARY KEY (search_run_id, video_id)
```

em `search_result`.

Outro exemplo:

```sql
PRIMARY KEY (metadata_snapshot_id, tag_id)
```

em `video_metadata_tag`.

### 2.5 PRIMARY KEY e UNIQUE já criam índices

No PostgreSQL, `PRIMARY KEY` e `UNIQUE` já criam índices B-tree correspondentes.

Por isso não devem ser criados índices adicionais redundantes sobre o mesmo prefixo de colunas.

Exemplo:

```sql
UNIQUE (video_id, source_type, language_code)
```

já pode atender consultas iniciadas por `video_id`. Não é necessário criar outro índice apenas em `video_id` para `transcript`.

### 2.6 Foreign Keys precisam ser analisadas para indexação

O PostgreSQL não cria automaticamente um índice no lado da FK.

Por isso, FKs usadas em joins ou navegação inversa recebem índices explícitos quando não estão cobertas pelo prefixo de uma PK ou `UNIQUE` existente.

---

# 3. Visão geral dos relacionamentos

```text
pipeline_run
    │
    ├── model_run
    │
    └── search_run ─── search_query
            │
            ▼
       search_result ─────────────► video
                                      │
                         ┌────────────┴─────────────┐
                         ▼                          ▼
              video_metadata_snapshot          transcript
                         │                          │
                         ▼                          ▼
                video_metadata_tag        content_screening
                         │                          │
                         ▼                          ├── content_screening_check
                        tag                         │
                                                   ▼
                                        claim_extraction_run
                                                   │
                                                   ▼
                                                 claim
                                                   │
                                                   ▼
                                        claim_classification
                                                   ▲
                                                   │
                                      claim_classification_run
```

---

# 4. Proveniência transversal — desenho histórico, não validado

## 4.1 `pipeline_run`

Representa uma execução da pipeline como um todo.

Campos conceituais principais:

```text
id
pipeline_version
git_commit
configuration
status
started_at
finished_at
created_at
```

Exemplo:

```text
pipeline_run #42
pipeline_version = "1.0.0"
git_commit = "abc123..."
status = SUCCEEDED
```

Permite identificar qual versão do código e qual configuração produziram os resultados.

### PK

```sql
id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY
```

---

## 4.2 `model_run`

Representa a execução/configuração de um modelo utilizado pela pipeline.

Um `model_run` pode estar associado a:

```text
CONTENT_SCREENING
CLAIM_EXTRACTION
CLAIM_CLASSIFICATION
```

Campos importantes:

```text
id
pipeline_run_id
stage
provider
model_name
model_version
prompt_version
parameters
status
started_at
finished_at
created_at
```

Exemplo:

```text
model_run #91
stage = CLAIM_EXTRACTION
model_name = Qwen...
prompt_version = v3
```

### FK

```text
pipeline_run_id → pipeline_run.id
```

### Índice

Um índice como:

```sql
(pipeline_run_id, stage)
```

permite localizar rapidamente os modelos utilizados em cada etapa de uma execução da pipeline e já cobre o prefixo `pipeline_run_id`.

---

# 5. Etapa 1 — Query Definition

## 5.1 `search_query`

É o catálogo de queries usadas para procurar vídeos.

Exemplo:

```text
1 | canetinhas emagrecedoras
2 | ozempic emagrecimento
3 | semaglutida emagrece
```

Campos:

```text
id
query_text
is_active
created_at
```

### Constraint importante

```sql
UNIQUE (query_text)
```

Evita cadastrar a mesma query duas vezes.

Uma query pode ser executada várias vezes; quem representa essas execuções é `search_run`.

---

# 6. Etapa 2 — YouTube Search + Metadata Collection

## 6.1 `search_run`

Representa uma execução concreta de uma `search_query`.

Exemplo:

```text
query: "ozempic emagrecimento"

search_run #10 → 2026-11-01
search_run #35 → 2027-01-15
```

Isso permite executar a mesma query novamente sem perder o histórico.

Campos importantes:

```text
id
pipeline_run_id
query_id
executed_at
order_by
region_code
relevance_language
published_after
published_before
max_results
additional_parameters
status
error_message
```

O JSON bruto retornado pela YouTube Data API não é armazenado.

### FKs

```text
pipeline_run_id → pipeline_run.id
query_id        → search_query.id
```

### Índices

```text
pipeline_run_id
(query_id, executed_at DESC)
```

O segundo é útil para recuperar o histórico de execuções de determinada query.

---

## 6.2 `video`

Representa a identidade única de um vídeo conhecido pelo projeto.

Campos:

```text
id
youtube_video_id
first_discovered_at
```

Exemplo:

```text
id = 829
youtube_video_id = "dQw4w9WgXcQ"
```

### PK

```sql
id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY
```

### Identidade externa

```sql
UNIQUE (youtube_video_id)
```

Isso garante que o mesmo vídeo encontrado em várias queries ou runs exista somente uma vez na tabela `video`.

Exemplo:

```text
Query A ─┐
Query B ─┼──► video.id = 829
Query C ─┘
```

Não são criados três vídeos.

---

## 6.3 `search_result`

Registra quais vídeos apareceram em cada `search_run`.

Exemplo:

```text
search_run #10
    posição 1 → video 829
    posição 2 → video 912
    posição 3 → video 1034
```

Campos:

```text
search_run_id
video_id
result_position
retrieved_at
```

### PK composta

```sql
PRIMARY KEY (search_run_id, video_id)
```

Isso impede o mesmo vídeo de aparecer duas vezes dentro da mesma execução de busca.

Mas o mesmo vídeo pode aparecer em diferentes runs:

```text
run 10 → video 829
run 21 → video 829
run 35 → video 829
```

Isso é esperado e preserva a informação de descoberta.

### Constraint de posição

```sql
UNIQUE (search_run_id, result_position)
```

Impede dois vídeos de ocuparem a mesma posição dentro da mesma busca.

### Índice adicional

```sql
(video_id)
```

A PK começa por `search_run_id`, então um índice separado em `video_id` é útil para responder:

> Em quais buscas este vídeo apareceu?

---

## 6.4 `video_metadata_snapshot`

Armazena os metadados observados de um vídeo em determinado instante.

Campos:

```text
id
video_id
observed_at
youtube_channel_id
channel_title
published_at
title
description
youtube_category_id
duration_seconds
live_status
default_language
default_audio_language
view_count
like_count
comment_count
```

A modelagem usa snapshot porque esses valores podem mudar.

Exemplo:

```text
video 829
  │
  ├── snapshot #1
  │     views = 100.000
  │
  └── snapshot #2
        views = 250.000
```

### FK

```text
video_id → video.id
```

### Índice

```sql
(video_id, observed_at DESC)
```

Permite recuperar rapidamente o histórico de snapshots de um vídeo, do mais recente para o mais antigo.

---

## 6.5 `tag`

Catálogo global de tags encontradas nos metadados.

Campos:

```text
id
tag_text
```

### Constraint

```sql
UNIQUE (tag_text)
```

Evita cadastrar várias vezes a mesma tag.

---

## 6.6 `video_metadata_tag`

Relação N:N entre snapshots e tags.

```text
snapshot #100
  ├── ozempic
  ├── semaglutida
  └── emagrecimento
```

### PK composta

```sql
PRIMARY KEY (metadata_snapshot_id, tag_id)
```

Impede associar a mesma tag duas vezes ao mesmo snapshot.

### Índice adicional

```sql
(tag_id)
```

A PK já atende buscas iniciadas por `metadata_snapshot_id`; o índice em `tag_id` permite navegar no sentido inverso e descobrir quais snapshots contêm determinada tag.

---

# 7. Etapa 3 — Transcript Acquisition

## 7.1 `transcript`

Representa uma caption/transcrição adquirida e armazenada no S3.

No schema anterior as fontes permitidas eram:

```text
YOUTUBE_MANUAL
YOUTUBE_AUTOMATIC
```

Campos principais:

```text
id
video_id
source_type
language_code
file_format
acquisition_tool
acquisition_tool_version
acquired_at
s3_bucket
s3_key
size_bytes
```

A política histórica de arquivos armazenados e excluídos consta em [S3 Object Storage](architecture-s3-storage.md).

### FK

```text
video_id → video.id
```

### Deduplicação lógica

```sql
UNIQUE (video_id, source_type, language_code)
```

Essa constraint é essencial.

Se dez queries encontrarem o mesmo vídeo, o transcript não deve ser baixado dez vezes.

Exemplo:

```text
Query A ─┐
Query B ─┼──► video 829 ───► transcript 500
Query C ─┘
```

Para:

```text
video_id = 829
source_type = YOUTUBE_AUTOMATIC
language_code = pt-BR
```

só pode existir um registro.

Um vídeo ainda pode ter versões distintas válidas:

```text
video 829
  ├── YOUTUBE_MANUAL / pt-BR
  ├── YOUTUBE_AUTOMATIC / pt-BR
  └── YOUTUBE_MANUAL / en
```

### Deduplicação física no S3

```sql
UNIQUE (s3_bucket, s3_key)
```

Impede que a mesma localização física seja cadastrada mais de uma vez.

### Índice

Não é necessário criar outro índice apenas em `video_id`, porque a constraint:

```sql
UNIQUE (video_id, source_type, language_code)
```

já cria um índice cujo primeiro campo é `video_id`.

---

# 8. Etapa 4 — Content Eligibility Screening

## 8.1 `content_screening`

Representa uma execução do screening sobre um transcript.

Campos principais:

```text
id
pipeline_run_id
transcript_id
model_run_id
screening_version
decision
reason_code
reason
started_at
finished_at
created_at
```

Decisões possíveis:

```text
PASS
FAIL
UNCERTAIN
```

Exemplos:

```text
decision = FAIL
reason_code = NOT_PT_BR
```

ou:

```text
decision = FAIL
reason_code = OUT_OF_SCOPE
```

ou:

```text
decision = PASS
```

### FKs

```text
pipeline_run_id → pipeline_run.id
transcript_id   → transcript.id
model_run_id    → model_run.id
```

### Índices

```text
pipeline_run_id
(transcript_id, created_at DESC)
model_run_id
```

Não é necessário criar inicialmente um índice apenas em `decision`, pois `PASS`, `FAIL` e `UNCERTAIN` possuem baixa cardinalidade. Esse tipo de índice deve ser criado somente se o workload real justificar.

---

## 8.2 `content_screening_check`

Registra individualmente os checks realizados dentro de um screening.

Tipos atuais:

```text
LANGUAGE
TOPIC_RELEVANCE
```

Campos:

```text
id
screening_id
check_type
decision
score
detected_value
reason_code
reason
created_at
```

Exemplo:

```text
screening #829

LANGUAGE
  decision = PASS
  detected_value = pt-BR
  score = 0.98

TOPIC_RELEVANCE
  decision = PASS
  score = 0.91
```

### FK

```text
screening_id → content_screening.id
```

### Constraint

```sql
UNIQUE (screening_id, check_type)
```

Isso impede registrar dois checks `LANGUAGE` ou dois `TOPIC_RELEVANCE` dentro do mesmo screening.

A própria constraint já cria um índice cujo prefixo é `screening_id`, então não é necessário um índice separado apenas para essa FK.

---

# 10. Etapa 5 — Claim Extraction

## 10.1 `claim_extraction_run`

Representa uma execução do Claim Extractor.

Campos:

```text
id
pipeline_run_id
screening_id
model_run_id
status
error_message
started_at
finished_at
created_at
```

### FKs

```text
pipeline_run_id → pipeline_run.id
screening_id    → content_screening.id
model_run_id    → model_run.id
```

### Índices

```text
pipeline_run_id
screening_id
model_run_id
```

Permitem navegar eficientemente pelas execuções do pipeline, screenings e modelos.

---

## 10.2 `claim`

Cada claim extraída é armazenada como uma linha própria.

Campos:

```text
id
claim_extraction_run_id
claim_index
claim_text
source_start_char
source_end_char
created_at
```

Exemplo:

```text
claim_extraction_run #77
  ├── claim_index 0 → "Ozempic causa câncer"
  ├── claim_index 1 → "Semaglutida causa dependência"
  └── claim_index 2 → ...
```

### FK

```text
claim_extraction_run_id → claim_extraction_run.id
```

### Constraint

```sql
UNIQUE (claim_extraction_run_id, claim_index)
```

Mantém a ordem e impede duas claims de ocuparem a mesma posição dentro da mesma execução.

Essa `UNIQUE` já cobre consultas por `claim_extraction_run_id`, portanto um índice adicional apenas nessa coluna seria redundante.

### Rastreabilidade opcional

```text
source_start_char
source_end_char
```

podem apontar para a posição textual da claim no transcript original.

---

# 11. Etapa 6 — Claim Classification

## 11.1 `claim_classification_run`

Representa uma execução do classificador.

Campos:

```text
id
pipeline_run_id
model_run_id
status
error_message
started_at
finished_at
created_at
```

Isso permite executar vários classificadores sem sobrescrever resultados anteriores.

Exemplo:

```text
classification_run #10 → modelo A
classification_run #20 → modelo B
classification_run #30 → modelo C
```

### FKs

```text
pipeline_run_id → pipeline_run.id
model_run_id    → model_run.id
```

### Índices

```text
pipeline_run_id
model_run_id
```

---

## 11.2 `claim_classification`

Armazena a classificação individual de cada claim.

Campos:

```text
id
claim_classification_run_id
claim_id
label
confidence
explanation
created_at
```

Exemplo:

```text
claim #500
"Semaglutida causa câncer"

classification_run #20
label = ...
confidence = 0.94
```

`label` permanece como `TEXT` enquanto a taxonomia definitiva do PhD não estiver congelada.

### FKs

```text
claim_classification_run_id → claim_classification_run.id
claim_id                    → claim.id
```

### Constraint

```sql
UNIQUE (claim_classification_run_id, claim_id)
```

Impede que a mesma execução classifique a mesma claim mais de uma vez.

Essa constraint já cobre a FK `claim_classification_run_id`.

### Índice adicional

```sql
(claim_id)
```

É necessário porque o índice da `UNIQUE` começa por `claim_classification_run_id`, e queremos também consultar eficientemente todas as classificações existentes para uma determinada claim.

---

# 12. Estratégia final de índices

Os índices são divididos em três grupos.

## 12.1 Índices automáticos de PK/UNIQUE

Criados automaticamente pelo PostgreSQL.

Exemplos:

```text
video.id
video.youtube_video_id
search_result(search_run_id, video_id)
transcript(video_id, source_type, language_code)
transcript(s3_bucket, s3_key)
claim(claim_extraction_run_id, claim_index)
```

Não devem ser duplicados manualmente.

## 12.2 Índices para FKs não cobertas

Exemplos:

```text
search_result(video_id)
video_metadata_tag(tag_id)
content_screening(model_run_id)
claim_classification(claim_id)
```

São necessários porque o PostgreSQL não cria automaticamente índices no lado da FK.

## 12.3 Índices orientados a consultas

Exemplos:

```text
search_run(query_id, executed_at DESC)
video_metadata_snapshot(video_id, observed_at DESC)
content_screening(transcript_id, created_at DESC)
```

Esses índices refletem consultas naturais da aplicação, como recuperar o histórico mais recente de uma entidade.

Índices de baixa seletividade, por exemplo apenas em `decision`, não são criados antecipadamente sem evidência de que o workload se beneficia deles.

---

# 13. Estratégia de DELETE

A maior parte das entidades científicas usa `ON DELETE RESTRICT`.

Isso protege a proveniência dos experimentos e impede apagar acidentalmente um registro pai que já possui resultados associados.

Exemplo:

```text
video
  ↓
transcript
  ↓
screening
  ↓
claim extraction
```

O vídeo não deve ser apagado silenciosamente levando todo o histórico científico junto.

`CASCADE` é reservado principalmente para relações que não possuem significado independente do pai, como tabelas de associação ou detalhes internos.

Exemplos possíveis:

```text
search_run → search_result
metadata_snapshot → video_metadata_tag
content_screening → content_screening_check
```

---

## Armazenamento físico

Ver [S3 Object Storage](architecture-s3-storage.md).

# 15. Exemplo completo de fluxo (histórico; não é a ordem atual)

Suponha a query:

```text
"ozempic emagrecimento"
```

O fluxo no banco pode ser:

```text
search_query #1
        │
        ▼
search_run #10
        │
        ▼
search_result
posição = 3
        │
        ▼
video #829
youtube_video_id = "ABC..."
        │
        ├── video_metadata_snapshot #900
        │       ├── title
        │       ├── description
        │       ├── views
        │       └── tags
        │
        ▼
transcript #500
YOUTUBE_AUTOMATIC / pt-BR
        │
        ▼
content_screening #600
PASS
        │
        ├── LANGUAGE → PASS / pt-BR
        └── TOPIC_RELEVANCE → PASS
        │
        ▼
claim_extraction_run #700
        │
        ├── claim #701
        ├── claim #702
        └── claim #703
                │
                ▼
claim_classification
                ▲
                │
claim_classification_run #800
```

A partir de uma classificação final é possível navegar de volta até:

```text
classificação
    ↓
claim
    ↓
extração
    ↓
screening
    ↓
transcript
    ↓
vídeo
    ↓
metadata
    ↓
resultado da busca
    ↓
search run
    ↓
query
```

Essa cadeia ilustra a rastreabilidade proposta anteriormente; sua suficiência para auditoria e reprodutibilidade científica ainda não foi avaliada.

---

## Contratos de dados

**Status: TODO.** Os schemas do Claim Dataset e do Golden Dataset ainda não foram definidos. Revisar a persistência dos claims após a revisão científica e os experimentos de extração; revisar a classificação após a definição do protocolo de anotação. Os campos históricos acima não constituem contratos aprovados.

O desenho anterior ainda não contempla Whisper, agora oficial; ver [Transcription Methodology](../pipeline/04-transcription/transcription-methodology.md).

## Data Provenance and Auditability

**Status: TODO**

Revisar o schema PostgreSQL para avaliar se a estrutura proposta é suficiente para garantir a proveniência, rastreabilidade, auditoria e reprodutibilidade científica dos dados e das execuções da pipeline.
