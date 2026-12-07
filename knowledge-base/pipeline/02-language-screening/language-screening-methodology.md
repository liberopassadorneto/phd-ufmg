# Language Screening — Methodology

**Status:** etapa 2 oficial, anterior à transcrição Whisper.

## 2. Filtro determinístico de idioma — PT-BR
**Responsável:** Gabriel  
**Ferramenta:** yt-dlp + algoritmo determinístico de filtragem

**Input**  
Todos os vídeos candidatos da Etapa 1.

**Processamento**  
Aplicar regras determinísticas, explicitamente documentadas, para classificar o idioma do vídeo.

**Output estruturado**  
**PT-BR** · **INDETERMINADO** · **OUTRO**

**Avaliação / métricas**  
% PT-BR, % indeterminado, % outros idiomas e eficácia do algoritmo frente a uma amostra validada manualmente.

## Controle de fluxo e pendências

Somente vídeos PT-BR seguem para o [filtro semântico de contexto](../03-context-screening/context-screening-methodology.md). A política para `INDETERMINADO` (revisão, exclusão, reprocessamento etc.) não foi especificada nos D2. Não converter automaticamente em FAIL. Documentar algoritmo determinístico, regras, parâmetros, critérios e protocolo de validação. A lógica de controle deve ficar na aplicação e os resultados e a proveniência devem ser registrados. O mapeamento ao schema anterior está pendente em [Data Architecture](../../architecture/architecture-postgresql-schema.md).
