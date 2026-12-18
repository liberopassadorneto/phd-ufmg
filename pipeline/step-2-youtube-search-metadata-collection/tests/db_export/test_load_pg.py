"""Exportação contra um PostgreSQL de verdade.

Pulado sem `TEST_DATABASE_URL`. Cada teste cria um schema temporário, aplica
reference/schema.sql e as migrations do coletor e apaga o schema no fim. Não toca
em nenhuma tabela fora desse schema.
"""

import os
import uuid
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

psycopg = pytest.importorskip("psycopg")

from export_fixtures import build_export_rows  # noqa: E402
from ytcollector.db_export.load import SchemaCheckError, export  # noqa: E402
from ytcollector.temporal.config import ContextFilterConfig  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SCHEMA_SQL = REPO / "reference" / "schema.sql"
MIGRATIONS = sorted((REPO / "db" / "migrations").glob("*.sql"))  # o timestamp no nome dá a ordem
DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL não definido"),
    pytest.mark.skipif(not SCHEMA_SQL.is_file(), reason="reference/schema.sql ausente"),
]


def _migration_up(path: Path, schema: str) -> str:
    """O trecho `migrate:up`, com o schema phd_pipeline trocado pelo schema do teste."""
    text = path.read_text(encoding="utf-8")
    up = text.split("-- migrate:up", 1)[1].split("-- migrate:down", 1)[0]
    assert "phd_pipeline." in up, f"{path.name} deveria qualificar os nomes com phd_pipeline"
    return up.replace("phd_pipeline.", f'"{schema}".')


def _create_schema(migrations: int | None = None) -> str:
    """Schema com reference/schema.sql e as `migrations` primeiras migrations (None = todas)."""
    name = f"ytc_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        conn.execute(f'CREATE SCHEMA "{name}"')
        conn.execute(f'SET search_path TO "{name}"')
        conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        # search_path só com public, como uma conexão padrão: as migrations não
        # podem depender dele.
        conn.execute("SET search_path TO public")
        for path in MIGRATIONS[:migrations]:
            conn.execute(_migration_up(path, name))
    return name


def _drop_schema(name: str) -> None:
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        conn.execute(f'DROP SCHEMA "{name}" CASCADE')


@pytest.fixture
def db_schema():
    name = _create_schema()
    yield name
    _drop_schema(name)


def _export(rows, schema, dry_run=False):
    with psycopg.connect(DATABASE_URL) as conn:
        return export(conn, rows, db_schema=schema, dry_run=dry_run)


def _counts(schema) -> dict[str, int]:
    tables = (
        "pipeline_run",
        "search_query",
        "search_run",
        "search_result",
        "video",
        "video_metadata_snapshot",
        "tag",
        "video_metadata_tag",
    )
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(f'SET search_path TO "{schema}"')
        return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables}


EXPECTED = {
    "pipeline_run": 1,
    "search_query": 2,
    "search_run": 2,
    "search_result": 4,
    "video": 3,
    "video_metadata_snapshot": 2,
    "tag": 3,
    "video_metadata_tag": 3,
}


def test_export_is_idempotent(collection, db_schema):
    rows = build_export_rows(collection)

    first = _export(rows, db_schema)
    assert first.pipeline_run_created
    assert {name: c.inserted for name, c in first.tables.items()} == EXPECTED
    assert _counts(db_schema) == EXPECTED

    second = _export(rows, db_schema)
    assert not second.pipeline_run_created
    assert second.pipeline_run_id == first.pipeline_run_id
    assert all(c.inserted == 0 for name, c in second.tables.items() if name != "pipeline_run")
    assert second.tables["video_metadata_snapshot"].updated == 0
    assert _counts(db_schema) == EXPECTED


def test_exported_values(collection, db_schema):
    _export(build_export_rows(collection), db_schema)
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(f'SET search_path TO "{db_schema}"')
        snapshot = conn.execute(
            """
            SELECT m.video_format::text, m.has_caption, m.language_prefilter_decision::text,
                   m.language_prefilter_p_pt, m.duration_seconds, m.channel_title, m.title
            FROM video_metadata_snapshot m JOIN video v ON v.id = m.video_id
            WHERE v.youtube_video_id = 'v1'
            """
        ).fetchone()
        assert snapshot[:5] == ("SHORT", False, "KEEP", Decimal("0.123457"), 90)
        assert snapshot[5:] == ("Canal Um", "Titulo")
        positions = conn.execute(
            """
            SELECT q.query_text, r.result_position, v.youtube_video_id
            FROM search_result r
            JOIN search_run s ON s.id = r.search_run_id
            JOIN search_query q ON q.id = s.query_id
            JOIN video v ON v.id = r.video_id
            ORDER BY q.query_text, r.result_position
            """
        ).fetchall()
        assert positions == [("Ozempic", 1, "v1"), ("Ozempic", 2, "gone"), ("Wegovy", 1, "v2"), ("Wegovy", 2, "v1")]
        status = conn.execute("SELECT DISTINCT status::text FROM search_run").fetchall()
        assert status == [("SUCCEEDED",)]
        context = conn.execute(
            """
            SELECT v.youtube_video_id, m.has_query_in_metadata
            FROM video_metadata_snapshot m JOIN video v ON v.id = m.video_id
            ORDER BY 1
            """
        ).fetchall()
        assert context == [("v1", True), ("v2", False)]


def test_new_context_filter_updates_existing_snapshots(collection, db_schema):
    _export(build_export_rows(collection), db_schema)
    # Uma variante que aparece na descrição dos dois vídeos ("Descrição"): v2 passa a
    # casar; v1 já casava pela tag e não muda.
    recalibrated = ContextFilterConfig(variants={"Wegovy": ("descricao",)})
    summary = _export(build_export_rows(collection, context_filter=recalibrated), db_schema)
    assert summary.tables["video_metadata_snapshot"].inserted == 0
    assert summary.tables["video_metadata_snapshot"].updated == 1
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(f'SET search_path TO "{db_schema}"')
        values = conn.execute(
            """
            SELECT v.youtube_video_id, m.has_query_in_metadata
            FROM video_metadata_snapshot m JOIN video v ON v.id = m.video_id
            ORDER BY 1
            """
        ).fetchall()
    assert values == [("v1", True), ("v2", True)]


def test_new_prefilter_updates_existing_snapshots(collection, db_schema):
    _export(build_export_rows(collection), db_schema)
    recalibrated = pd.DataFrame({"video_id": ["v1", "v2"], "decision": ["discard", "keep"], "p_pt": [0.01, 0.9]})
    summary = _export(build_export_rows(collection, prefilter=recalibrated), db_schema)
    assert summary.tables["video_metadata_snapshot"].inserted == 0
    assert summary.tables["video_metadata_snapshot"].updated == 2
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(f'SET search_path TO "{db_schema}"')
        decisions = conn.execute(
            """
            SELECT v.youtube_video_id, m.language_prefilter_decision::text
            FROM video_metadata_snapshot m JOIN video v ON v.id = m.video_id
            ORDER BY 1
            """
        ).fetchall()
    assert decisions == [("v1", "DISCARD"), ("v2", "KEEP")]


def test_dry_run_writes_nothing(collection, db_schema):
    summary = _export(build_export_rows(collection), db_schema, dry_run=True)
    assert summary.tables["video"].inserted == 3
    assert all(n == 0 for n in _counts(db_schema).values())


def test_missing_migration_stops_before_writing(collection):
    schema = _create_schema(migrations=0)
    try:
        with pytest.raises(SchemaCheckError, match="migration"):
            _export(build_export_rows(collection), schema)
        assert all(n == 0 for n in _counts(schema).values())
    finally:
        _drop_schema(schema)


def test_missing_context_migration_names_it(collection):
    schema = _create_schema(migrations=1)
    try:
        with pytest.raises(SchemaCheckError) as error:
            _export(build_export_rows(collection), schema)
        assert "has_query_in_metadata" in str(error.value)
        assert MIGRATIONS[1].name in str(error.value)
        assert MIGRATIONS[0].name not in str(error.value)
        assert all(n == 0 for n in _counts(schema).values())
    finally:
        _drop_schema(schema)
