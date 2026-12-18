"""Pipeline da análise temporal.

1. Lê a config da análise e a da coleta (queries e intervalo de meses).
2. Lê vídeos, canais, janelas e a saída do pré-filtro de idioma.
3. Aplica o filtro de contexto a cada par (vídeo, query que o achou) e grava
   `video_query_context.parquet`.
4. Monta as séries mensais, grava em CSV e gera os PNGs: no geral, vídeos,
   canais e engajamento; por query, só vídeos.
5. Grava `resumo.json` com os totais.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from ytcollector.config import load_config
from ytcollector.logging_setup import setup_logging
from ytcollector.search import STATUS_POSSIBLY_TRUNCATED
from ytcollector.temporal.config import TemporalConfig, check_queries, load_temporal_config
from ytcollector.temporal.context_filter import ContextMatcher
from ytcollector.temporal.plots import RECORTE_LABELS, plot_engagement, plot_monthly
from ytcollector.temporal.series import (
    RECORTES,
    Frames,
    build_frames,
    general_series,
    month_range,
    query_series,
)

logger = logging.getLogger("ytcollector.temporal")

_REPO_ROOT = Path(__file__).resolve().parents[3]

# Pastas da saída e sufixo de cada recorte no nome dos PNGs.
GENERAL_DIR = "Análise Geral"
QUERY_DIR = "Vídeos por query"
RECORTE_FILE_SUFFIX = {
    "raw": "sem_filtros",
    "lang": "filtro_linguagem",
    "lang_context": "filtro_linguagem_contexto",
}
_VIDEO_COLUMNS = [
    "video_id", "channel_id", "published_at", "title", "description", "tags",
    "view_count", "like_count", "comment_count", "queries",
]


# --------------------------------------------------------------------------- #
# Entradas
# --------------------------------------------------------------------------- #

def _read_parquet(path: Path, columns: list[str], what: str) -> pd.DataFrame:
    if not path.exists():
        raise SystemExit(f"Arquivo de {what} não encontrado: {path} (ajuste o caminho na config)")
    df = pd.read_parquet(path)
    missing = sorted(set(columns) - set(df.columns))
    if missing:
        raise SystemExit(f"{path} não tem a(s) coluna(s) {missing}")
    return df[columns]


def _as_list(value: Any) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    return [str(v) for v in value]


# --------------------------------------------------------------------------- #
# Filtro de contexto
# --------------------------------------------------------------------------- #

def apply_context_filter(videos: pd.DataFrame, matcher: ContextMatcher) -> pd.DataFrame:
    """Uma linha por (vídeo, query que o achou): `context_method` e `context_pass`."""
    rows = []
    for video in videos.itertuples(index=False):
        queries = video.queries
        if not queries:
            continue
        prepared = matcher.prepare(video.title, video.description, video.tags)
        for query in queries:
            method = matcher.match(prepared, query)
            rows.append((video.video_id, query, method, method is not None))
    return pd.DataFrame(rows, columns=["video_id", "query", "context_method", "context_pass"])


# --------------------------------------------------------------------------- #
# Saídas
# --------------------------------------------------------------------------- #

def slug(text: str) -> str:
    return re.sub(r"[^0-9a-z]+", "_", text.casefold()).strip("_") or "query"


def _fmt_int(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


def _wide(long: pd.DataFrame, months: pd.PeriodIndex, metrics: list[str]) -> pd.DataFrame:
    """Linhas de um recorte (formato longo) -> DataFrame mês x métrica."""
    wide = long[long["metrica"].isin(metrics)].pivot(index="mes", columns="metrica", values="valor")
    wide.index = pd.PeriodIndex(wide.index, freq="M")
    return wide.reindex(months, fill_value=0)


def _png(folder: Path, recorte: str) -> Path:
    """`<pasta>/<nome da pasta>_<sufixo do recorte>.png`."""
    return folder / f"{folder.name}_{RECORTE_FILE_SUFFIX[recorte]}.png"


def _plot_general(
    long: pd.DataFrame,
    out_dir: Path,
    video_months: pd.PeriodIndex,
    channel_months: pd.PeriodIndex,
    collection_start: pd.Period,
) -> None:
    """Vídeos, canais e engajamento, cada um na sua pasta, um PNG por recorte."""
    for recorte in RECORTES:
        rows = long[long["recorte"] == recorte]
        label = RECORTE_LABELS[recorte]
        videos = _wide(rows, video_months, ["videos", "views", "likes", "comentarios"])
        channels = _wide(rows, channel_months, ["canais_novos"])["canais_novos"]
        n_videos = int(videos["videos"].sum())

        plot_monthly(
            videos["videos"],
            _png(out_dir / "Videos", recorte),
            title=f"Vídeos por mês · {label}",
            subtitle=f"Mês de publicação (UTC) · {_fmt_int(n_videos)} vídeos no período",
        )
        plot_monthly(
            channels,
            _png(out_dir / "Canais", recorte),
            title=f"Canais novos por mês de criação · {label}",
            subtitle=f"Canais com pelo menos um vídeo no recorte · {_fmt_int(channels.sum())} canais",
            vline=collection_start,
            vline_label="início da coleta",
        )
        plot_engagement(
            videos[["views", "likes", "comentarios"]],
            _png(out_dir / "Engajamento", recorte),
            title=f"Engajamento por mês de publicação · {label}",
            subtitle=f"Soma das contagens no dia da coleta · {_fmt_int(n_videos)} vídeos",
        )


def _plot_query_videos(
    long: pd.DataFrame,
    out_dir: Path,
    video_months: pd.PeriodIndex,
    query: str,
    truncated: pd.PeriodIndex,
) -> None:
    """Vídeos por mês de uma query, um PNG por recorte."""
    for recorte in RECORTES:
        videos = _wide(long[long["recorte"] == recorte], video_months, ["videos"])["videos"]
        plot_monthly(
            videos,
            _png(out_dir, recorte),
            title=f"{query} · Vídeos por mês · {RECORTE_LABELS[recorte]}",
            subtitle=f"Mês de publicação (UTC) · {_fmt_int(videos.sum())} vídeos no período",
            marked_months=truncated if recorte == "raw" else None,
            marked_label="janela possivelmente truncada pela API",
        )


def _totals(long: pd.DataFrame) -> dict[str, dict[str, int]]:
    sums = long.groupby(["recorte", "metrica"])["valor"].sum()
    return {r: {m: int(v) for m, v in sums[r].items()} for r in RECORTES if r in sums.index.get_level_values(0)}


def _git_commit_hash() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=_REPO_ROOT, capture_output=True, text=True, check=False
        )
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


# --------------------------------------------------------------------------- #
# Execução
# --------------------------------------------------------------------------- #

def run(config: TemporalConfig) -> dict[str, Any]:
    collection = load_config(config.collection_config)
    queries = [q.term for q in collection.queries]
    check_queries(config, queries)
    first_month = pd.Period(min(q.start_date for q in collection.queries), freq="M")
    last_month = pd.Period(collection.end_date - timedelta(days=1), freq="M")
    video_months = month_range(first_month, last_month)

    videos = _read_parquet(config.videos_path, _VIDEO_COLUMNS, "vídeos")
    videos = videos.assign(queries=videos["queries"].map(_as_list))
    channels = _read_parquet(config.channels_path, ["channel_id", "published_at"], "canais")
    windows = _read_parquet(config.windows_path, ["query", "month", "status"], "janelas")
    prefilter = _read_parquet(config.language_prefilter_path, ["video_id", "decision"], "pré-filtro de idioma")
    logger.info("Entradas: %s vídeos, %s canais, %s janelas, %s linhas do pré-filtro",
                len(videos), len(channels), len(windows), len(prefilter))

    not_in_prefilter = int((~videos["video_id"].isin(prefilter["video_id"])).sum())
    if not_in_prefilter:
        logger.warning("%s vídeo(s) sem linha no pré-filtro de idioma: contam como descartados", not_in_prefilter)
    kept_ids = set(prefilter.loc[prefilter["decision"] == "keep", "video_id"])

    data_queries = list(dict.fromkeys(q for qs in videos["queries"] for q in qs))
    extra = [q for q in data_queries if q not in queries]
    if extra:
        logger.warning("Query(s) nos dados fora da config da coleta (sem gráfico próprio): %s", extra)
    without_query = int((videos["queries"].map(len) == 0).sum())
    if without_query:
        logger.warning("%s vídeo(s) sem query associada: entram só em raw/lang no geral", without_query)

    logger.info("Aplicando o filtro de contexto...")
    matcher = ContextMatcher(queries + extra, config.context_filter)
    context = apply_context_filter(videos, matcher)

    out = config.output_dir
    out.mkdir(parents=True, exist_ok=True)
    context.to_parquet(out / "video_query_context.parquet", index=False)

    frames: Frames = build_frames(videos, kept_ids, context, channels)
    out_of_range = int((~frames.videos["mes"].isin(video_months)).sum())
    if out_of_range:
        logger.warning("%s vídeo(s) publicados fora de %s..%s não entram nas séries", out_of_range,
                       first_month, last_month)

    raw_channels = pd.Index(frames.videos["channel_id"].dropna().unique())
    channel_month = frames.channel_month.reindex(raw_channels)
    missing_channels = int(channel_month.isna().sum())
    if missing_channels:
        logger.warning("%s canal(is) sem data de criação em %s: ficam fora dos gráficos de canais",
                       missing_channels, config.channels_path)
    known_channel_months = channel_month.dropna()
    channel_first = min(known_channel_months.min(), first_month) if len(known_channel_months) else first_month
    channel_last = max(known_channel_months.max(), last_month) if len(known_channel_months) else last_month
    channel_months = month_range(channel_first, channel_last)

    null_engagement = {
        column: int(videos[column].isna().sum()) for column in ("view_count", "like_count", "comment_count")
    }
    if any(null_engagement.values()):
        logger.info("Contagens ausentes (fora da soma do engajamento): %s", null_engagement)

    logger.info("Montando as séries...")
    general = general_series(frames, video_months, channel_months)
    per_query = query_series(frames, queries, video_months)
    general_dir = out / GENERAL_DIR
    query_dir = out / QUERY_DIR
    general_dir.mkdir(exist_ok=True)
    query_dir.mkdir(exist_ok=True)
    general.to_csv(general_dir / "series.csv", index=False)
    per_query.to_csv(query_dir / "series.csv", index=False)

    logger.info("Gerando os gráficos...")
    _plot_general(general, general_dir, video_months, channel_months, first_month)
    truncated = windows[windows["status"] == STATUS_POSSIBLY_TRUNCATED]
    for query in queries:
        months = pd.PeriodIndex(truncated.loc[truncated["query"] == query, "month"].unique(), freq="M")
        _plot_query_videos(
            per_query[per_query["query"] == query],
            query_dir / slug(query),
            video_months,
            query,
            months,
        )

    method_label = context["context_method"].fillna("nenhum")
    methods = method_label.groupby(context["query"]).value_counts()
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": _git_commit_hash(),
        "config": config.to_dict(),
        "collection_id": collection.collection_id,
        "months": {"first": str(first_month), "last": str(last_month)},
        "inputs": {
            "videos": len(videos),
            "channels": len(channels),
            "prefilter_keep": len(kept_ids),
            "videos_without_prefilter_row": not_in_prefilter,
            "videos_without_query": without_query,
            "videos_out_of_range": out_of_range,
            "channels_without_creation_date": missing_channels,
            "null_engagement_counts": null_engagement,
        },
        "context_filter": {
            "pairs": len(context),
            "pass": int(context["context_pass"].sum()),
            "by_method": {m: int(n) for m, n in Counter(method_label).items()},
        },
        "totals": _totals(general),
        "queries": {
            q: {
                "totals": _totals(per_query[per_query["query"] == q]),
                "context_methods": {m: int(n) for m, n in methods[q].items()} if q in methods.index else {},
                "truncated_windows": int((truncated["query"] == q).sum()),
            }
            for q in queries
        },
    }
    (out / "resumo.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Pronto: %s", out)
    return summary


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Análise temporal da coleta (vídeos, canais novos, engajamento).")
    parser.add_argument("--config", required=True, type=Path, help="Caminho do YAML da análise")
    args = parser.parse_args(argv)
    setup_logging()
    summary = run(load_temporal_config(args.config))
    for recorte, metrics in summary["totals"].items():
        logger.info("%-13s vídeos=%s canais=%s", recorte, metrics.get("videos"), metrics.get("canais_novos"))


if __name__ == "__main__":
    main()
