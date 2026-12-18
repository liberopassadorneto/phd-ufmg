"""Linhas das tabelas do banco do pipeline a partir de uma coleta. Funções puras.

Recebem o que já foi lido da coleta (vídeos e canais do raw, o ledger de janelas,
as execuções e a saída do pré-filtro de idioma), mais a config do filtro de
contexto, e devolvem uma tupla por linha, na ordem das colunas das tabelas de
staging de `ytcollector.db_export.load`.
Os vídeos e as buscas são identificados pelos IDs externos (ID do YouTube e
`search_id` do ledger); os IDs internos do banco são resolvidos na carga.

Mapeamento descrito em reference/phd_schema_explicado.md e nas migrations do
coletor em db/migrations/.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Iterable, NamedTuple

import pandas as pd

from ytcollector.classify import parse_iso8601_duration_to_seconds
from ytcollector.config import Config
from ytcollector.search import MAX_RESULTS_PER_PAGE
from ytcollector.temporal.config import ContextFilterConfig
from ytcollector.temporal.context_filter import ContextMatcher

SOURCE = "ytcollector"
SEARCH_TYPE = "video"
CHANNEL_TITLE_MAX = 255
P_PT_QUANTUM = Decimal("0.000001")  # NUMERIC(8,6)

FORMAT_LABELS = {"short": "SHORT", "rv": "RV", "unknown": "UNKNOWN"}
DECISION_LABELS = {"keep": "KEEP", "discard": "DISCARD"}

# Campos do ledger copiados para search_run.additional_parameters. O `status` e os
# `reasons` do ledger tratam de truncamento e vão com nomes explícitos.
_LEDGER_EXTRA_FIELDS = (
    "run_id",
    "month",
    "pages",
    "page_sizes",
    "items",
    "duplicates",
    "restarts",
    "total_results_estimate",
    "end_reason",
    "new_videos",
    "already_in_v2",
    "unavailable",
    "from_cache",
)


class PipelineRunRow(NamedTuple):
    collection_id: str
    pipeline_version: str
    git_commit: str | None
    configuration: dict
    started_at: datetime | None
    finished_at: datetime | None


class SearchRunRow(NamedTuple):
    search_id: str
    query_text: str
    executed_at: datetime
    order_by: str
    region_code: str
    relevance_language: str
    published_after: datetime
    published_before: datetime
    max_results: int
    additional_parameters: dict


class SearchResultRow(NamedTuple):
    search_id: str
    youtube_video_id: str
    result_position: int
    retrieved_at: datetime


class VideoRow(NamedTuple):
    youtube_video_id: str
    first_discovered_at: datetime


class SnapshotRow(NamedTuple):
    youtube_video_id: str
    observed_at: datetime
    youtube_channel_id: str | None
    channel_title: str | None
    published_at: datetime | None
    title: str | None
    description: str | None
    youtube_category_id: str | None
    duration_seconds: int | None
    live_status: str | None
    default_language: str | None
    default_audio_language: str | None
    view_count: int | None
    like_count: int | None
    comment_count: int | None
    video_format: str | None
    has_caption: bool | None
    language_prefilter_decision: str | None
    language_prefilter_p_pt: Decimal | None
    has_query_in_metadata: bool


class SnapshotTagRow(NamedTuple):
    youtube_video_id: str
    observed_at: datetime
    tag_text: str


class ExportRows(NamedTuple):
    pipeline_run: PipelineRunRow
    queries: list[str]
    search_runs: list[SearchRunRow]
    search_results: list[SearchResultRow]
    videos: list[VideoRow]
    snapshots: list[SnapshotRow]
    snapshot_tags: list[SnapshotTagRow]


class PrefilterEntry(NamedTuple):
    decision: str
    p_pt: Decimal | None


# ------------------------------------------------------------------ valores


def is_missing(value: Any) -> bool:
    """None, NaN ou pd.NA (só para valores escalares)."""
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def clean_text(value: Any) -> str | None:
    """Texto sem o caractere NUL, que o PostgreSQL não aceita em TEXT."""
    if is_missing(value):
        return None
    return str(value).replace("\x00", "")


def parse_timestamp(value: Any) -> datetime | None:
    """Data ISO 8601 (com `Z` ou fuso) como datetime com fuso."""
    if is_missing(value) or value == "":
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _midnight_utc(day: str) -> datetime:
    return datetime.fromisoformat(f"{day}T00:00:00+00:00")


def _int_or_none(value: Any) -> int | None:
    return None if is_missing(value) else int(value)


def _bool_or_none(value: Any) -> bool | None:
    return None if is_missing(value) else bool(value)


def duration_seconds(duration: Any) -> int | None:
    """Duração ISO 8601 em segundos; None quando a API não devolveu a duração."""
    if is_missing(duration) or duration == "":
        return None
    return parse_iso8601_duration_to_seconds(str(duration))


def p_pt_decimal(value: Any) -> Decimal | None:
    """P(pt) arredondado a 6 casas, para NUMERIC(8,6)."""
    if is_missing(value):
        return None
    return Decimal(repr(float(value))).quantize(P_PT_QUANTUM)


def _label(value: Any, labels: dict[str, str], what: str) -> str | None:
    if is_missing(value):
        return None
    try:
        return labels[str(value)]
    except KeyError:
        raise ValueError(f"{what} desconhecido: {value!r} (esperado: {sorted(labels)})") from None


def _unique_in_order(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(values))


# ------------------------------------------------------------------ pré-filtro


def prefilter_lookup(prefilter: pd.DataFrame | None) -> dict[str, PrefilterEntry]:
    """video_id -> decisão (KEEP/DISCARD) e P(pt) do pré-filtro de idioma."""
    if prefilter is None or prefilter.empty:
        return {}
    lookup: dict[str, PrefilterEntry] = {}
    for video_id, decision, p_pt in zip(prefilter["video_id"], prefilter["decision"], prefilter["p_pt"]):
        label = _label(decision, DECISION_LABELS, "Decisão do pré-filtro")
        if label is None:
            continue
        lookup[str(video_id)] = PrefilterEntry(label, p_pt_decimal(p_pt))
    return lookup


# ------------------------------------------------------------------ filtro de contexto


def has_query_in_metadata(
    matcher: ContextMatcher, title: str | None, description: str | None, tags: Iterable[str]
) -> bool:
    """True se o termo de qualquer query da coleta aparece no título, na descrição ou
    nas tags, seja qual for a query que achou o vídeo. Usa as regras do filtro de
    contexto da análise temporal (termo, variantes de grafia e fuzzy)."""
    prepared = matcher.prepare(title, description, tags)
    return any(matcher.match(prepared, query) is not None for query in matcher.queries)


# ------------------------------------------------------------------ buscas


def query_texts(config: Config, windows: list[dict]) -> list[str]:
    """Termos da config, na ordem dela, mais algum termo que só exista no ledger."""
    return _unique_in_order([q.term for q in config.queries] + [w["query"] for w in windows])


def search_run_rows(config: Config, windows: list[dict]) -> list[SearchRunRow]:
    rows = []
    for w in windows:
        extra = {
            "source": SOURCE,
            "collection_id": config.collection_id,
            "search_id": w["search_id"],
            "type": SEARCH_TYPE,
            **{name: w.get(name) for name in _LEDGER_EXTRA_FIELDS},
            "truncation_status": w.get("status"),
            "truncation_reasons": w.get("reasons", []),
        }
        rows.append(
            SearchRunRow(
                search_id=w["search_id"],
                query_text=w["query"],
                executed_at=parse_timestamp(w["searched_at"]),
                order_by=config.order,
                region_code=config.region_code,
                relevance_language=config.relevance_language,
                published_after=_midnight_utc(w["start"]),
                published_before=_midnight_utc(w["end"]),
                max_results=MAX_RESULTS_PER_PAGE,
                additional_parameters=extra,
            )
        )
    return rows


def search_result_rows(windows: list[dict]) -> list[SearchResultRow]:
    """Uma linha por vídeo de cada janela, com a posição (1..n) na ordem da API."""
    rows = []
    for w in windows:
        retrieved_at = parse_timestamp(w["searched_at"])
        seen: set[str] = set()
        position = 0
        for video_id in w["video_ids"]:
            if video_id in seen:  # o ledger já vem sem repetição; isto é só uma garantia
                continue
            seen.add(video_id)
            position += 1
            rows.append(SearchResultRow(w["search_id"], video_id, position, retrieved_at))
    return rows


# ------------------------------------------------------------------ vídeos


def video_rows(windows: list[dict], videos: pd.DataFrame | None) -> list[VideoRow]:
    """Todos os vídeos do ledger e do raw. `first_discovered_at` é a primeira busca
    que trouxe o vídeo; sem busca no ledger, a data do detalhe."""
    first: dict[str, datetime] = {}
    for w in windows:
        searched_at = parse_timestamp(w["searched_at"])
        for video_id in w["video_ids"]:
            if video_id not in first or searched_at < first[video_id]:
                first[video_id] = searched_at
    if videos is not None:
        for video_id, collected_at in zip(videos["video_id"], videos["collected_at"]):
            if video_id not in first:
                first[video_id] = parse_timestamp(collected_at)
    return [VideoRow(video_id, discovered) for video_id, discovered in first.items()]


def channel_titles(channels: pd.DataFrame | None) -> dict[str, str]:
    if channels is None or channels.empty:
        return {}
    return {
        str(cid): title for cid, title in zip(channels["channel_id"], channels["title"]) if not is_missing(title)
    }


def _tags(value: Any) -> list[str]:
    if value is None or isinstance(value, float):
        return []
    tags = []
    for tag in value:
        text = clean_text(tag)
        if text and text.strip():
            tags.append(text)
    return _unique_in_order(tags)


def snapshot_rows(
    videos: pd.DataFrame | None,
    titles_by_channel: dict[str, str],
    prefilter_by_video: dict[str, PrefilterEntry],
    matcher: ContextMatcher,
) -> tuple[list[SnapshotRow], list[SnapshotTagRow]]:
    """Um snapshot por vídeo com detalhe (o mais recente do raw) e as suas tags."""
    if videos is None or videos.empty:
        return [], []
    snapshots: list[SnapshotRow] = []
    tags: list[SnapshotTagRow] = []
    for record in videos.to_dict("records"):
        video_id = record["video_id"]
        observed_at = parse_timestamp(record["collected_at"])
        channel_id = clean_text(record.get("channel_id"))
        channel_title = clean_text(titles_by_channel.get(channel_id)) if channel_id else None
        prefilter = prefilter_by_video.get(video_id)
        title = clean_text(record.get("title"))
        description = clean_text(record.get("description"))
        video_tags = _tags(record.get("tags"))
        snapshots.append(
            SnapshotRow(
                youtube_video_id=video_id,
                observed_at=observed_at,
                youtube_channel_id=channel_id,
                channel_title=channel_title[:CHANNEL_TITLE_MAX] if channel_title else channel_title,
                published_at=parse_timestamp(record.get("published_at")),
                title=title,
                description=description,
                youtube_category_id=clean_text(record.get("category_id")),
                duration_seconds=duration_seconds(record.get("duration")),
                live_status=clean_text(record.get("live_status")),
                default_language=clean_text(record.get("default_language")),
                default_audio_language=clean_text(record.get("default_audio_language")),
                view_count=_int_or_none(record.get("view_count")),
                like_count=_int_or_none(record.get("like_count")),
                comment_count=_int_or_none(record.get("comment_count")),
                video_format=_label(record.get("format"), FORMAT_LABELS, "Formato de vídeo"),
                has_caption=_bool_or_none(record.get("caption")),
                language_prefilter_decision=prefilter.decision if prefilter else None,
                language_prefilter_p_pt=prefilter.p_pt if prefilter else None,
                has_query_in_metadata=has_query_in_metadata(matcher, title, description, video_tags),
            )
        )
        tags.extend(SnapshotTagRow(video_id, observed_at, tag) for tag in video_tags)
    return snapshots, tags


# ------------------------------------------------------------------ pipeline_run


def pipeline_run_row(
    config: Config,
    executions: list[dict],
    *,
    pipeline_version: str,
    prefilter_info: dict | None,
    context_info: dict | None,
    exporter_git_commit: str | None,
    exported_at: datetime,
) -> PipelineRunRow:
    """A coleta inteira como um `pipeline_run`: das execuções saem os horários e o
    commit; a config e a proveniência do pré-filtro e do filtro de contexto vão em
    `configuration`."""
    ordered = sorted(executions, key=lambda e: e.get("started_at") or "")
    starts = [parse_timestamp(e["started_at"]) for e in ordered if e.get("started_at")]
    ends = [parse_timestamp(e["ended_at"]) for e in ordered if e.get("ended_at")]
    commits = _unique_in_order(e["git_commit"] for e in ordered if e.get("git_commit"))
    configuration = {
        "source": SOURCE,
        "collection_id": config.collection_id,
        "collection_config_hash": config.collection_hash(),
        "config": config.to_dict(),
        "collection_executions": len(ordered),
        "collection_git_commits": commits,
        "language_prefilter": prefilter_info,
        "context_filter": context_info,
        "exporter": {
            "version": pipeline_version,
            "git_commit": exporter_git_commit,
            "exported_at": exported_at.isoformat(),
        },
    }
    return PipelineRunRow(
        collection_id=config.collection_id,
        pipeline_version=pipeline_version,
        git_commit=commits[-1] if commits else None,
        configuration=configuration,
        started_at=min(starts) if starts else None,
        finished_at=max(ends) if ends else None,
    )


# ------------------------------------------------------------------ tudo


def build_rows(
    config: Config,
    *,
    videos: pd.DataFrame | None,
    channels: pd.DataFrame | None,
    windows: list[dict],
    executions: list[dict],
    prefilter: pd.DataFrame | None,
    prefilter_info: dict | None,
    context_filter: ContextFilterConfig,
    context_info: dict | None,
    pipeline_version: str,
    exporter_git_commit: str | None,
    exported_at: datetime,
) -> ExportRows:
    windows = sorted(windows, key=lambda w: parse_timestamp(w["searched_at"]))
    queries = query_texts(config, windows)
    snapshots, snapshot_tags = snapshot_rows(
        videos, channel_titles(channels), prefilter_lookup(prefilter), ContextMatcher(queries, context_filter)
    )
    return ExportRows(
        pipeline_run=pipeline_run_row(
            config,
            executions,
            pipeline_version=pipeline_version,
            prefilter_info=prefilter_info,
            context_info=context_info,
            exporter_git_commit=exporter_git_commit,
            exported_at=exported_at,
        ),
        queries=queries,
        search_runs=search_run_rows(config, windows),
        search_results=search_result_rows(windows),
        videos=video_rows(windows, videos),
        snapshots=snapshots,
        snapshot_tags=snapshot_tags,
    )
