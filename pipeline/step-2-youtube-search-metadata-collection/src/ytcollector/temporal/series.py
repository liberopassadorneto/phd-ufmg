"""Séries mensais de vídeos, canais novos e engajamento, por recorte.

Recortes:
- `raw`: todos os vídeos;
- `lang`: vídeos mantidos pelo pré-filtro de idioma;
- `lang_context`: `lang` e que passam no filtro de contexto. No geral, o vídeo
  passa se citar pelo menos uma das queries que o acharam; por query, se citar
  aquela query.

Métricas (uma linha por mês, meses vazios = 0). No geral, todas; por query, só
`videos`:
- `videos`: vídeos únicos pelo mês de publicação (UTC);
- `canais_novos`: canais distintos com pelo menos um vídeo no recorte, pelo mês
  de criação do canal;
- `views`, `likes`, `comentarios`: soma das contagens dos vídeos pelo mês de
  publicação. Valores ausentes (contagem oculta) não entram na soma.

As funções recebem DataFrames já carregados e são puras, para serem testadas sem
arquivos.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

RECORTES = ("raw", "lang", "lang_context")
ENGAGEMENT_METRICS = {"views": "view_count", "likes": "like_count", "comentarios": "comment_count"}
METRICS = ("videos", "canais_novos", *ENGAGEMENT_METRICS)


def to_month(values: pd.Series) -> pd.Series:
    """Datas ISO (UTC) -> Period mensal. Valores inválidos viram NaT.

    `format="ISO8601"` é obrigatório: a API mistura datas com e sem fração de
    segundo (`...:23.694836Z` e `...:16Z`). Sem ele, o pandas deduz o formato
    pela primeira linha e o `coerce` anula as que não seguem esse formato."""
    stamps = pd.to_datetime(values, utc=True, errors="coerce", format="ISO8601")
    return stamps.dt.tz_convert(None).dt.to_period("M")


def month_range(first: pd.Period, last: pd.Period) -> pd.PeriodIndex:
    return pd.period_range(first, last, freq="M", name="mes")


@dataclass(frozen=True)
class Frames:
    """Tabelas prontas para as séries.

    `videos`: uma linha por vídeo (`video_id`, `channel_id`, `mes`, contagens de
    engajamento, `lang`, `context_any`).
    `pairs`: uma linha por (vídeo, query que o achou), com as mesmas colunas do
    vídeo mais `query` e `context_pass`.
    `channel_month`: `channel_id` -> mês de criação do canal.
    """

    videos: pd.DataFrame
    pairs: pd.DataFrame
    channel_month: pd.Series


def build_frames(
    videos: pd.DataFrame,
    kept_ids: set[str],
    context: pd.DataFrame,
    channels: pd.DataFrame,
) -> Frames:
    """`videos`: o videos.parquet da coleta. `kept_ids`: vídeos `keep` do
    pré-filtro. `context`: (`video_id`, `query`, `context_pass`). `channels`: o
    channels.parquet (`channel_id`, `published_at`)."""
    base = videos[["video_id", "channel_id", "published_at", "queries", *ENGAGEMENT_METRICS.values()]].copy()
    base["mes"] = to_month(base["published_at"])
    base["lang"] = base["video_id"].isin(kept_ids)

    pairs = base.drop(columns=["published_at"]).explode("queries").rename(columns={"queries": "query"})
    pairs = pairs.dropna(subset=["query"])
    pairs = pairs.merge(context[["video_id", "query", "context_pass"]], on=["video_id", "query"], how="left")
    pairs["context_pass"] = pairs["context_pass"].fillna(False).astype(bool)

    any_pass = pairs.groupby("video_id")["context_pass"].any()
    base["context_any"] = base["video_id"].map(any_pass).fillna(False).astype(bool)

    channel_month = to_month(channels.set_index("channel_id")["published_at"])
    return Frames(
        videos=base.drop(columns=["published_at", "queries"]).reset_index(drop=True),
        pairs=pairs.reset_index(drop=True),
        channel_month=channel_month,
    )


def select(df: pd.DataFrame, recorte: str, context_column: str) -> pd.DataFrame:
    if recorte == "raw":
        return df
    if recorte == "lang":
        return df[df["lang"]]
    if recorte == "lang_context":
        return df[df["lang"] & df[context_column]]
    raise ValueError(f"Recorte desconhecido: {recorte!r}")


def video_metrics(df: pd.DataFrame, months: pd.PeriodIndex) -> pd.DataFrame:
    """Vídeos e engajamento por mês de publicação. `df` tem um vídeo por linha."""
    in_range = df[df["mes"].isin(months)]
    grouped = in_range.groupby("mes")
    out = pd.DataFrame(index=months)
    out["videos"] = grouped["video_id"].nunique().reindex(months, fill_value=0)
    for metric, column in ENGAGEMENT_METRICS.items():
        out[metric] = grouped[column].sum(min_count=0).reindex(months, fill_value=0)
    return out.fillna(0).astype("int64")


def channel_metrics(df: pd.DataFrame, channel_month: pd.Series, months: pd.PeriodIndex) -> pd.Series:
    """Canais distintos do recorte pelo mês de criação. Canais sem data ficam de fora."""
    created = channel_month.reindex(df["channel_id"].dropna().unique()).dropna()
    return created.value_counts().reindex(months, fill_value=0).rename("canais_novos").astype("int64")


def _long(wide: pd.DataFrame, **keys: str) -> pd.DataFrame:
    out = wide.rename_axis("mes").reset_index().melt(id_vars="mes", var_name="metrica", value_name="valor")
    out["mes"] = out["mes"].astype(str)
    for name, value in reversed(keys.items()):
        out.insert(0, name, value)
    return out


def _series_for(
    df: pd.DataFrame,
    channel_month: pd.Series,
    video_months: pd.PeriodIndex,
    channel_months: pd.PeriodIndex,
) -> tuple[pd.DataFrame, pd.Series]:
    return video_metrics(df, video_months), channel_metrics(df, channel_month, channel_months)


def general_series(
    frames: Frames, video_months: pd.PeriodIndex, channel_months: pd.PeriodIndex
) -> pd.DataFrame:
    """Formato longo: recorte, mes, metrica, valor."""
    parts = []
    for recorte in RECORTES:
        subset = select(frames.videos, recorte, "context_any")
        videos, channels = _series_for(subset, frames.channel_month, video_months, channel_months)
        parts.append(_long(videos, recorte=recorte))
        parts.append(_long(channels.to_frame(), recorte=recorte))
    return pd.concat(parts, ignore_index=True)


def query_series(frames: Frames, queries: list[str], video_months: pd.PeriodIndex) -> pd.DataFrame:
    """Só a métrica `videos`, por query. Formato longo: query, recorte, mes, metrica, valor."""
    parts = []
    for query in queries:
        of_query = frames.pairs[frames.pairs["query"] == query]
        for recorte in RECORTES:
            subset = select(of_query, recorte, "context_pass")
            videos = video_metrics(subset, video_months)[["videos"]]
            parts.append(_long(videos, query=query, recorte=recorte))
    return pd.concat(parts, ignore_index=True)
