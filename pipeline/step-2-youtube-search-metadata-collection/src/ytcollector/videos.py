"""Detalhes de vídeos e canais: busca em lote e achatamento.

As funções `fetch_*` fazem I/O e devolvem as respostas cruas da API, em lotes de
até 50 IDs (cada chamada custa 1 unidade de quota, com 1 ou 50 IDs). Elas pedem só
as partes e os campos usados pela pesquisa (docs/plano-coleta-v2.md, seção 7).
As demais funções são puras: os acessores usados na coleta e as `flatten_*`,
usadas só por `ytcollector.dataset`.
"""

from __future__ import annotations

import logging
from typing import Iterator, Sequence

from ytcollector.api import YouTubeAPIManager
from ytcollector.classify import parse_iso8601_duration_to_seconds

logger = logging.getLogger("ytcollector.videos")

BATCH_SIZE = 50

VIDEO_PART = "snippet,contentDetails,statistics,liveStreamingDetails"
VIDEO_FIELDS = (
    "items(id,"
    "snippet(publishedAt,channelId,title,description,tags,categoryId,defaultLanguage,"
    "defaultAudioLanguage,liveBroadcastContent),"
    "contentDetails(duration,caption),"
    "statistics(viewCount,likeCount,commentCount),"
    "liveStreamingDetails/actualStartTime)"
)
CHANNEL_PART = "snippet,statistics"
CHANNEL_FIELDS = (
    "items(id,snippet(title,description,publishedAt,country),"
    "statistics(viewCount,subscriberCount,hiddenSubscriberCount,videoCount))"
)

LIVE_NONE = "none"
LIVE_PAST = "past"


def chunked(values: Sequence[str], size: int = BATCH_SIZE) -> Iterator[list[str]]:
    for start in range(0, len(values), size):
        yield list(values[start : start + size])


def _fetch_batches(api: YouTubeAPIManager, method, ids: Sequence[str], part: str, fields: str) -> list[dict]:
    responses = []
    for batch in chunked(ids):
        # Sem maxResults: a API não aceita esse parâmetro junto com `id`.
        resp = api.make_api_request(method, part=part, id=",".join(batch), fields=fields)
        responses.append(resp if resp is not None else {"items": []})
    return responses


def fetch_videos(api: YouTubeAPIManager, video_ids: Sequence[str]) -> list[dict]:
    """Respostas cruas de `videos.list`, uma por lote. Vídeos removidos ou privados
    simplesmente não aparecem em `items`."""
    method = lambda client, **kw: client.videos().list(**kw)
    return _fetch_batches(api, method, video_ids, VIDEO_PART, VIDEO_FIELDS)


def fetch_channels(api: YouTubeAPIManager, channel_ids: Sequence[str]) -> list[dict]:
    """Respostas cruas de `channels.list`, uma por lote."""
    method = lambda client, **kw: client.channels().list(**kw)
    return _fetch_batches(api, method, channel_ids, CHANNEL_PART, CHANNEL_FIELDS)


# ------------------------------------------------------------------ acessores


def get_channel_id(item: dict) -> str | None:
    return item.get("snippet", {}).get("channelId")


def get_duration_seconds(item: dict) -> int:
    return parse_iso8601_duration_to_seconds(item.get("contentDetails", {}).get("duration"))


def live_status(item: dict) -> str:
    """`none`, `past` (foi ao ar como live ou estreia), `live` ou `upcoming`.

    A API não separa live de estreia: as duas têm `liveStreamingDetails`."""
    broadcast = item.get("snippet", {}).get("liveBroadcastContent") or LIVE_NONE
    if broadcast != LIVE_NONE:
        return broadcast
    if item.get("liveStreamingDetails", {}).get("actualStartTime"):
        return LIVE_PAST
    return LIVE_NONE


def _int_or_none(value: object) -> int | None:
    """Estatística da API (string) como inteiro; None se a API não devolveu o campo,
    para não confundir "zero" com "oculto" ou "ausente"."""
    if value is None or value == "":
        return None
    return int(value)


# ------------------------------------------------------------------ achatamento


def flatten_video(item: dict) -> dict:
    """Um item de `videos.list` nas colunas do dataset (sem a proveniência)."""
    sn = item.get("snippet", {})
    cd = item.get("contentDetails", {})
    stat = item.get("statistics", {})
    caption = cd.get("caption")
    return {
        "video_id": item["id"],
        "channel_id": sn.get("channelId"),
        "published_at": sn.get("publishedAt"),
        "title": sn.get("title"),
        "description": sn.get("description"),
        "tags": list(sn.get("tags", [])),
        "category_id": sn.get("categoryId"),
        "duration": cd.get("duration"),
        "caption": None if caption is None else caption == "true",
        "live_status": live_status(item),
        "default_language": sn.get("defaultLanguage"),
        "default_audio_language": sn.get("defaultAudioLanguage"),
        "view_count": _int_or_none(stat.get("viewCount")),
        "like_count": _int_or_none(stat.get("likeCount")),
        "comment_count": _int_or_none(stat.get("commentCount")),
    }


def flatten_channel(item: dict) -> dict:
    """Um item de `channels.list` nas colunas do dataset (sem a proveniência)."""
    sn = item.get("snippet", {})
    stat = item.get("statistics", {})
    hidden = bool(stat.get("hiddenSubscriberCount", False))
    return {
        "channel_id": item["id"],
        "title": sn.get("title"),
        "description": sn.get("description"),
        "published_at": sn.get("publishedAt"),
        "country": sn.get("country"),
        "subscriber_count": None if hidden else _int_or_none(stat.get("subscriberCount")),
        "video_count": _int_or_none(stat.get("videoCount")),
        "view_count": _int_or_none(stat.get("viewCount")),
    }
