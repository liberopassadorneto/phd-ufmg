"""Exportação de uma coleta para o PostgreSQL compartilhado do pipeline do doutorado.

Lê a coleta (raw e ledger em `<data_dir>`), a saída do pré-filtro de idioma e a
config do filtro de contexto (YAML da análise temporal) e grava as Etapas 1 e 2
do schema (reference/schema.sql): `pipeline_run`, `search_query`, `search_run`,
`search_result`, `video`, `video_metadata_snapshot`, `tag` e
`video_metadata_tag`. Precisa das migrations de db/migrations/ aplicadas.

- `rows.py`: dados da coleta -> linhas de cada tabela (funções puras);
- `load.py`: checagem do schema e gravação numa única transação (psycopg).

Uso:
    uv run --group db python scripts/export_to_db.py --config configs/coleta_v2.yaml --dry-run
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from ytcollector import state
from ytcollector.config import ConfigError, load_config
from ytcollector.dataset import build_channels, build_videos
from ytcollector.db_export.rows import ExportRows, build_rows
from ytcollector.logging_setup import setup_logging
from ytcollector.manifest import git_commit_hash
from ytcollector.temporal.config import ContextFilterConfig, check_queries, load_temporal_config

logger = logging.getLogger("ytcollector.db_export")

# Saída do pré-filtro de idioma, que fica no passo 4 (caminho relativo à pasta do passo 2).
DEFAULT_PREFILTER = Path("../step-4-content-eligibility-screening/prefilter/output/language_prefilter.parquet")
DEFAULT_CONTEXT_CONFIG = Path("analysis/configs/analise_temporal.yaml")
DEFAULT_DB_SCHEMA = "phd_pipeline"
_PREFILTER_COLUMNS = ["video_id", "decision", "p_pt", "config_hash", "model_sha256", "module_version"]
# Regra de has_query_in_metadata, registrada na proveniência: o termo de qualquer
# query da coleta aparece no snapshot, seja qual for a query que achou o vídeo.
CONTEXT_RULE = "any_collection_query"


class ExportInputError(RuntimeError):
    """Arquivo de entrada ausente ou fora do formato esperado."""


def pipeline_version() -> str:
    try:
        return f"ytcollector-{version('ytcollector')}"
    except PackageNotFoundError:
        return "ytcollector"


def read_prefilter(path: Path) -> tuple[pd.DataFrame, dict]:
    """Decisões do pré-filtro e a proveniência dele (do manifest.json ao lado, se houver)."""
    if not path.is_file():
        raise ExportInputError(
            f"Saída do pré-filtro de idioma não encontrada: {path}. Rode antes o pré-filtro "
            "de idioma do passo 4 (pipeline/step-4-content-eligibility-screening), ou aponte o arquivo com --prefilter."
        )
    df = pd.read_parquet(path, columns=_PREFILTER_COLUMNS)
    info: dict = {"path": str(path)}
    manifest_path = path.parent / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        config = manifest.get("config") or {}
        info.update(
            run_at=manifest.get("run_at"),
            config_hash=manifest.get("config_hash"),
            model_sha256=(manifest.get("model") or {}).get("sha256"),
            module_version=manifest.get("module_version"),
            limiar_pt=config.get("limiar_pt"),
            min_chars=config.get("min_chars"),
            input_path=(manifest.get("input") or {}).get("path"),
            input_sha256=(manifest.get("input") or {}).get("sha256"),
            git_commit=manifest.get("git_commit"),
        )
    else:
        logger.warning("%s não encontrado; a proveniência do pré-filtro vem só das colunas do Parquet.", manifest_path)
        for column in ("config_hash", "model_sha256", "module_version"):
            values = sorted(df[column].dropna().unique().tolist())
            info[column] = values[0] if len(values) == 1 else values
    return df[["video_id", "decision", "p_pt"]], info


def read_context_filter(path: Path, queries: list[str]) -> tuple[ContextFilterConfig, dict]:
    """Seção `context_filter` (variantes e fuzzy) do YAML da análise temporal e a
    proveniência que vai para `pipeline_run.configuration`."""
    if not path.is_file():
        raise ExportInputError(
            f"Config do filtro de contexto não encontrada: {path}. Aponte o YAML da análise temporal "
            "com --context-config."
        )
    temporal = load_temporal_config(path)
    check_queries(temporal, queries)
    info = {
        "rule": CONTEXT_RULE,
        "config_path": str(path),
        "config": temporal.to_dict()["context_filter"],
    }
    return temporal.context_filter, info


def read_collection(data_dir: Path) -> tuple[pd.DataFrame | None, pd.DataFrame | None, list[dict], list[dict]]:
    if not (state.state_dir(data_dir) / state.WINDOWS_FILE).is_file():
        raise ExportInputError(
            f"Ledger não encontrado em {state.state_dir(data_dir) / state.WINDOWS_FILE}. "
            "Confira o data_dir da config e o diretório onde o comando é executado."
        )
    logger.info("Lendo a coleta em %s (raw e ledger)...", data_dir)
    windows = state.load_windows(data_dir)
    videos = build_videos(data_dir)
    channels = build_channels(data_dir)
    executions = state.load_executions(data_dir)
    return videos, channels, windows, executions


def log_rows(rows: ExportRows, prefilter: pd.DataFrame) -> None:
    without_snapshot = len(rows.videos) - len(rows.snapshots)
    without_decision = sum(1 for s in rows.snapshots if s.language_prefilter_decision is None)
    snapshot_ids = {s.youtube_video_id for s in rows.snapshots}
    prefilter_outside = int((~prefilter["video_id"].isin(snapshot_ids)).sum())
    logger.info(
        "Preparado: %s queries, %s buscas, %s resultados de busca, %s vídeos, %s snapshots, %s tags em snapshots.",
        len(rows.queries),
        len(rows.search_runs),
        len(rows.search_results),
        len(rows.videos),
        len(rows.snapshots),
        len(rows.snapshot_tags),
    )
    logger.info("Vídeos sem detalhe na API (entram sem snapshot): %s.", without_snapshot)
    if without_decision:
        logger.warning(
            "%s snapshots sem decisão do pré-filtro (ficam com NULL). O pré-filtro parece desatualizado em "
            "relação ao raw: rode build_dataset.py e o pré-filtro de idioma do passo 4 de novo.",
            without_decision,
        )
    if prefilter_outside:
        logger.warning("%s vídeos do pré-filtro não estão nesta coleta e foram ignorados.", prefilter_outside)
    with_query = sum(1 for s in rows.snapshots if s.has_query_in_metadata)
    logger.info(
        "Filtro de contexto (has_query_in_metadata, qualquer uma das %s queries): %s True, %s False.",
        len(rows.queries),
        with_query,
        len(rows.snapshots) - with_query,
    )


def log_summary(summary) -> None:
    logger.info("===== Resumo da exportação (schema %s, pipeline_run #%s) =====", summary.schema, summary.pipeline_run_id)
    logger.info("%-24s %11s %10s %12s %12s", "tabela", "preparadas", "inseridas", "já existiam", "atualizadas")
    for name, c in summary.tables.items():
        logger.info("%-24s %11s %10s %12s %12s", name, c.staged, c.inserted, c.existing, c.updated)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Exporta uma coleta (buscas, vídeos, metadados e tags) para o PostgreSQL do pipeline."
    )
    parser.add_argument("--config", required=True, type=Path, help="YAML da coleta (ex.: configs/coleta_v2.yaml)")
    parser.add_argument(
        "--prefilter",
        type=Path,
        default=DEFAULT_PREFILTER,
        help=f"language_prefilter.parquet do pré-filtro de idioma (default: {DEFAULT_PREFILTER})",
    )
    parser.add_argument(
        "--context-config",
        type=Path,
        default=DEFAULT_CONTEXT_CONFIG,
        help="YAML da análise temporal; a seção context_filter (variantes e fuzzy) define "
        f"has_query_in_metadata (default: {DEFAULT_CONTEXT_CONFIG})",
    )
    parser.add_argument(
        "--dsn",
        help="Conexão PostgreSQL. Sem ela, usa DATABASE_URL e, sem esta, as variáveis PG* da libpq.",
    )
    parser.add_argument(
        "--db-schema",
        default=DEFAULT_DB_SCHEMA,
        help=f"Schema das tabelas do pipeline, posto antes de public no search_path (default: {DEFAULT_DB_SCHEMA})",
    )
    parser.add_argument("--dry-run", action="store_true", help="Faz a exportação inteira e desfaz no fim")
    parser.add_argument("--log-level", default="INFO", help="DEBUG, INFO (default), WARNING, ERROR")
    args = parser.parse_args(argv)

    load_dotenv()
    setup_logging(getattr(logging, args.log_level.upper(), logging.INFO))

    # Importado aqui para que rows.py (e os testes dele) não dependam do psycopg.
    import psycopg

    from ytcollector.db_export.load import SchemaCheckError, export

    try:
        config = load_config(args.config)
        prefilter, prefilter_info = read_prefilter(args.prefilter)
        context_filter, context_info = read_context_filter(args.context_config, [q.term for q in config.queries])
        videos, channels, windows, executions = read_collection(config.data_dir)
    except (ExportInputError, ConfigError) as exc:
        logger.error("%s", exc)
        return 1

    rows = build_rows(
        config,
        videos=videos,
        channels=channels,
        windows=windows,
        executions=executions,
        prefilter=prefilter,
        prefilter_info=prefilter_info,
        context_filter=context_filter,
        context_info=context_info,
        pipeline_version=pipeline_version(),
        exporter_git_commit=git_commit_hash(),
        exported_at=datetime.now(timezone.utc),
    )
    log_rows(rows, prefilter)

    dsn = args.dsn or os.environ.get("DATABASE_URL", "")
    try:
        with psycopg.connect(dsn) as conn:
            summary = export(conn, rows, db_schema=args.db_schema, dry_run=args.dry_run)
    except SchemaCheckError as exc:
        logger.error("%s", exc)
        return 1
    except psycopg.OperationalError as exc:
        logger.error("Falha ao conectar ou gravar no PostgreSQL: %s", exc)
        return 1
    log_summary(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
