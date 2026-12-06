# Architecture — S3 Object Storage

**Status:** política histórica de `phd_pipeline_steps.md` e `phd_schema_explicado.md`; requer adaptação ao Whisper oficial. Não existe nova política física aprovada nas fontes.

## Responsabilidade

O desenho anterior armazena somente o arquivo de transcript/caption efetivamente utilizado. O PostgreSQL conserva os metadados e referências; a aplicação realiza downloads e uploads. Não armazenar, segundo a política anterior: JSON bruto da YouTube Data API, vídeo, áudio, cópias TXT/SRT/JSON do mesmo transcript ou SHA/checksum calculado manualmente pela pipeline. A regra para áudio temporário e eventual retenção na etapa Whisper ainda deve ser definida.

## Armazenamento físico dos transcripts

O caminho conceitual indicado em `phd_pipeline_steps.md`:

```text
youtube/transcripts/{video_internal_id}/
  manual/{language_code}/{transcript_id}.{ext}
  automatic/{language_code}/{transcript_id}.{ext}
```

Exemplo: `s3://phd-ufmg/youtube/transcripts/829/automatic/pt-BR/123.vtt`.

O S3 não é uma segunda base de dados. As regras de armazenamento e unicidade estão na seção da tabela `transcript`.


## Integração e pendências

Os campos, constraints de identidade e localização estão definidos no [schema PostgreSQL](architecture-postgresql-schema.md), evitando duplicar o contrato relacional. O caminho acima só representa as fontes antigas. Definir formato, identificação da versão de transcrição Whisper, caminhos e retenção antes de implementar. Ver [Transcription Methodology](../pipeline/04-transcription/transcription-methodology.md).
