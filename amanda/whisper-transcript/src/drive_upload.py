"""Copy queued Whisper transcripts from S3 to Google Drive."""

import os
import subprocess
import tempfile

import db


def upload_transcript(conn, s3, transcript_id, youtube_id, bucket, key):
    """Copy an S3 transcript to Drive and persist its location.

    Args:
        conn: PostgreSQL connection used to complete the queued upload.
        s3: Configured S3 client.
        transcript_id: Database identifier of the transcript.
        youtube_id: YouTube video identifier used in the Drive filename.
        bucket: Source S3 bucket.
        key: Source object key.
    """
    destination = os.environ.get("DRIVE_OUTPUT_DESTINATION", "phd-drive:phd-ufmg")
    drive_path = (
        f"{destination.rstrip('/')}/amanda/whisper-transcript/"
        f"transcricoes/{youtube_id}.txt"
    )
    with tempfile.TemporaryDirectory(prefix="whisper-drive-") as directory:
        local_path = os.path.join(directory, "transcript.txt")
        s3.download_file(bucket, key, local_path)
        subprocess.run(
            [
                "rclone", "copyto", local_path, drive_path,
                "--contimeout", "30s", "--timeout", "5m", "--retries", "3",
            ],
            check=True,
            timeout=1800,
        )
    db.complete_drive_upload(conn, transcript_id, drive_path)
