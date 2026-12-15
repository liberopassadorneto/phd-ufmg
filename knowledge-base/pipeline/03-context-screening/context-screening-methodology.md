# Context Screening — Methodology

**Status:** etapa 3 oficial, anterior à transcrição Whisper.

## 3. Filtro semântico de contexto
**Responsáveis:** Luiz + Libero  
**Método:** LLM / AI com structured output

**Input**  
Vídeos aprovados no filtro de idioma.

**Processamento**  
Determinar se o vídeo pertence ao contexto de “canetinhas emagrecedoras”. Documentar modelo, versão, prompt, parâmetros, racional e base teórica.

**Output estruturado**  
**CONTEXTO** · **FORA_DE_CONTEXTO** · **UNKNOWN**

**Avaliação / métricas**  
Gold set humano + matriz de confusão, accuracy, precision, recall e macro-F1; analisar erros e casos UNKNOWN.

## Controle de fluxo e pendências

Somente vídeos classificados como `CONTEXTO` seguem para a [Transcrição](../04-transcription/transcription-methodology.md). A política para `UNKNOWN` (revisão, exclusão, reprocessamento etc.) não foi especificada nos D2. Não converter automaticamente em FAIL. O D2 não especifica quais dados do vídeo alimentam o filtro semântico antes do Whisper. Definir representação de entrada (sem pressupor a existência da transcrição da etapa 4), critérios, prompts e protocolo de validação. Registrar resultados e proveniência; o mapeamento ao schema anterior está pendente em [Data Architecture](../../architecture/architecture-postgresql-schema.md).
