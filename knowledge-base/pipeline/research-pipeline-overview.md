# Research Pipeline — PhD UFMG

**Status:** fluxo oficial conforme os diagramas atualizados [`research-pipeline-detailed.d2`](research-pipeline-detailed.d2) (detalhado) e [`research-pipeline-simplified.d2`](research-pipeline-simplified.d2) (resumido). Os diagramas foram ajustados para refletir a decisão posterior de ampliar a etapa 6 para classificação humana e por LLM. As propostas antigas são subordinadas ao fluxo atualizado. A confirmação do fluxo não significa que parâmetros e protocolos experimentais já tenham sido definidos.

## Escopo

Pesquisa sobre desinformação relacionada a GLP-1 / “canetinhas emagrecedoras”, a partir de vídeos do YouTube. O resultado final é um dataset de vídeos selecionados, metadados, transcrições, claims, rótulos humanos, classificações por LLM e informações de proveniência a definir, destinado à análise, treinamento e avaliação.

## Fluxo e documentos responsáveis

| Etapa | Responsável | Entrada → saída | Documento de referência |
|---|---|---|---|
| 1. Busca de vídeos no YouTube | Luiz | Queries → candidatos + metadados | [Aquisição](01-youtube-search/youtube-search-methodology.md) |
| 2. Filtro determinístico de idioma — PT-BR | Gabriel | Candidatos → PT-BR / INDETERMINADO / OUTRO | [Language Screening](02-language-screening/language-screening-methodology.md) |
| 3. Filtro semântico de contexto | Luiz + Libero | Vídeos PT-BR → CONTEXTO / FORA_DE_CONTEXTO / UNKNOWN | [Context Screening](03-context-screening/context-screening-methodology.md) |
| 4. Transcrição dos vídeos | Amanda | Áudio dos vídeos em contexto → transcrição Whisper | [Transcrição](04-transcription/transcription-methodology.md) |
| 5. Claim Extraction | Libero | Transcrições → claims atômicos e decontextualizados | [Extração](05-claim-extraction/claim-extraction-methodology.md) |
| 6. Claim Classification (Human + LLM) | Libero (responsável); especialistas da saúde (anotadores) | Claims → referência humana → classificação por LLM | [Classificação](06-claim-classification/claim-classification-methodology.md) |

Somente vídeos PT-BR seguem da etapa 2 para a etapa 3; somente vídeos em contexto seguem da etapa 3 para a etapa 4. O tratamento dos casos indeterminados e UNKNOWN ainda requer protocolo. A etapa 4 é a transcrição oficial, não um TODO experimental. A etapa 6 inclui anotação humana e classificação por LLM; a anotação humana fornece a referência. O método de treinamento e inferência ainda será definido.

## Requisitos metodológicos transversais

Para **cada etapa**, documentar:

- racional científico e embasamento teórico;
- algoritmo/modelo, versão e parâmetros;
- critérios de inclusão/exclusão e tratamento de incerteza;
- input → processamento → output;
- métricas de qualidade/eficácia e protocolo de validação;
- artefatos necessários para reprodutibilidade.

## Documentos transversais

- [PostgreSQL Schema](../architecture/architecture-postgresql-schema.md) e [S3 Storage](../architecture/architecture-s3-storage.md).
- [Scientific References](../literature/literature-scientific-references.md).
