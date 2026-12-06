-- Query-context screening result from the ytcollector temporal analysis.

-- migrate:up
ALTER TABLE phd_pipeline.video_metadata_snapshot
    -- NULL means the snapshot has not been evaluated.
    ADD COLUMN has_query_in_metadata BOOLEAN;

-- migrate:down
ALTER TABLE phd_pipeline.video_metadata_snapshot
    DROP COLUMN has_query_in_metadata;
