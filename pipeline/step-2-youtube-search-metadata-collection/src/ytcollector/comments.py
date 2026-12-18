"""Coleta e achatamento de comentários (commentThreads) e replies (comments).

`fetch_comment_threads` faz I/O: pagina `commentThreads().list` e, para cada
thread com replies, pagina `comments().list` também — devolve as páginas cruas
(nunca achatadas) para serem persistidas por `storage.append_raw`. As funções
`flatten_*` são puras e usadas só por scripts/build_dataset.py.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from googleapiclient.errors import HttpError

from ytcollector.api import YouTubeAPIManager

logger = logging.getLogger("ytcollector.comments")


@dataclass
class CommentPage:
    """Uma resposta crua e completa de um dos dois endpoints de comentários."""

    endpoint: str  # "commentThreads.list" ou "comments.list"
    response: dict


def fetch_replies(api: YouTubeAPIManager, comment_id: str) -> list[CommentPage]:
    method = lambda client, **kw: client.comments().list(**kw)
    pages: list[CommentPage] = []
    page_token: str | None = None
    while True:
        try:
            resp = api.make_api_request(
                method,
                part="snippet",
                parentId=comment_id,
                maxResults=100,
                pageToken=page_token,
                textFormat="plainText",
            )
        except HttpError:
            logger.error("Erro ao coletar replies de %s; interrompendo este ramo.", comment_id)
            break
        if resp is None:
            break
        pages.append(CommentPage(endpoint="comments.list", response=resp))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return pages


def fetch_comment_threads(api: YouTubeAPIManager, video_id: str) -> list[CommentPage]:
    """Pagina commentThreads().list para um vídeo, buscando também as replies de
    cada thread com totalReplyCount > 0. Retorna todas as páginas cruas (threads +
    replies), na ordem em que foram obtidas."""
    method = lambda client, **kw: client.commentThreads().list(**kw)
    pages: list[CommentPage] = []
    page_token: str | None = None
    while True:
        try:
            resp = api.make_api_request(
                method,
                part="snippet,replies",
                videoId=video_id,
                maxResults=100,
                pageToken=page_token,
                textFormat="plainText",
            )
        except HttpError as e:
            try:
                razao = json.loads(e.content)["error"]["errors"][0]["reason"]
            except Exception:
                razao = ""
            if e.resp.status == 404 or razao == "commentsDisabled":
                logger.info("Sem comentários acessíveis em %s; pulando.", video_id)
                return pages
            raise
        if resp is None:
            break
        pages.append(CommentPage(endpoint="commentThreads.list", response=resp))
        for item in resp.get("items", []):
            if item["snippet"]["totalReplyCount"] > 0:
                comment_id = item["snippet"]["topLevelComment"]["id"]
                pages.extend(fetch_replies(api, comment_id))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return pages


def flatten_comment_thread_page(page: CommentPage) -> list[dict]:
    """Achata uma página de commentThreads().list em linhas de comentários
    top-level. Pura; usada só por scripts/build_dataset.py."""
    rows = []
    for item in page.response.get("items", []):
        ci = item["snippet"]["topLevelComment"]["snippet"]
        rows.append(
            {
                "comment_id": item["snippet"]["topLevelComment"]["id"],
                "video_id": ci.get("videoId"),
                "channel_id": ci.get("channelId"),
                "author": ci.get("authorDisplayName"),
                "author_channel_id": ci.get("authorChannelId", {}).get("value"),
                "comment": ci.get("textDisplay"),
                "published_at": ci.get("publishedAt"),
                "updated_at": ci.get("updatedAt", ""),
                "like_count": ci.get("likeCount"),
                "is_reply": False,
                "parent_id": None,
            }
        )
    return rows


def flatten_reply_page(page: CommentPage) -> list[dict]:
    """Achata uma página de comments().list (replies). Pura; usada só por
    scripts/build_dataset.py."""
    rows = []
    for item in page.response.get("items", []):
        ri = item["snippet"]
        rows.append(
            {
                "comment_id": item["id"],
                "video_id": ri.get("videoId"),
                "channel_id": ri.get("channelId"),
                "author": ri.get("authorDisplayName"),
                "author_channel_id": ri.get("authorChannelId", {}).get("value"),
                "comment": ri.get("textDisplay"),
                "published_at": ri.get("publishedAt"),
                "updated_at": ri.get("updatedAt", ""),
                "like_count": ri.get("likeCount"),
                "is_reply": True,
                "parent_id": ri.get("parentId"),
            }
        )
    return rows
