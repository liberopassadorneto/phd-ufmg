"""API falsa do YouTube para testar a coleta sem rede.

`FakeYouTube` guarda um pequeno mundo: os resultados de busca de cada query em
cada janela e os detalhes de vídeos e canais. `FakeAPI` imita o
`YouTubeAPIManager.make_api_request`: chama a mesma lambda que o código real
(`client.search().list(**kw)`) sobre um cliente falso.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pytest

from ytcollector.config import Config, Query


@dataclass
class FakeYouTube:
    # (query, publishedAfter, publishedBefore) -> IDs devolvidos, em ordem
    searches: dict[tuple[str, str, str], list[str]] = field(default_factory=dict)
    videos: dict[str, dict] = field(default_factory=dict)
    channels: dict[str, dict] = field(default_factory=dict)
    page_size: int = 50

    def add_search(self, query: str, start: str, end: str, ids: list[str]) -> None:
        self.searches[(query, f"{start}T00:00:00Z", f"{end}T00:00:00Z")] = ids

    def add_video(self, vid: str, *, duration: str = "PT1M", channel: str = "UC1", live: dict | None = None,
                  stats: dict | None = None, broadcast: str = "none") -> None:
        item = {
            "id": vid,
            "snippet": {
                "publishedAt": "2026-08-10T12:00:00Z",
                "channelId": channel,
                "title": f"título {vid}",
                "description": f"descrição {vid}",
                "categoryId": "22",
                "liveBroadcastContent": broadcast,
            },
            "contentDetails": {"duration": duration, "caption": "false"},
            "statistics": stats if stats is not None else {"viewCount": "10", "likeCount": "1", "commentCount": "0"},
        }
        if live:
            item["liveStreamingDetails"] = live
        self.videos[vid] = item
        self.channels.setdefault(channel, {
            "id": channel,
            "snippet": {"title": f"canal {channel}", "description": "", "publishedAt": "2020-01-01T00:00:00Z"},
            "statistics": {"viewCount": "100", "subscriberCount": "5", "videoCount": "3",
                           "hiddenSubscriberCount": False},
        })

    def handle(self, resource: str, kw: dict) -> dict:
        if resource == "search":
            ids = self.searches.get((kw["q"], kw["publishedAfter"], kw["publishedBefore"]), [])
            page = int(kw.get("pageToken") or 0)
            chunk = ids[page * self.page_size : (page + 1) * self.page_size]
            resp = {
                "pageInfo": {"totalResults": len(ids) * 10, "resultsPerPage": self.page_size},
                "items": [{"id": {"videoId": vid}, "snippet": {"publishedAt": "2026-08-10T12:00:00Z"}} for vid in chunk],
            }
            if (page + 1) * self.page_size < len(ids):
                resp["nextPageToken"] = str(page + 1)
            return resp
        ids = kw["id"].split(",")
        pool = self.videos if resource == "videos" else self.channels
        return {"items": [pool[i] for i in ids if i in pool]}


class _Request:
    def __init__(self, api: FakeAPI, resource: str, kwargs: dict):
        self.api, self.resource, self.kwargs = api, resource, kwargs
        self.methodId = f"youtube.{resource}.list"

    def execute(self) -> dict:
        return self.api.world.handle(self.resource, self.kwargs)


class _Resource:
    def __init__(self, api: FakeAPI, name: str):
        self.api, self.name = api, name

    def list(self, **kwargs) -> _Request:
        return _Request(self.api, self.name, kwargs)


class _Client:
    def __init__(self, api: FakeAPI):
        self.api = api

    def search(self):
        return _Resource(self.api, "search")

    def videos(self):
        return _Resource(self.api, "videos")

    def channels(self):
        return _Resource(self.api, "channels")


class FakeAPI:
    def __init__(self, world: FakeYouTube):
        self.world = world
        self.client = _Client(self)
        self.quota_waits = 0
        self.calls: list[tuple[str, dict]] = []
        # Hook opcional chamado antes de cada requisição (para simular esperas de quota).
        self.before_request = None

    def make_api_request(self, method_func, **kwargs):
        request = method_func(self.client, **kwargs)
        self.calls.append((request.resource, kwargs))
        if self.before_request:
            self.before_request(request.resource, kwargs)
        return request.execute()

    def count(self, resource: str) -> int:
        return sum(1 for r, _ in self.calls if r == resource)


@pytest.fixture
def world() -> FakeYouTube:
    return FakeYouTube()


def make_config(data_dir: Path, queries: list[tuple[str, str]], end: str, **overrides) -> Config:
    values = dict(
        comments_collection_mode=False,
        collection_id="teste",
        region_code="BR",
        relevance_language="pt",
        end_date=date.fromisoformat(end),
        order="relevance",
        queries=tuple(Query(term, date.fromisoformat(start)) for term, start in queries),
        data_dir=data_dir,
    )
    values.update(overrides)
    return Config(**values)
