# YouTube Corpus Acquisition

**Status:** etapa 1 oficial. Query Definition está incorporada à busca, não é uma etapa independente.

## 1. Busca de vídeos no YouTube
**Responsável:** Luiz  
**Ferramenta:** YouTube Data API v3 (API oficial)

**Input**  
Queries A/B/C, palavras-chave, strings e parâmetros de busca.

**Processamento**  
Definir a estratégia de construção das queries e justificar por que cada query foi utilizada com base na literatura/metodologia.

**Output**  
Lista de vídeos candidatos + IDs + metadados + quantidade recuperada por query.

**Avaliação / registro**  
Cobertura e rendimento por query, duplicatas, critérios de inclusão/exclusão e reprodutibilidade da busca.

## Construção de queries — detalhamento anterior compatível

### Objetivo

Definir as consultas que serão utilizadas para localizar vídeos potencialmente relacionados ao tema de pesquisa.

As queries devem representar diferentes formas pelas quais o tema de interesse pode aparecer no YouTube.

Exemplos:

```text
canetinhas emagrecedoras
ozempic emagrecimento
semaglutida emagrece
```

### Procedimento

Nesta etapa são definidos:

- os termos de busca;
- combinações de termos;
- possíveis variações linguísticas;
- critérios utilizados para compor o conjunto de queries.

As queries devem ser documentadas para que o processo de recuperação dos vídeos possa ser reproduzido posteriormente.

### Saída

Um conjunto de queries que será utilizado na etapa de busca.


## Metadados e procedimento de recuperação

### Objetivo

Utilizar as queries definidas anteriormente para recuperar vídeos candidatos no YouTube e coletar os metadados necessários para caracterizar cada vídeo.

### Fonte

A busca é realizada utilizando a **YouTube Data API oficial**.

### Procedimento

Cada query é executada separadamente.

Para cada resultado são obtidos os vídeos retornados pela busca.

Um mesmo vídeo pode aparecer:

- em diferentes queries;
- em diferentes execuções da mesma query;
- em diferentes posições nos resultados.

Essas ocorrências não devem ser tratadas como vídeos diferentes.

### Metadados coletados

Entre os metadados relevantes estão:

- identificador do vídeo no YouTube;
- título;
- descrição;
- canal;
- data de publicação;
- duração;
- idioma disponibilizado pela plataforma;
- idioma de áudio, quando disponível;
- categoria;
- status do vídeo;
- número de visualizações;
- número de curtidas;
- número de comentários;
- tags associadas ao vídeo.

### Objetivo metodológico

A busca deve priorizar a recuperação de vídeos potencialmente relevantes.

A presença de um vídeo nos resultados da busca **não significa que ele será automaticamente incluído no corpus final**.

A avaliação de elegibilidade acontece posteriormente.

### Saída

Um conjunto de vídeos candidatos, acompanhados de seus metadados e da informação sobre quais queries os recuperaram.

---


## Regras operacionais de recuperação

Registrar parâmetros efetivos (ordenação, região, idioma de relevância, intervalo de publicação, quantidade de resultados e parâmetros adicionais), posição de cada vídeo por busca e snapshots de metadados. Não duplicar a identidade do vídeo por query. Para persistência, ver [Data Architecture](../../architecture/architecture-postgresql-schema.md). O próximo passo é [Language Screening](../02-language-screening/language-screening-methodology.md).
