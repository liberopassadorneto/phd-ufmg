import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import gc
import sys
import time
from collections import Counter
from importlib.metadata import version
import torch
import whisper
from config import MODELO_IDIOMA, MODELO_MEDIUM
from db import conectar, registrar_transcricao, videos_pendentes, registrar_idioma
from idioma import analisar_inicio, so_musica
from s3_audios import BUCKET_AUDIOS, cliente_s3, achar_mp3
from transcricao import obter_duracao_audio, transcrever_whisper

BUCKET_TRANSCRICOES = "youtube-transcripts"
PREFIXO_TRANSCRICOES = "whisper/"
PASTA_TEMP = "audios_temp"
IDIOMA_ACEITO = "pt"
IDIOMA_MUSICA = "music"   
LIMITE = 5             
MODEL_VERSION = f"{version('openai-whisper')}/{MODELO_MEDIUM}"

def detectar_idioma(caminho_audio, modelo_idioma):
    """Retorna (idioma, confianca). Áudio só de música vira IDIOMA_MUSICA,
    tratado como qualquer idioma diferente de pt."""
    idioma, confianca, texto = analisar_inicio(caminho_audio, modelo_idioma)
    if so_musica(texto):
        idioma = IDIOMA_MUSICA
    return idioma, confianca


def auditar_transcricoes(conn, s3, modelo_idioma):
    """Uso único: confere o idioma de todas as transcrições já feitas e apaga
    (do bucket e da whisper_transcript) as que não são pt ou são só música.
    Ao final imprime o resumo e retorna."""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT t.id, t.video_id, v.youtube_video_id, t.s3_bucket, t.bucket_key,
                   d.language
            FROM phd_pipeline.whisper_transcript t
            JOIN phd_pipeline.video v ON v.id = t.video_id
            LEFT JOIN phd_pipeline.whisper_language_detection d ON d.video_id = t.video_id
            WHERE d.video_id IS NULL OR d.language <> %s
            ORDER BY t.id
        """, (IDIOMA_ACEITO,))
        alvos = cur.fetchall()

    print(f"{len(alvos)} transcrições para verificar.\n")
    apagados, sem_audio, erros = [], [], []
    ok = 0

    for n, (transcript_id, video_id, youtube_id, bucket, key, idioma_salvo) in enumerate(alvos, 1):
        temp = f"{PASTA_TEMP}/{youtube_id}.mp3"
        try:
            if idioma_salvo is not None:
                # já detectado antes (ficou pendente de apagar): não precisa baixar de novo
                idioma = idioma_salvo
            else:
                chave_audio = achar_mp3(s3, youtube_id)
                if chave_audio is None:
                    sem_audio.append(youtube_id)
                    print(f"[{n}/{len(alvos)}] {youtube_id}: mp3 não encontrado, mantido")
                    continue
                s3.download_file(BUCKET_AUDIOS, chave_audio, temp)
                idioma, confianca = detectar_idioma(temp, modelo_idioma)
                registrar_idioma(conn, video_id, idioma, confianca)

            if idioma == IDIOMA_ACEITO:
                ok += 1
                print(f"[{n}/{len(alvos)}] {youtube_id}: pt, mantido")
                continue

            # apaga a linha e o objeto; só confirma se os dois deram certo
            with conn.cursor() as cur:
                cur.execute("DELETE FROM phd_pipeline.whisper_transcript WHERE id = %s",
                            (transcript_id,))
            s3.delete_object(Bucket=bucket, Key=key)
            conn.commit()
            apagados.append((youtube_id, idioma))
            print(f"[{n}/{len(alvos)}] {youtube_id}: {idioma}, APAGADO")
        except Exception as e:
            conn.rollback()
            erros.append((youtube_id, str(e)))
            print(f"[{n}/{len(alvos)}] {youtube_id}: erro: {e}")
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    print("\n=========== RESUMO DA AUDITORIA ============")
    print(f"Verificadas: {len(alvos)} | mantidas (pt): {ok} | "
          f"apagadas: {len(apagados)} | sem áudio: {len(sem_audio)} | erros: {len(erros)}")
    if apagados:
        print("\nApagadas (youtube_id, motivo):")
        for yt, motivo in apagados:
            print(f"  {yt}  {motivo}")
    if sem_audio:
        print(f"\nSem mp3 no bucket (não verificadas): {sem_audio}")
    if erros:
        print("\nErros:")
        for yt, msg in erros:
            print(f"  {yt}: {msg}")


def main():
    print("\n=========== PREPARANDO CONEXÃO ============\n")

    s3 = cliente_s3()
    conn = conectar()
    os.makedirs(PASTA_TEMP, exist_ok=True)

    modelo_idioma = whisper.load_model(MODELO_IDIOMA)

    # Uso único: python main_s3.py --auditar
    if "--auditar" in sys.argv:
        try:
            auditar_transcricoes(conn, s3, modelo_idioma)
        finally:
            conn.close()
            del modelo_idioma
            gc.collect()
            torch.cuda.empty_cache()
        return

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
            if key is None:
                resumo["sem_audio"] += 1
                print(f"{youtube_id}: mp3 não encontrado no bucket, pulando")
                continue

            temp = f"{PASTA_TEMP}/{youtube_id}.mp3"
            try:
                print(f"\nBaixando {youtube_id} (filtro anterior: {decisao})...\n")
                s3.download_file(BUCKET_AUDIOS, key, temp)

                idioma, confianca = detectar_idioma(temp, modelo_idioma)
                registrar_idioma(conn, video_id, idioma, confianca)
                print(f"{youtube_id}: idioma={idioma} ({confianca:.2f})")

                if idioma != IDIOMA_ACEITO:  
                    resumo["musica" if idioma == IDIOMA_MUSICA else "idioma"] += 1
                    analisados += 1
                    print(f"{youtube_id}: não transcrito ({idioma})")
                    continue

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
                registrar_transcricao(conn, video_id, MODEL_VERSION, round(tempo, 2),
                                      BUCKET_TRANSCRICOES, bucket_key, len(corpo))
                resumo["transcrito"] += 1
                analisados += 1
                print(f"{youtube_id}: {tempo:.1f}s para {duracao:.1f}s de áudio.\n\n Salvo!!!")
                print("-" * 92)
            except Exception as e:
                conn.rollback()
                print(f"\nErro em {youtube_id}: {e}\n")
            finally:
                if os.path.exists(temp):
                    os.remove(temp)
    finally:
        print("\nResumo:", dict(resumo))
        conn.close()
        del modelo, modelo_idioma
        gc.collect()
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()