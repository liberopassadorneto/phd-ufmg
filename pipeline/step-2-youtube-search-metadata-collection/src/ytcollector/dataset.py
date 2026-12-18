"""Dataset derivado (Parquet) de uma coleta, construído a partir do raw e do ledger.

Etapa separada, determinística e re-executável: sempre lê o raw inteiro e
sobrescreve `<data_dir>/derived/`. Toda seleção e achatamento de campos vive
aqui e nas funções `flatten_*` puras de `ytcollector.videos`/`comments`.

Tabelas:
- `videos.parquet`: um registro por vídeo (o detalhe mais recente), com o formato
  da classificação e as queries que o encontraram;
- `channels.parquet`: um registro por canal;
- `comments.parquet`: comentários e respostas, se coletados;
- `search_hits.parquet`: uma linha por vídeo devolvido em cada busca, com a posição;
- `windows.parquet`: uma linha por janela concluída (cópia tabular do ledger).
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from ytcollector import state
from ytcollector.comments import (
    CommentPage,
    flatten_comment_thread_page,
    flatten_reply_page,
)
from ytcollector.config import load_config
from ytcollector.logging_setup import setup_logging
from ytcollector.storage import iter_raw
from ytcollector.videos import flatten_channel, flatten_video

logger = logging.getLogger("ytcollector.dataset")

VIDEO_COLUMNS = (
    "video_id",
    "channel_id",
    "published_at",
    "title",
    "description",
    "tags",
    "category_id",
    "duration",
    "caption",
    "format",
    "live_status",
    "default_language",
    "default_audio_language",
    "view_count",
    "like_count",
    "comment_count",
    "queries",
    "first_query",
    "collected_at",
)
CHANNEL_COLUMNS = (
    "channel_id",
    "title",
    "description",
    "published_at",
    "country",
    "subscriber_count",
    "video_count",
    "view_count",
    "collected_at",
)
_INT_COLUMNS = ("view_count", "like_count", "comment_count", "subscriber_count", "video_count")


def _latest_items(data_dir: Path, kind: str, flatten) -> dict[str, dict]:
    """id -> linha achatada da gravação mais recente (por `collected_at`)."""
    latest: dict[str, dict] = {}
    for envelope in iter_raw(data_dir, kind):
        collected_at = envelope["collected_at"]
        for item in envelope["response"].get("items", []):
            row = flatten(item)
            key = item["id"]
            if key not in latest or collected_at >= latest[key]["collected_at"]:
                latest[key] = {**row, "collected_at": collected_at}
    return latest


def _with_nullable_ints(df: pd.DataFrame) -> pd.DataFrame:
    for column in _INT_COLUMNS:
        if column in df.columns:
            df[column] = df[column].astype("Int64")
    return df


def _ledger_sorted(data_dir: Path) -> list[dict]:
    return sorted(state.load_windows(data_dir), key=lambda w: w["searched_at"])


def build_videos(data_dir: Path) -> pd.DataFrame | None:
    latest = _latest_items(data_dir, "video", flatten_video)
    if not latest:
        logger.info("Nenhum registro raw de vídeo.")
        return None
    classifications = state.latest_classifications(data_dir)
    queries_by_video: dict[str, list[str]] = {}
    for record in _ledger_sorted(data_dir):
        for vid in record["video_ids"]:
            found = queries_by_video.setdefault(vid, [])
            if record["query"] not in found:
                found.append(record["query"])
    rows = []
    for vid, row in latest.items():
        found = queries_by_video.get(vid, [])
        rows.append(
            {
                **row,
                "format": classifications.get(vid, {}).get("format"),
                "queries": found,
                "first_query": found[0] if found else None,
            }
        )
    return _with_nullable_ints(pd.DataFrame(rows, columns=list(VIDEO_COLUMNS)))


def build_channels(data_dir: Path) -> pd.DataFrame | None:
    latest = _latest_items(data_dir, "channel", flatten_channel)
    if not latest:
        logger.info("Nenhum registro raw de canal.")
        return None
    return _with_nullable_ints(pd.DataFrame(list(latest.values()), columns=list(CHANNEL_COLUMNS)))


def build_comments(data_dir: Path) -> pd.DataFrame | None:
    rows_by_id: dict[str, tuple[str, dict]] = {}
    for envelope in iter_raw(data_dir, "commentThread"):
        page = CommentPage(endpoint=envelope["endpoint"], response=envelope["response"])
        if page.endpoint == "commentThreads.list":
            page_rows = flatten_comment_thread_page(page)
        elif page.endpoint == "comments.list":
            page_rows = flatten_reply_page(page)
        else:
            logger.warning("Endpoint de comentário desconhecido: %s; ignorando.", page.endpoint)
            continue
        collected_at = envelope["collected_at"]
        for row in page_rows:
            current = rows_by_id.get(row["comment_id"])
            if current is None or collected_at >= current[0]:
                rows_by_id[row["comment_id"]] = (collected_at, row)
    if not rows_by_id:
        logger.info("Nenhum registro raw de comentário.")
        return None
    return pd.DataFrame([row for _, row in rows_by_id.values()])


def build_search_hits(data_dir: Path) -> pd.DataFrame | None:
    rows = []
    for record in _ledger_sorted(data_dir):
        for rank, vid in enumerate(record["video_ids"], 1):
            rows.append(
                {
                    "search_id": record["search_id"],
                    "query": record["query"],
                    "month": record["month"],
                    "window_start": record["start"],
                    "window_end": record["end"],
                    "searched_at": record["searched_at"],
                    "rank": rank,
                    "video_id": vid,
                }
            )
    return pd.DataFrame(rows) if rows else None


def build_windows(data_dir: Path) -> pd.DataFrame | None:
    records = [{k: v for k, v in r.items() if k != "video_ids"} for r in _ledger_sorted(data_dir)]
    return pd.DataFrame(records) if records else None


def build_dataset(data_dir: Path) -> None:
    out_dir = Path(data_dir) / "derived"
    out_dir.mkdir(parents=True, exist_ok=True)
    builders = (
        ("videos", build_videos),
        ("channels", build_channels),
        ("comments", build_comments),
        ("search_hits", build_search_hits),
        ("windows", build_windows),
    )
    for name, builder in builders:
        df = builder(data_dir)
        if df is None:
            continue
        path = out_dir / f"{name}.parquet"
        df.to_parquet(path, index=False)
        logger.info("%s: %s linhas -> %s", name, len(df), path)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Constrói o dataset derivado (Parquet) de uma coleta.")
    parser.add_argument("--config", required=True, type=Path, help="Caminho do YAML da coleta")
    args = parser.parse_args(argv)
    setup_logging()
    build_dataset(load_config(args.config).data_dir)


if __name__ == "__main__":
    main()
