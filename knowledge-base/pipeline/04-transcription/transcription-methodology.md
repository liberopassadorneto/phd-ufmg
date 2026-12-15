# Transcript Methodology — Whisper

**Status:** etapa 4 oficial. A decisão anterior de usar legendas YouTube como fonte principal foi substituída pelo fluxo atual.

## 4. Transcrição dos vídeos
**Responsável:** Amanda  
**Ferramenta:** OpenAI Whisper (Radford et al., 2023; ver [Scientific References](../../literature/literature-scientific-references.md)).

**Input**  
Áudio dos vídeos da Etapa 3, obtido via yt-dlp.

**Processamento**  
Definir modelo Whisper, versão, parâmetros e protocolo. Justificar cientificamente o Whisper versus legendas automáticas ou transcrições fornecidas no YouTube.

**Output**  
Transcrição normalizada do vídeo (e timestamps, se preservados no protocolo).

**Avaliação**  
Definir protocolo de qualidade da transcrição e métricas apropriadas para uma amostra de referência.

## Comparação com legendas do YouTube

O D2 exige justificativa científica do Whisper versus legendas automáticas ou fornecidas no YouTube. Os documentos anteriores propõem uma comparação experimental com legendas `YOUTUBE_MANUAL` e `YOUTUBE_AUTOMATIC`, adquiridas via `yt-dlp`. Essa comparação é um desenho possível de avaliação, não uma etapa extra obrigatória nem um resultado validado.

Pontos a definir, preservados da proposta anterior:

- modelo, versão, parâmetros e método de produção de transcrições;
- amostra e referência de qualidade (possível Gold Transcript);
- métricas e protocolo de comparação;
- política de seleção e impacto downstream em extração e classificação;
- preservação de timestamps e normalização;
- proveniência e formato de armazenamento.

Não há métricas numéricas, modelo Whisper escolhido ou política de armazenamento do áudio nos diagramas. O schema anterior não possui suporte explícito à nova fonte Whisper; ver [Data Architecture](../../architecture/architecture-postgresql-schema.md). Saída destinada à [Claim Extraction](../05-claim-extraction/claim-extraction-methodology.md).
