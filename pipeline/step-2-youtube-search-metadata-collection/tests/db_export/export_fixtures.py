"""Coleta mínima em disco e linhas de exportação, para os testes de db_export."""

from datetime import date, datetime, timezone

import pandas as pd

from ytcollector import state, storage
from ytcollector.config import Config, Query
from ytcollector.dataset import build_channels, build_videos
from ytcollector.db_export import rows as r
from ytcollector.temporal.config import ContextFilterConfig

COLLECTED = "2026-10-20T16:41:10.734395+00:00"
EXPORTED_AT = datetime(2026, 11, 10, 18, 0, tzinfo=timezone.utc)


def config_for(data_dir) -> Config:
    return Config(
        comments_collection_mode=False,
        collection_id="coleta_teste",
        region_code="BR",
        relevance_language="pt",
        end_date=date(2026, 10, 1),
        order="relevance",
        queries=(Query("Ozempic", date(2026, 8, 1)), Query("Wegovy", date(2026, 8, 1))),
        data_dir=data_dir,
    )


def video_item(video_id, *, channel="c1", title="Título", tags=None, duration="PT1M30S", caption="false", stats=None):
    return {
        "id": video_id,
        "snippet": {
            "publishedAt": "2026-09-17T23:56:36Z",
            "channelId": channel,
            "title": title,
            "description": "Descrição",
            "tags": tags or [],
            "categoryId": "27",
            "defaultLanguage": "pt-BR",
            "defaultAudioLanguage": "pt-BR",
            "liveBroadcastContent": "none",
        },
        "contentDetails": {"duration": duration, "caption": caption} if duration else {"caption": caption},
        "statistics": stats if stats is not None else {"viewCount": "100", "likeCount": "10", "commentCount": "1"},
    }


def window_record(search_id, query, start, end, searched_at, video_ids, **extra):
    return {
        "search_id": search_id,
        "run_id": "20261020_120000",
        "query": query,
        "month": start[:7],
        "start": start,
        "end": end,
        "searched_at": searched_at,
        "pages": 1,
        "page_sizes": [len(video_ids)],
        "items": len(video_ids),
        "duplicates": 0,
        "restarts": 0,
        "total_results_estimate": 1000,
        "end_reason": "sem_proxima_pagina",
        "status": extra.get("status", "completa"),
        "reasons": extra.get("reasons", []),
        "new_videos": len(video_ids),
        "already_in_v2": 0,
        "unavailable": 0,
        "from_cache": 0,
        "video_ids": video_ids,
    }


def write_collection(tmp_path):
    """Coleta mínima: 2 vídeos com detalhe, 1 indisponível, 2 canais e 2 janelas."""
    collected_at = datetime.fromisoformat(COLLECTED)
    storage.append_raw(
        tmp_path,
        "video",
        "videos.list",
        {
            "items": [
                video_item("v1", tags=["ozempic", "Ozempic", "ozempic", " ", "dieta\x00"], title="Ti\x00tulo"),
                video_item("v2", channel="c2", duration=None, caption="true", stats={"viewCount": "5"}),
            ]
        },
        collected_at=collected_at,
    )
    storage.append_raw(
        tmp_path,
        "channel",
        "channels.list",
        {"items": [{"id": "c1", "snippet": {"title": "Canal Um"}}, {"id": "c2", "snippet": {"title": "C" * 300}}]},
        collected_at=collected_at,
    )
    for vid, fmt in (("v1", "short"), ("v2", "rv")):
        storage.append_raw(
            tmp_path,
            "classification",
            "classify",
            {"video_id": vid, "format": fmt, "method": "duracao"},
            collected_at=collected_at,
        )
    state.append_window(
        tmp_path,
        window_record("s-sep", "Ozempic", "2026-09-01", "2026-10-01", "2026-10-20T13:00:00-03:00", ["v1", "gone"]),
    )
    state.append_window(
        tmp_path,
        window_record(
            "s-aug",
            "Wegovy",
            "2026-08-01",
            "2026-09-01",
            "2026-10-20T12:00:00-03:00",
            ["v2", "v1"],
            status="possivelmente_truncada",
            reasons=["ultima_pagina_cheia"],
        ),
    )
    return tmp_path


def default_prefilter():
    return pd.DataFrame(
        {"video_id": ["v1", "v2"], "decision": ["keep", "discard"], "p_pt": [0.123456789, float("nan")]}
    )


def build_export_rows(data_dir, prefilter=None, executions=None, context_filter=None):
    """Sem `context_filter`, o filtro sem variantes: v1 (tag `ozempic`) passa e v2 não."""
    return r.build_rows(
        config_for(data_dir),
        videos=build_videos(data_dir),
        channels=build_channels(data_dir),
        windows=state.load_windows(data_dir),
        executions=executions or [],
        prefilter=default_prefilter() if prefilter is None else prefilter,
        prefilter_info={"config_hash": "abc"},
        context_filter=ContextFilterConfig() if context_filter is None else context_filter,
        context_info={"rule": "any_collection_query"},
        pipeline_version="ytcollector-0.1.0",
        exporter_git_commit="deadbeef",
        exported_at=EXPORTED_AT,
    )
