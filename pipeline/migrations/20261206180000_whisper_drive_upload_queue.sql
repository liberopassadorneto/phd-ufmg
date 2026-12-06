-- migrate:up
CREATE TABLE phd_pipeline.whisper_drive_upload_queue (
    transcript_id BIGINT PRIMARY KEY
        REFERENCES phd_pipeline.whisper_transcript(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- migrate:down
DROP TABLE phd_pipeline.whisper_drive_upload_queue;
