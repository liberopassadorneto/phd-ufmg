import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import gc
import time
from collections import Counter
from importlib.metadata import version
import torch
import whisper
import db
import drive_upload
from config import MODELO_IDIOMA, MODELO_MEDIUM
from db import conectar, descartar_video, registrar_transcricao, videos_pendentes
from idioma import analisar_inicio, so_musica
from s3_audios import BUCKET_AUDIOS, cliente_s3, iter_mp3, achar_mp3
from transcricao import (
    obter_duracao_audio,
    transcrever_whisper,
)

BUCKET_TRANSCRICOES = "youtube-transcripts"
PREFIXO_TRANSCRICOES = "whisper/"
PASTA_TEMP = "audios_temp"
LIMITE = None          # vídeos analisados (transcritos ou não); None = todos
MODEL_VERSION = f"{version('openai-whisper')}/{MODELO_MEDIUM}"
CAMINHO_SEM_AUDIO = "sem_audio.txt"

def main():
    print("\n=========== PREPARANDO CONEXÃO ============\n")

    s3 = cliente_s3()
    conn = conectar()
    os.makedirs(PASTA_TEMP, exist_ok=True)

    for transcript_id, youtube_id, bucket, key in db.pending_drive_uploads(conn):
        try:
            drive_upload.upload_transcript(
                conn, s3, transcript_id, youtube_id, bucket, key
            )
            print(f"{youtube_id}: pending Google Drive upload completed")
        except Exception as error:
            conn.rollback()
            print(f"{youtube_id}: Google Drive upload remains pending: {error}")

    pendentes = videos_pendentes(conn)

    print(f"{len(pendentes)} vídeos elegíveis sem transcrição!")

    modelo = whisper.load_model(MODELO_MEDIUM)
    analisados = 0
    resumo = Counter()

    print("\n=========== PARA CADA AUDIO NÃO TRANSCRITO... ============\n")

    try:
        for n, (youtube_id, (video_id, snapshot_id, decisao, idioma_anterior)) in enumerate(pendentes.items(), 1):
            if n % 500 == 0:
                print(f"\n... {n} de {len(pendentes)} vídeos conferidos\n")

            if LIMITE and analisados >= LIMITE:
                break

            key = achar_mp3(s3, youtube_id)
            temp = f"{PASTA_TEMP}/{youtube_id}.mp3"
            try:
                print(f"\nBaixando {youtube_id} (filtro anterior: {decisao})...\n")
                s3.download_file(BUCKET_AUDIOS, key, temp)

                # Transcreve
                duracao = obter_duracao_audio(temp)
                inicio = time.time()
                texto_final = transcrever_whisper(temp, modelo)
                tempo = time.time() - inicio
                if texto_final is None:
                    print(f"\nFALHOU em {youtube_id}, não será salvo\n")
                    continue

                corpo = texto_final.encode("utf-8")
                bucket_key = f"{PREFIXO_TRANSCRICOES}{youtube_id}.txt"
                s3.put_object(Bucket=BUCKET_TRANSCRICOES, Key=bucket_key,
                              Body=corpo, ContentType="text/plain; charset=utf-8")
                transcript_id = registrar_transcricao(
                    conn, video_id, MODEL_VERSION, round(tempo, 2),
                    BUCKET_TRANSCRICOES, bucket_key, len(corpo)
                )
                drive_upload.upload_transcript(
                    conn, s3, transcript_id, youtube_id,
                    BUCKET_TRANSCRICOES, bucket_key
                )
                resumo["transcrito"] += 1
                analisados += 1
                print(f"{youtube_id}: {tempo:.1f}s para {duracao:.1f}s de áudio.\n\n Salvo!!!")
                print("--------------------------------------------------------------------------------------------")
            except Exception as e:
                conn.rollback()
                print(f"\nErro em {youtube_id}: {e}\n")
            finally:
                if os.path.exists(temp):
                    os.remove(temp)
    finally:
        print("\nResumo:", dict(resumo))
        conn.close()
        del modelo
        gc.collect()
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
