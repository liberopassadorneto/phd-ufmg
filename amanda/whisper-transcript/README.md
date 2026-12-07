# Transcrições Whisper

Esse codigo pode ser separado em 5 partes:

Transcrição: a partir de um audio retorna a transcrição. Os audios inicialemnte precisam estar em uma pasta "audios" (alterar depois de implementar o banco). 

Legendas: faz a limpeza e carregamento de legendas .srt e comparação com o Whisper.

Métricas: levanta métricas de comparação entre textos: WER, CER e similaridade semântica (usado para comparar modelos e legendas).

Idioma: detecta o idioma de um áudio usando só os primeiros 30s de cada áudio.

Análise: faz testes e gera gráficos para comparação.


## Como funciona

1. **Transcrição** (`transcricao.py`): transcreve cada `.mp3` com `large-v1` e `medium`. Cada resultado é gravado na hora em um `.jsonl`; se a execução for interrompida, ao rodar de novo ela retoma de onde parou.
2. **Métricas** (`metricas.py`): compara dois textos por WER, CER e similaridade semântica (cosseno entre embeddings, com textos longos divididos em chunks de 80 palavras).
3. **Legendas** (`legendas.py`): converte os `.srt` em texto corrido (guardando backup do original) e compara cada legenda com as duas transcrições.
4. **Idioma** (`idioma.py`): detecta o idioma pelos primeiros 30 s de cada áudio com o modelo `tiny` e lista os casos suspeitos (não-pt ou confiança < 0,95).
5. **Análise** (`analise.py`): resumos estatísticos, piores casos, tempos de processamento, gráficos e teste de Wilcoxon (WER large × medium).
6. **Orquestração** (`main.py`): executa tudo em sequência. Caminhos e parâmetros ficam em `config.py`.


## Requisitos

- Python 3.10+
- `ffmpeg` instalado no sistema 
- GPU com CUDA

```bash
pip install -r requirements.txt
```

## Como executar

```bash
python main.py
```


## Observações

- Para refazer uma transcrição, apague o `.jsonl` correspondente (ou a linha do áudio).
- WER/CER muito altos (ex.: 35) costumam vir de áudios com música/sem fala, em que um modelo gera quase nada e o outro alucina texto. Veja `piores_casos` e a detecção de idioma antes de interpretar as médias; a mediana é mais robusta que a média.

## S3 and Google Drive storage

`src/main_s3.py` reads audio from S3 and writes each new transcript to
`youtube-transcripts/whisper/<youtube_id>.txt` before copying it to Google
Drive. The `whisper_transcript` record retains both the S3 location and the
associated `drive_file` location.

Before running the pipeline, apply the database migrations and configure `rclone`
with access to Google Drive. `DRIVE_OUTPUT_DESTINATION` defaults to
`phd-drive:phd-ufmg`; transcript copies are stored under
`amanda/whisper-transcript/transcricoes/<youtube_id>.txt` within that remote.
The existing database and S3 credentials and SSH tunnel remain necessary.

If a Drive upload fails, the S3 transcript and a database queue entry remain
available. The next run retries queued uploads directly from S3 before processing
new audio. A transcript is reported as complete only after its Drive location
has been saved. Existing transcript records are not added to the upload queue.
