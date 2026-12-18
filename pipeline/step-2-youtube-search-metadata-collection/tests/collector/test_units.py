"""Funções puras e de estado: detalhes, classificação, trava da coleta e cache da v1."""

import pandas as pd
import pytest
from conftest import FakeAPI, make_config

from ytcollector import state
from ytcollector.classify import (
    METHOD_CACHE_V1,
    METHOD_DURATION,
    METHOD_HTTP,
    ClassificationStats,
    classify_item,
)
from ytcollector.config import ReuseConfig
from ytcollector.reuse import (
    SOURCE_DISCARDED_IN_RV,
    SOURCE_DISCARDED_IN_SHORTS,
    SOURCE_SAVED,
    ReuseError,
    build_classification_cache,
    merge_v1_labels,
)
from ytcollector.videos import (
    CHANNEL_FIELDS,
    CHANNEL_PART,
    VIDEO_FIELDS,
    VIDEO_PART,
    chunked,
    fetch_videos,
    flatten_channel,
    flatten_video,
    live_status,
)

# ------------------------------------------------------------------ videos.py


def test_chunked():
    assert [len(c) for c in chunked([str(i) for i in range(120)])] == [50, 50, 20]
    assert list(chunked([])) == []


def test_fetch_videos_batches_of_50_with_fields(world):
    for i in range(60):
        world.add_video(f"v{i}")
    api = FakeAPI(world)
    responses = fetch_videos(api, [f"v{i}" for i in range(60)] + ["sumiu"])
    assert [len(r["items"]) for r in responses] == [50, 10]
    for _, kwargs in api.calls:
        assert kwargs["part"] == VIDEO_PART and kwargs["fields"] == VIDEO_FIELDS
        assert "maxResults" not in kwargs
    assert "status" not in VIDEO_PART and "topicDetails" not in VIDEO_PART
    assert "caption" in VIDEO_FIELDS
    assert CHANNEL_PART == "snippet,statistics" and "brandingSettings" not in CHANNEL_FIELDS


def test_flatten_video_columns_and_missing_stats():
    item = {
        "id": "x",
        "snippet": {"publishedAt": "2026-08-10T00:00:00Z", "channelId": "UC", "title": "t", "description": "d",
                    "tags": ["a"], "categoryId": "27", "defaultLanguage": "pt-BR", "liveBroadcastContent": "none"},
        "contentDetails": {"duration": "PT5M", "caption": "true"},
        "statistics": {"viewCount": "0", "commentCount": "3"},
    }
    row = flatten_video(item)
    assert list(row) == [
        "video_id", "channel_id", "published_at", "title", "description", "tags", "category_id", "duration",
        "caption", "live_status", "default_language", "default_audio_language", "view_count", "like_count",
        "comment_count",
    ]
    assert row["view_count"] == 0  # zero de verdade
    assert row["like_count"] is None  # oculto ou ausente: vazio, não zero
    assert row["caption"] is True and row["default_audio_language"] is None


@pytest.mark.parametrize(
    ("broadcast", "live", "expected"),
    [
        ("none", None, "none"),
        ("none", {"actualStartTime": "2026-01-01T00:00:00Z"}, "past"),
        ("live", {"actualStartTime": "2026-01-01T00:00:00Z"}, "live"),
        ("upcoming", {}, "upcoming"),
    ],
)
def test_live_status(broadcast, live, expected):
    item = {"snippet": {"liveBroadcastContent": broadcast}}
    if live is not None:
        item["liveStreamingDetails"] = live
    assert live_status(item) == expected


def test_flatten_channel_hidden_subscribers():
    item = {"id": "UC", "snippet": {"title": "c"},
            "statistics": {"viewCount": "9", "subscriberCount": "0", "hiddenSubscriberCount": True, "videoCount": "2"}}
    row = flatten_channel(item)
    assert row["subscriber_count"] is None and row["view_count"] == 9 and row["country"] is None


# ------------------------------------------------------------------ classify.py


def test_classify_item_order():
    calls = []

    def fake_http(vid, stats):
        calls.append(vid)
        return "short", 200

    stats = ClassificationStats()
    cache = {"cached": "rv"}
    assert classify_item("cached", 30, cache, stats, http_check=fake_http).method == METHOD_CACHE_V1
    long = classify_item("long", 241, cache, stats, http_check=fake_http)
    assert (long.format, long.method) == ("rv", METHOD_DURATION)
    short = classify_item("s", 240, cache, stats, http_check=fake_http)
    assert (short.format, short.method, short.http_status) == ("short", METHOD_HTTP, 200)
    assert calls == ["s"]


# ------------------------------------------------------------------ state.py


def test_collection_lock(tmp_path):
    assert state.ensure_collection(tmp_path, "v2", "hash1") is False
    assert state.ensure_collection(tmp_path, "v2", "hash1") is False
    with pytest.raises(state.CollectionMismatchError, match="pertence à coleta"):
        state.ensure_collection(tmp_path, "outra", "hash1")
    with pytest.raises(state.CollectionMismatchError, match="config mudou"):
        state.ensure_collection(tmp_path, "v2", "hash2")
    assert state.ensure_collection(tmp_path, "v2", "hash2", allow_config_change=True) is True


def test_executions_and_ledger_tolerate_cut_lines(tmp_path):
    state.record_execution_start(tmp_path, run_id="r1", mode="videos")
    state.record_execution_end(tmp_path, "r1", "interrupted", "Ctrl+C")
    state.record_execution_start(tmp_path, run_id="r2", mode="videos")
    executions = state.load_executions(tmp_path)
    assert [(e["run_id"], e["status"]) for e in executions] == [("r1", "interrupted"), ("r2", "sem_registro_de_fim")]

    state.append_window(tmp_path, {"query": "A", "start": "2026-08-01", "end": "2026-09-01", "items": 1})
    with (tmp_path / "state" / state.WINDOWS_FILE).open("a", encoding="utf-8") as f:
        f.write('{"query": "B", "sta')  # linha cortada por uma interrupção
    assert [w["query"] for w in state.load_windows(tmp_path)] == ["A"]


# ------------------------------------------------------------------ reuse.py


def test_merge_v1_labels():
    saved = {"s1": "short", "r1": "rv"}
    shorts_pass = ["s1", "x_rv", "both", "r1"]  # x_rv e both foram descartados na passada Shorts (eram RV)
    rv_pass = ["r1", "x_short", "both", "s1"]  # x_short e both foram descartados na passada RV (eram Short)
    labels, conflicts = merge_v1_labels(saved, shorts_pass, rv_pass)
    assert labels == {
        "s1": ("short", SOURCE_SAVED),
        "r1": ("rv", SOURCE_SAVED),
        "x_rv": ("rv", SOURCE_DISCARDED_IN_SHORTS),
        "x_short": ("short", SOURCE_DISCARDED_IN_RV),
    }
    assert conflicts == 1  # "both" tem rótulos contraditórios e fica de fora


def test_build_classification_cache(tmp_path):
    parquet = tmp_path / "v1.parquet"
    pd.DataFrame({"video_id": ["s1", "r1"], "collection_format": ["shorts", "rv"]}).to_parquet(parquet)
    shorts_list = tmp_path / "shorts.txt"
    shorts_list.write_text("s1\nx_rv\n", encoding="utf-8")
    config = make_config(tmp_path / "v2", [("A", "2026-08-01")], "2026-09-01",
                         reuse=ReuseConfig(v1_videos_parquet=parquet, v1_processed_lists={"shorts": shorts_list}))
    meta = build_classification_cache(config)
    assert meta["entries"] == 3 and meta["by_format"] == {"short": 1, "rv": 2}
    assert state.load_classification_cache(config.data_dir) == {"s1": "short", "r1": "rv", "x_rv": "rv"}
    assert state.load_classification_cache_meta(config.data_dir)["sources"][0]["videos"] == 2


def test_processed_lists_require_the_parquet(tmp_path):
    lst = tmp_path / "rv.txt"
    lst.write_text("a\n", encoding="utf-8")
    config = make_config(tmp_path, [("A", "2026-08-01")], "2026-09-01",
                         reuse=ReuseConfig(v1_processed_lists={"rv": lst}))
    with pytest.raises(ReuseError, match="exigem"):
        build_classification_cache(config)
