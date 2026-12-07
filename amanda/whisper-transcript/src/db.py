import os
import psycopg2


def conectar():
    return psycopg2.connect(
        host="127.0.0.1",
        port=15432,                                         # porta do túnel
        dbname=os.environ.get("POSTGRES_DB", "phd_ufmg"),
        user=os.environ.get("POSTGRES_USER", "phd_ufmg"),
        password=os.environ["POSTGRES_PASSWORD"],
    )


def videos_pendentes(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT v.youtube_video_id, v.id, s.id,
                   s.language_prefilter_decision::text, s.default_language
            FROM phd_pipeline.video v
            LEFT JOIN phd_pipeline.whisper_transcript t ON t.video_id = v.id
            LEFT JOIN LATERAL (
                SELECT id, language_prefilter_decision, default_language,
                       duration_seconds, has_query_in_metadata
                FROM phd_pipeline.video_metadata_snapshot
                WHERE video_id = v.id
                ORDER BY observed_at DESC
                LIMIT 1
            ) s ON true
            WHERE t.id IS NULL
              AND s.duration_seconds > 0
              AND s.language_prefilter_decision::text = 'KEEP'
              AND s.has_query_in_metadata IS TRUE
              AND EXISTS (
                  SELECT 1
                  FROM phd_pipeline.extraction e
                  WHERE e.video_id = v.id
              )
            ORDER BY s.duration_seconds ASC NULLS LAST, v.id
        """)
        # ORDER BY s.duration_seconds ASC NULLS LAST, v.id
        return {yt: (vid, snap, dec, lang)
                for yt, vid, snap, dec, lang in cur.fetchall()}


def descartar_video(conn, snapshot_id, idioma=None):
    if snapshot_id is None:
        return                      # vídeo sem snapshot: não há o que atualizar
    with conn.cursor() as cur:
        if idioma:
            cur.execute("""
                UPDATE phd_pipeline.video_metadata_snapshot
                SET default_language = %s, language_prefilter_decision = 'DISCARD'
                WHERE id = %s
            """, (idioma, snapshot_id))
        else:
            cur.execute("""
                UPDATE phd_pipeline.video_metadata_snapshot
                SET language_prefilter_decision = 'DISCARD'
                WHERE id = %s
            """, (snapshot_id,))
    conn.commit()


def registrar_transcricao(conn, video_id, model_version, segundos,
                          bucket, bucket_key, size_bytes):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO phd_pipeline.whisper_transcript 
                (video_id, file_format, model_version, transcription_seconds,
                 s3_bucket, bucket_key, size_bytes)
            VALUES (%s, 'txt', %s, %s, %s, %s, %s)
            ON CONFLICT (video_id) DO NOTHING
            RETURNING id
        """, (video_id, model_version, segundos, bucket, bucket_key, size_bytes))
        row = cur.fetchone()
        if row is None:
            raise ValueError(f"Transcript already exists for video {video_id}")
        transcript_id = row[0]
        cur.execute("""
            INSERT INTO phd_pipeline.whisper_drive_upload_queue (transcript_id)
            VALUES (%s)
        """, (transcript_id,))
    conn.commit()
    return transcript_id


def pending_drive_uploads(conn):
    """Return queued S3 transcripts awaiting their Google Drive copy."""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT t.id, v.youtube_video_id, t.s3_bucket, t.bucket_key
            FROM phd_pipeline.whisper_drive_upload_queue q
            JOIN phd_pipeline.whisper_transcript t ON t.id = q.transcript_id
            JOIN phd_pipeline.video v ON v.id = t.video_id
            ORDER BY q.created_at, t.id
        """)
        return cur.fetchall()


def complete_drive_upload(conn, transcript_id, drive_path):
    """Save the Drive location and remove the pending upload atomically.

    Args:
        conn: PostgreSQL connection used to update the transcript.
        transcript_id: Database identifier of the transcript.
        drive_path: Full rclone path of the uploaded file.

    Raises:
        LookupError: The transcript no longer exists.
    """
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO phd_pipeline.drive_file (drive_path) VALUES (%s)
            ON CONFLICT (drive_path) DO UPDATE SET drive_path = EXCLUDED.drive_path
            RETURNING id
        """, (drive_path,))
        drive_file_id = cur.fetchone()[0]
        cur.execute("""
            UPDATE phd_pipeline.whisper_transcript SET drive_file_id = %s
            WHERE id = %s
        """, (drive_file_id, transcript_id))
        if cur.rowcount != 1:
            raise LookupError(f"Transcript {transcript_id} no longer exists")
        cur.execute("""
            DELETE FROM phd_pipeline.whisper_drive_upload_queue
            WHERE transcript_id = %s
        """, (transcript_id,))
    conn.commit()
