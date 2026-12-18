from datetime import datetime, timezone
from decimal import Decimal

import pandas as pd
import pytest

from export_fixtures import COLLECTED, EXPORTED_AT, build_export_rows as _build, video_item as _video
from ytcollector import storage
from ytcollector.dataset import build_videos
from ytcollector.db_export import rows as r
from ytcollector.temporal.config import ContextFilterConfig, FuzzyConfig


def test_search_runs_follow_the_ledger(collection):
    rows = _build(collection)
    assert rows.queries == ["Ozempic", "Wegovy"]
    by_id = {s.search_id: s for s in rows.search_runs}
    aug = by_id["s-aug"]
    assert aug.query_text == "Wegovy"
    assert aug.published_after == datetime(2026, 8, 1, tzinfo=timezone.utc)
    assert aug.published_before == datetime(2026, 9, 1, tzinfo=timezone.utc)
    assert aug.max_results == 50
    assert (aug.order_by, aug.region_code, aug.relevance_language) == ("relevance", "BR", "pt")
    assert aug.additional_parameters["search_id"] == "s-aug"
    assert aug.additional_parameters["collection_id"] == "coleta_teste"
    assert aug.additional_parameters["truncation_status"] == "possivelmente_truncada"
    assert aug.additional_parameters["truncation_reasons"] == ["ultima_pagina_cheia"]
    assert "video_ids" not in aug.additional_parameters


def test_search_results_keep_api_order(collection):
    rows = _build(collection)
    results = [(s.search_id, s.youtube_video_id, s.result_position) for s in rows.search_results]
    assert results == [("s-aug", "v2", 1), ("s-aug", "v1", 2), ("s-sep", "v1", 1), ("s-sep", "gone", 2)]


def test_first_discovered_at_is_the_earliest_search(collection):
    videos = {v.youtube_video_id: v.first_discovered_at for v in _build(collection).videos}
    assert videos["v1"] == datetime.fromisoformat("2026-10-20T12:00:00-03:00")
    assert set(videos) == {"v1", "v2", "gone"}


def test_unavailable_video_has_no_snapshot(collection):
    rows = _build(collection)
    assert "gone" in {v.youtube_video_id for v in rows.videos}
    assert "gone" not in {s.youtube_video_id for s in rows.snapshots}


def test_video_only_in_raw_uses_collected_at(tmp_path):
    storage.append_raw(
        tmp_path, "video", "videos.list", {"items": [_video("solto")]}, collected_at=datetime.fromisoformat(COLLECTED)
    )
    videos = r.video_rows([], build_videos(tmp_path))
    assert videos == [r.VideoRow("solto", datetime.fromisoformat(COLLECTED))]


def test_snapshot_mapping(collection):
    snapshots = {s.youtube_video_id: s for s in _build(collection).snapshots}
    v1, v2 = snapshots["v1"], snapshots["v2"]
    assert v1.observed_at == datetime.fromisoformat(COLLECTED)
    assert v1.channel_title == "Canal Um"
    assert v1.title == "Titulo"
    assert v1.published_at == datetime(2026, 9, 17, 23, 56, 36, tzinfo=timezone.utc)
    assert v1.duration_seconds == 90
    assert v1.video_format == "SHORT"
    assert v1.has_caption is False
    assert (v1.view_count, v1.like_count, v1.comment_count) == (100, 10, 1)
    assert v1.live_status == "none"
    assert v2.video_format == "RV"
    assert v2.has_caption is True
    assert v2.duration_seconds is None
    assert (v2.view_count, v2.like_count, v2.comment_count) == (5, None, None)
    assert len(v2.channel_title) == r.CHANNEL_TITLE_MAX


def test_tags_are_unique_per_snapshot(collection):
    tags = [t.tag_text for t in _build(collection).snapshot_tags if t.youtube_video_id == "v1"]
    assert tags == ["ozempic", "Ozempic", "dieta"]


def test_prefilter_columns(collection):
    snapshots = {s.youtube_video_id: s for s in _build(collection).snapshots}
    assert snapshots["v1"].language_prefilter_decision == "KEEP"
    assert snapshots["v1"].language_prefilter_p_pt == Decimal("0.123457")
    assert snapshots["v2"].language_prefilter_decision == "DISCARD"
    assert snapshots["v2"].language_prefilter_p_pt is None


def test_video_missing_from_prefilter_gets_null(collection):
    prefilter = pd.DataFrame({"video_id": ["v1"], "decision": ["keep"], "p_pt": [0.9]})
    snapshots = {s.youtube_video_id: s for s in _build(collection, prefilter=prefilter).snapshots}
    assert snapshots["v2"].language_prefilter_decision is None
    assert snapshots["v2"].language_prefilter_p_pt is None


def _snapshots(collection, **kwargs):
    return {s.youtube_video_id: s for s in _build(collection, **kwargs).snapshots}


def test_has_query_in_metadata(collection):
    snapshots = _snapshots(collection)
    assert snapshots["v1"].has_query_in_metadata is True  # tag "ozempic"
    assert snapshots["v2"].has_query_in_metadata is False  # "Título", "Descrição", sem tags


def test_any_collection_query_counts_not_only_the_one_that_found_the_video(collection):
    # v2 só foi achado por "Wegovy", mas cita "Ozempic" no título.
    later = datetime(2026, 10, 21, tzinfo=timezone.utc)
    storage.append_raw(
        collection,
        "video",
        "videos.list",
        {"items": [_video("v2", channel="c2", title="Antes e depois com OZEMPIC")]},
        collected_at=later,
    )
    assert build_videos(collection).set_index("video_id").loc["v2", "queries"] == ["Wegovy"]
    assert _snapshots(collection)["v2"].has_query_in_metadata is True


def test_spelling_variants_come_from_the_context_config(collection):
    storage.append_raw(
        collection,
        "video",
        "videos.list",
        {"items": [_video("v2", channel="c2", title="Resultado com wegoby")]},
        collected_at=datetime(2026, 10, 21, tzinfo=timezone.utc),
    )
    # "wegoby" fica a 1 letra de "wegovy" (6 letras): o fuzzy padrão aceita.
    assert _snapshots(collection)["v2"].has_query_in_metadata is True
    # Sem fuzzy para termos de 6 letras, só a variante da config faz casar.
    strict = ContextFilterConfig(fuzzy=FuzzyConfig(min_term_len=7))
    with_variant = ContextFilterConfig(fuzzy=FuzzyConfig(min_term_len=7), variants={"Wegovy": ("wegoby",)})
    assert _snapshots(collection, context_filter=strict)["v2"].has_query_in_metadata is False
    assert _snapshots(collection, context_filter=with_variant)["v2"].has_query_in_metadata is True


def test_links_do_not_count(collection):
    storage.append_raw(
        collection,
        "video",
        "videos.list",
        {"items": [_video("v2", channel="c2", title="Compre aqui https://loja.example.com/ozempic")]},
        collected_at=datetime(2026, 10, 21, tzinfo=timezone.utc),
    )
    assert _snapshots(collection)["v2"].has_query_in_metadata is False


def test_unknown_labels_are_rejected():
    with pytest.raises(ValueError, match="pré-filtro"):
        r.prefilter_lookup(pd.DataFrame({"video_id": ["v1"], "decision": ["talvez"], "p_pt": [0.5]}))


def test_p_pt_bounds():
    assert r.p_pt_decimal(1.0) == Decimal("1.000000")
    assert r.p_pt_decimal(1e-9) == Decimal("0.000000")
    assert r.p_pt_decimal(None) is None


def test_pipeline_run_row(collection):
    executions = [
        {"run_id": "b", "started_at": "2026-10-21T10:00:00-03:00", "ended_at": "2026-10-28T04:00:00-03:00",
         "git_commit": "c2"},
        {"run_id": "a", "started_at": "2026-10-20T09:00:00-03:00", "ended_at": "2026-10-20T20:00:00-03:00",
         "git_commit": "c1"},
        {"run_id": "c", "started_at": "2026-10-29T09:00:00-03:00", "status": "sem_registro_de_fim",
         "git_commit": "c2"},
    ]
    run = _build(collection, executions=executions).pipeline_run
    assert run.started_at == datetime.fromisoformat("2026-10-20T09:00:00-03:00")
    assert run.finished_at == datetime.fromisoformat("2026-10-28T04:00:00-03:00")
    assert run.git_commit == "c2"
    assert run.configuration["source"] == "ytcollector"
    assert run.configuration["collection_id"] == "coleta_teste"
    assert run.configuration["collection_git_commits"] == ["c1", "c2"]
    assert run.configuration["language_prefilter"] == {"config_hash": "abc"}
    assert run.configuration["context_filter"] == {"rule": "any_collection_query"}
    assert run.configuration["exporter"]["exported_at"] == EXPORTED_AT.isoformat()
