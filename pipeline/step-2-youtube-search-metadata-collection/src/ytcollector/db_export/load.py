"""Carga das linhas de `ytcollector.db_export.rows` no PostgreSQL do pipeline.

Tudo acontece numa única transação:

1. confere se as tabelas, as colunas (inclusive as das migrations do coletor) e
   os rótulos dos enums existem, e para antes de gravar se algo faltar;
2. carrega as linhas em tabelas temporárias com COPY;
3. grava em cada tabela do pipeline com INSERT ... SELECT, pulando o que já existe.

Rodar de novo não duplica nada: o `pipeline_run` da coleta é achado pelo
`collection_id` em `configuration`, cada `search_run` pelo `search_id` do ledger,
cada vídeo pelo ID do YouTube e cada snapshot por (vídeo, `observed_at`). Nos
snapshots que já existem, só as colunas das migrations são atualizadas, porque o
pré-filtro de idioma e o filtro de contexto podem ser recalibrados e reexportados.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Iterable, Sequence

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from ytcollector.db_export.rows import SOURCE, ExportRows

logger = logging.getLogger("ytcollector.db_export")

COLLECTION_FIELDS_MIGRATION = "db/migrations/20261110180000_add_collection_fields_to_video_metadata_snapshot.sql"
CONTEXT_FILTER_MIGRATION = "db/migrations/20261128120000_add_has_query_in_metadata_to_video_metadata_snapshot.sql"

# Colunas que cada migration do coletor acrescenta a video_metadata_snapshot.
MIGRATION_FILE_COLUMNS: dict[str, frozenset[str]] = {
    COLLECTION_FIELDS_MIGRATION: frozenset(
        {"video_format", "has_caption", "language_prefilter_decision", "language_prefilter_p_pt"}
    ),
    CONTEXT_FILTER_MIGRATION: frozenset({"has_query_in_metadata"}),
}
MIGRATION_COLUMNS = frozenset().union(*MIGRATION_FILE_COLUMNS.values())
REQUIRED_COLUMNS: dict[str, frozenset[str]] = {
    "pipeline_run": frozenset(
        {"id", "pipeline_version", "git_commit", "configuration", "status", "started_at", "finished_at"}
    ),
    "search_query": frozenset({"id", "query_text", "is_active"}),
    "search_run": frozenset(
        {
            "id",
            "pipeline_run_id",
            "query_id",
            "executed_at",
            "order_by",
            "region_code",
            "relevance_language",
            "published_after",
            "published_before",
            "max_results",
            "additional_parameters",
            "status",
            "error_message",
        }
    ),
    "video": frozenset({"id", "youtube_video_id", "first_discovered_at"}),
    "search_result": frozenset({"search_run_id", "video_id", "result_position", "retrieved_at"}),
    "video_metadata_snapshot": frozenset(
        {
            "id",
            "video_id",
            "observed_at",
            "youtube_channel_id",
            "channel_title",
            "published_at",
            "title",
            "description",
            "youtube_category_id",
            "duration_seconds",
            "live_status",
            "default_language",
            "default_audio_language",
            "view_count",
            "like_count",
            "comment_count",
        }
    )
    | MIGRATION_COLUMNS,
    "tag": frozenset({"id", "tag_text"}),
    "video_metadata_tag": frozenset({"metadata_snapshot_id", "tag_id"}),
}
REQUIRED_ENUM_LABELS: dict[str, frozenset[str]] = {
    "run_status_enum": frozenset({"SUCCEEDED"}),
    "video_format_enum": frozenset({"SHORT", "RV", "UNKNOWN"}),
    "language_prefilter_decision_enum": frozenset({"KEEP", "DISCARD"}),
}
MIGRATION_ENUMS = frozenset({"video_format_enum", "language_prefilter_decision_enum"})

SNAPSHOT_COLUMNS = (
    "youtube_video_id",
    "observed_at",
    "youtube_channel_id",
    "channel_title",
    "published_at",
    "title",
    "description",
    "youtube_category_id",
    "duration_seconds",
    "live_status",
    "default_language",
    "default_audio_language",
    "view_count",
    "like_count",
    "comment_count",
    "video_format",
    "has_caption",
    "language_prefilter_decision",
    "language_prefilter_p_pt",
    "has_query_in_metadata",
)

_STAGING_DDL = """
CREATE TEMP TABLE stg_search_run (
    search_id TEXT PRIMARY KEY,
    query_text TEXT NOT NULL,
    executed_at TIMESTAMPTZ NOT NULL,
    order_by TEXT,
    region_code TEXT,
    relevance_language TEXT,
    published_after TIMESTAMPTZ,
    published_before TIMESTAMPTZ,
    max_results INTEGER,
    additional_parameters JSONB
) ON COMMIT DROP;

CREATE TEMP TABLE stg_search_result (
    search_id TEXT NOT NULL,
    youtube_video_id TEXT NOT NULL,
    result_position INTEGER NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL
) ON COMMIT DROP;

CREATE TEMP TABLE stg_video (
    youtube_video_id TEXT PRIMARY KEY,
    first_discovered_at TIMESTAMPTZ NOT NULL
) ON COMMIT DROP;

CREATE TEMP TABLE stg_snapshot (
    youtube_video_id TEXT PRIMARY KEY,
    observed_at TIMESTAMPTZ NOT NULL,
    youtube_channel_id TEXT,
    channel_title TEXT,
    published_at TIMESTAMPTZ,
    title TEXT,
    description TEXT,
    youtube_category_id TEXT,
    duration_seconds INTEGER,
    live_status TEXT,
    default_language TEXT,
    default_audio_language TEXT,
    view_count BIGINT,
    like_count BIGINT,
    comment_count BIGINT,
    video_format video_format_enum,
    has_caption BOOLEAN,
    language_prefilter_decision language_prefilter_decision_enum,
    language_prefilter_p_pt NUMERIC(8,6),
    has_query_in_metadata BOOLEAN
) ON COMMIT DROP;

CREATE TEMP TABLE stg_snapshot_tag (
    youtube_video_id TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    tag_text TEXT NOT NULL
) ON COMMIT DROP;
"""


class SchemaCheckError(RuntimeError):
    """O banco não tem as tabelas, colunas ou enums que a exportação usa."""


@dataclass
class TableCount:
    staged: int = 0
    inserted: int = 0
    existing: int = 0
    updated: int = 0


@dataclass
class ExportSummary:
    schema: str = ""
    pipeline_run_id: int | None = None
    pipeline_run_created: bool = False
    tables: dict[str, TableCount] = field(default_factory=dict)

    def table(self, name: str) -> TableCount:
        return self.tables.setdefault(name, TableCount())


# ------------------------------------------------------------------ checagem


def check_schema(conn: psycopg.Connection) -> str:
    """Confere tabelas, colunas e enums no search_path atual. Devolve o schema
    onde as tabelas estão. Levanta SchemaCheckError listando tudo o que falta."""
    problems: list[str] = []
    missing_migrations: set[str] = set()
    schemas: set[str] = set()
    with conn.cursor() as cur:
        for table, required in REQUIRED_COLUMNS.items():
            cur.execute(
                """
                SELECT n.nspname
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE c.oid = to_regclass(%s)
                """,
                (table,),
            )
            found = cur.fetchone()
            if found is None:
                problems.append(f"tabela {table} não encontrada")
                continue
            schema = found[0]
            schemas.add(schema)
            cur.execute(
                """
                SELECT column_name, udt_schema, udt_name FROM information_schema.columns
                WHERE table_schema = %s AND table_name = %s
                """,
                (schema, table),
            )
            columns = cur.fetchall()
            missing = sorted(required - {row[0] for row in columns})
            if missing:
                problems.append(f"{schema}.{table} sem as colunas {', '.join(missing)}")
                missing_migrations.update(
                    path for path, added in MIGRATION_FILE_COLUMNS.items() if added & set(missing)
                )
            for column, udt_schema, udt_name in columns:
                # Sinal de uma versão da migration sem o prefixo phd_pipeline aplicada
                # com outro search_path: funciona, mas o tipo ficou fora do schema.
                if udt_name in MIGRATION_ENUMS and udt_schema != schema:
                    logger.warning(
                        "%s.%s.%s usa o tipo %s.%s, fora do schema da tabela.",
                        schema,
                        table,
                        column,
                        udt_schema,
                        udt_name,
                    )
        for enum, labels in REQUIRED_ENUM_LABELS.items():
            cur.execute("SELECT enumlabel FROM pg_enum WHERE enumtypid = to_regtype(%s)", (enum,))
            found_labels = {row[0] for row in cur.fetchall()}
            if not found_labels:
                problems.append(f"enum {enum} não encontrado")
                if enum in MIGRATION_ENUMS:
                    missing_migrations.add(COLLECTION_FIELDS_MIGRATION)
                continue
            missing = sorted(labels - found_labels)
            if missing:
                problems.append(f"enum {enum} sem os valores {', '.join(missing)}")
    if problems:
        hint = (
            "\nAplique no repositório do pipeline, nesta ordem, a(s) migration(s): "
            + ", ".join(sorted(missing_migrations))
            if missing_migrations
            else ""
        )
        raise SchemaCheckError(
            "O banco não tem o schema esperado:\n  - " + "\n  - ".join(problems) + hint
        )
    if len(schemas) > 1:
        logger.warning("As tabelas do pipeline estão em mais de um schema: %s", ", ".join(sorted(schemas)))
    return ", ".join(sorted(schemas))


# ------------------------------------------------------------------ staging


def _copy(cur: psycopg.Cursor, table: str, columns: Sequence[str], rows: Iterable[tuple]) -> int:
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns))
    )
    count = 0
    with cur.copy(statement) as copy:
        for row in rows:
            copy.write_row(row)
            count += 1
    return count


def _stage(cur: psycopg.Cursor, rows: ExportRows) -> None:
    cur.execute(_STAGING_DDL)
    _copy(
        cur,
        "stg_search_run",
        (
            "search_id",
            "query_text",
            "executed_at",
            "order_by",
            "region_code",
            "relevance_language",
            "published_after",
            "published_before",
            "max_results",
            "additional_parameters",
        ),
        (r[:-1] + (json.dumps(r.additional_parameters, ensure_ascii=False),) for r in rows.search_runs),
    )
    _copy(
        cur,
        "stg_search_result",
        ("search_id", "youtube_video_id", "result_position", "retrieved_at"),
        rows.search_results,
    )
    _copy(cur, "stg_video", ("youtube_video_id", "first_discovered_at"), rows.videos)
    _copy(cur, "stg_snapshot", SNAPSHOT_COLUMNS, rows.snapshots)
    _copy(cur, "stg_snapshot_tag", ("youtube_video_id", "observed_at", "tag_text"), rows.snapshot_tags)
    # Tabelas temporárias não passam pelo autovacuum: sem estatísticas, o
    # planejador estima mal os joins com as tabelas grandes.
    cur.execute("ANALYZE stg_search_run, stg_search_result, stg_video, stg_snapshot, stg_snapshot_tag")


def _scalar(cur: psycopg.Cursor, query: str, params: dict | tuple | None = None) -> int:
    cur.execute(query, params)
    return cur.fetchone()[0]


# ------------------------------------------------------------------ gravação


def _upsert_pipeline_run(cur: psycopg.Cursor, rows: ExportRows, summary: ExportSummary) -> int:
    run = rows.pipeline_run
    cur.execute(
        """
        SELECT id FROM pipeline_run
        WHERE configuration->>'source' = %s AND configuration->>'collection_id' = %s
        ORDER BY id
        LIMIT 1
        FOR UPDATE
        """,
        (SOURCE, run.collection_id),
    )
    found = cur.fetchone()
    params = {
        "version": run.pipeline_version,
        "commit": run.git_commit,
        "configuration": Jsonb(run.configuration),
        "started_at": run.started_at,
        "finished_at": run.finished_at,
    }
    count = summary.table("pipeline_run")
    count.staged = 1
    if found:
        cur.execute(
            """
            UPDATE pipeline_run
            SET pipeline_version = %(version)s, git_commit = %(commit)s, configuration = %(configuration)s,
                status = 'SUCCEEDED', started_at = %(started_at)s, finished_at = %(finished_at)s
            WHERE id = %(id)s
            """,
            {**params, "id": found[0]},
        )
        count.existing = count.updated = 1
        return found[0]
    cur.execute(
        """
        INSERT INTO pipeline_run (pipeline_version, git_commit, configuration, status, started_at, finished_at)
        VALUES (%(version)s, %(commit)s, %(configuration)s, 'SUCCEEDED', %(started_at)s, %(finished_at)s)
        RETURNING id
        """,
        params,
    )
    count.inserted = 1
    summary.pipeline_run_created = True
    return cur.fetchone()[0]


def _insert_queries(cur: psycopg.Cursor, rows: ExportRows, summary: ExportSummary) -> None:
    count = summary.table("search_query")
    count.staged = len(rows.queries)
    count.existing = _scalar(
        cur, "SELECT count(*) FROM search_query WHERE query_text = ANY(%s)", (rows.queries,)
    )
    cur.execute(
        "INSERT INTO search_query (query_text) SELECT unnest(%s::text[]) ON CONFLICT (query_text) DO NOTHING",
        (rows.queries,),
    )
    count.inserted = cur.rowcount


def _insert_search_runs(cur: psycopg.Cursor, run_id: int, summary: ExportSummary) -> None:
    count = summary.table("search_run")
    count.staged = _scalar(cur, "SELECT count(*) FROM stg_search_run")
    count.existing = _scalar(
        cur,
        """
        SELECT count(*) FROM stg_search_run s
        WHERE EXISTS (
            SELECT 1 FROM search_run r
            WHERE r.pipeline_run_id = %(run)s AND r.additional_parameters->>'search_id' = s.search_id
        )
        """,
        {"run": run_id},
    )
    cur.execute(
        """
        INSERT INTO search_run (
            pipeline_run_id, query_id, executed_at, order_by, region_code, relevance_language,
            published_after, published_before, max_results, additional_parameters, status
        )
        SELECT %(run)s, q.id, s.executed_at, s.order_by, s.region_code, s.relevance_language,
               s.published_after, s.published_before, s.max_results, s.additional_parameters, 'SUCCEEDED'
        FROM stg_search_run s
        JOIN search_query q ON q.query_text = s.query_text
        WHERE NOT EXISTS (
            SELECT 1 FROM search_run r
            WHERE r.pipeline_run_id = %(run)s AND r.additional_parameters->>'search_id' = s.search_id
        )
        ORDER BY s.executed_at
        """,
        {"run": run_id},
    )
    count.inserted = cur.rowcount


def _insert_videos(cur: psycopg.Cursor, summary: ExportSummary) -> None:
    count = summary.table("video")
    count.staged = _scalar(cur, "SELECT count(*) FROM stg_video")
    count.existing = _scalar(cur, "SELECT count(*) FROM stg_video s JOIN video v USING (youtube_video_id)")
    # Um vídeo já registrado (por outra coleta ou etapa) fica com a descoberta mais antiga.
    cur.execute(
        """
        INSERT INTO video (youtube_video_id, first_discovered_at)
        SELECT youtube_video_id, first_discovered_at FROM stg_video
        ORDER BY first_discovered_at
        ON CONFLICT (youtube_video_id) DO UPDATE
            SET first_discovered_at = EXCLUDED.first_discovered_at
            WHERE EXCLUDED.first_discovered_at < video.first_discovered_at
        """
    )
    count.inserted = count.staged - count.existing
    count.updated = cur.rowcount - count.inserted


def _insert_search_results(cur: psycopg.Cursor, run_id: int, summary: ExportSummary) -> None:
    count = summary.table("search_result")
    count.staged = _scalar(cur, "SELECT count(*) FROM stg_search_result")
    cur.execute(
        """
        INSERT INTO search_result (search_run_id, video_id, result_position, retrieved_at)
        SELECT r.id, v.id, s.result_position, s.retrieved_at
        FROM stg_search_result s
        JOIN search_run r
            ON r.pipeline_run_id = %(run)s AND r.additional_parameters->>'search_id' = s.search_id
        JOIN video v ON v.youtube_video_id = s.youtube_video_id
        ON CONFLICT DO NOTHING
        """,
        {"run": run_id},
    )
    count.inserted = cur.rowcount
    count.existing = count.staged - count.inserted


def _insert_snapshots(cur: psycopg.Cursor, summary: ExportSummary) -> None:
    count = summary.table("video_metadata_snapshot")
    count.staged = _scalar(cur, "SELECT count(*) FROM stg_snapshot")
    count.existing = _scalar(
        cur,
        """
        SELECT count(*) FROM stg_snapshot s
        JOIN video v USING (youtube_video_id)
        WHERE EXISTS (
            SELECT 1 FROM video_metadata_snapshot m WHERE m.video_id = v.id AND m.observed_at = s.observed_at
        )
        """,
    )
    # Snapshots já gravados: só as colunas das migrations mudam (formato reclassificado,
    # pré-filtro recalibrado, filtro de contexto ajustado). Os metadados observados
    # ficam como estão.
    cur.execute(
        """
        UPDATE video_metadata_snapshot m
        SET video_format = s.video_format,
            has_caption = s.has_caption,
            language_prefilter_decision = s.language_prefilter_decision,
            language_prefilter_p_pt = s.language_prefilter_p_pt,
            has_query_in_metadata = s.has_query_in_metadata
        FROM stg_snapshot s
        JOIN video v USING (youtube_video_id)
        WHERE m.video_id = v.id
          AND m.observed_at = s.observed_at
          AND (m.video_format, m.has_caption, m.language_prefilter_decision, m.language_prefilter_p_pt,
               m.has_query_in_metadata)
              IS DISTINCT FROM
              (s.video_format, s.has_caption, s.language_prefilter_decision, s.language_prefilter_p_pt,
               s.has_query_in_metadata)
        """
    )
    count.updated = cur.rowcount
    cur.execute(
        """
        INSERT INTO video_metadata_snapshot (
            video_id, observed_at, youtube_channel_id, channel_title, published_at, title, description,
            youtube_category_id, duration_seconds, live_status, default_language, default_audio_language,
            view_count, like_count, comment_count,
            video_format, has_caption, language_prefilter_decision, language_prefilter_p_pt,
            has_query_in_metadata
        )
        SELECT v.id, s.observed_at, s.youtube_channel_id, s.channel_title, s.published_at, s.title,
               s.description, s.youtube_category_id, s.duration_seconds, s.live_status, s.default_language,
               s.default_audio_language, s.view_count, s.like_count, s.comment_count,
               s.video_format, s.has_caption, s.language_prefilter_decision, s.language_prefilter_p_pt,
               s.has_query_in_metadata
        FROM stg_snapshot s
        JOIN video v USING (youtube_video_id)
        WHERE NOT EXISTS (
            SELECT 1 FROM video_metadata_snapshot m WHERE m.video_id = v.id AND m.observed_at = s.observed_at
        )
        ORDER BY s.observed_at, v.id
        """
    )
    count.inserted = cur.rowcount


def _insert_tags(cur: psycopg.Cursor, summary: ExportSummary) -> None:
    tags = summary.table("tag")
    tags.staged = _scalar(cur, "SELECT count(DISTINCT tag_text) FROM stg_snapshot_tag")
    cur.execute(
        """
        INSERT INTO tag (tag_text)
        SELECT DISTINCT tag_text FROM stg_snapshot_tag ORDER BY tag_text
        ON CONFLICT (tag_text) DO NOTHING
        """
    )
    tags.inserted = cur.rowcount
    tags.existing = tags.staged - tags.inserted

    links = summary.table("video_metadata_tag")
    links.staged = _scalar(cur, "SELECT count(*) FROM stg_snapshot_tag")
    cur.execute(
        """
        INSERT INTO video_metadata_tag (metadata_snapshot_id, tag_id)
        SELECT m.id, t.id
        FROM stg_snapshot_tag st
        JOIN video v ON v.youtube_video_id = st.youtube_video_id
        JOIN video_metadata_snapshot m ON m.video_id = v.id AND m.observed_at = st.observed_at
        JOIN tag t ON t.tag_text = st.tag_text
        ON CONFLICT DO NOTHING
        """
    )
    links.inserted = cur.rowcount
    links.existing = links.staged - links.inserted


def export(conn: psycopg.Connection, rows: ExportRows, *, db_schema: str, dry_run: bool) -> ExportSummary:
    """Grava `rows` numa transação. Com `dry_run`, faz tudo e desfaz no fim."""
    summary = ExportSummary()
    try:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(db_schema)))
            summary.schema = check_schema(conn)
            logger.info("Schema conferido (%s). Carregando as tabelas temporárias...", summary.schema)
            _stage(cur, rows)
            run_id = _upsert_pipeline_run(cur, rows, summary)
            summary.pipeline_run_id = run_id
            logger.info("pipeline_run #%s. Gravando buscas e vídeos...", run_id)
            _insert_queries(cur, rows, summary)
            _insert_search_runs(cur, run_id, summary)
            _insert_videos(cur, summary)
            _insert_search_results(cur, run_id, summary)
            logger.info("Gravando snapshots e tags...")
            _insert_snapshots(cur, summary)
            _insert_tags(cur, summary)
    except BaseException:
        conn.rollback()
        raise
    if dry_run:
        conn.rollback()
        logger.info("--dry-run: transação desfeita, nada foi gravado.")
    else:
        conn.commit()
        logger.info("Transação confirmada.")
    return summary
