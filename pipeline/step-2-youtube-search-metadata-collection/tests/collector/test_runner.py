"""Coleta de ponta a ponta com a API falsa: busca, classificação, ledger, retomada,
manifest e dataset derivado."""

import json

import pandas as pd
import pytest
from conftest import FakeAPI, make_config

from ytcollector import state, storage
from ytcollector.dataset import CHANNEL_COLUMNS, VIDEO_COLUMNS, build_dataset
from ytcollector.manifest import build_manifest, write_manifest
from ytcollector.progress import ProgressTracker, render_status, summary_line
from ytcollector.runner import collect_comments, collect_videos


class FakeHttp:
    """GET /shorts falso: IDs com "s" são Shorts; "u1" fica indefinido na primeira vez."""

    def __init__(self):
        self.calls = []

    def __call__(self, vid, stats):
        self.calls.append(vid)
        if vid == "u1" and self.calls.count("u1") == 1:
            return "unknown", 429
        return ("short" if "s" in vid else "rv"), 200


@pytest.fixture
def scenario(tmp_path, world):
    # A: agosto (120 vídeos, 3 páginas, completa) e julho (2 vídeos).
    # B: só a partir de 15/08; 100 vídeos em 2 páginas cheias (possivelmente truncada),
    #    10 deles já achados por A.
    a_aug = [f"a{i}" for i in range(115)] + ["s1", "s2", "u1", "cached", "gone"]
    b_aug = [f"a{i}" for i in range(10)] + [f"b{i}" for i in range(90)]
    world.add_search("A", "2026-08-01", "2026-09-01", a_aug)
    world.add_search("B", "2026-08-15", "2026-09-01", b_aug)
    world.add_search("A", "2026-07-01", "2026-08-01", ["jul1", "s3"])
    for vid in a_aug + b_aug + ["jul1", "s3"]:
        if vid == "gone":
            continue  # removido: a busca devolve, mas videos.list não
        long = vid.startswith(("a", "b", "jul"))
        world.add_video(vid, duration="PT10M" if long else "PT40S", channel="UC_" + vid[0])
    world.add_video("a0", duration="PT10M", channel="UC_a",
                    live={"actualStartTime": "2026-08-01T10:00:00Z"})
    config = make_config(tmp_path / "coleta", [("A", "2026-07-01"), ("B", "2026-08-15")], "2026-09-01")
    state.write_classification_cache(config.data_dir, [{"video_id": "cached", "format": "short", "source": "v1"}],
                                     {"entries": 1})
    state.ensure_collection(config.data_dir, config.collection_id, "hash")
    return config, FakeAPI(world)


def test_collect_videos_end_to_end(scenario):
    config, api = scenario
    http = FakeHttp()
    tracker = ProgressTracker()
    stats = collect_videos(config, api, tracker, run_id="r1", http_check=http)

    # Janelas na ordem: agosto (A, B), depois julho (A).
    ledger = state.load_windows(config.data_dir)
    assert [(w["query"], w["month"]) for w in ledger] == [("A", "2026-08"), ("B", "2026-08"), ("A", "2026-07")]
    by_query = {(w["query"], w["month"]): w for w in ledger}
    assert by_query[("A", "2026-08")]["status"] == "completa"
    assert by_query[("A", "2026-08")]["page_sizes"] == [50, 50, 20]
    assert by_query[("B", "2026-08")]["status"] == "possivelmente_truncada"
    assert by_query[("B", "2026-08")]["reasons"] == ["ultima_pagina_cheia"]
    assert by_query[("B", "2026-08")]["already_in_v2"] == 10
    assert by_query[("A", "2026-08")]["unavailable"] == 1  # "gone"

    # Classificação: cache, duração e GET; "u1" indefinido e depois resolvido.
    assert stats.classified_cache_v1 == 1
    assert stats.classified_duration == 115 + 90 + 1
    assert stats.classified_http_short == 3 and stats.classified_http_unknown == 1
    assert stats.reclassified == 1
    assert "cached" not in http.calls and "a5" not in http.calls
    processed = state.load_processed_videos(config.data_dir)
    assert {"u1", "cached", "s1", "s3", "b5"} <= processed and "gone" not in processed

    # Detalhes em lote: 120 + 90 + 2 vídeos novos -> 3 + 2 + 1 chamadas a videos.list.
    assert api.count("videos") == 6
    # 6 canais (UC_a, UC_s, UC_u, UC_c, UC_b, UC_j), buscados uma vez cada, em 4 lotes.
    assert api.count("channels") == 4 and stats.channels == 6
    raw_search = list(storage.iter_raw(config.data_dir, "search"))
    assert len(raw_search) == 3 + 2 + 1 and {"search_id", "query", "page"} <= set(raw_search[0])

    # Retomada: nada a buscar de novo.
    calls_before = api.count("search")
    again = collect_videos(config, api, ProgressTracker(), run_id="r2", http_check=http)
    assert api.count("search") == calls_before and again.windows == 0

    # O painel e a linha de resumo funcionam com o status desta execução.
    snap = tracker.snapshot()
    assert "janelas" in render_status(snap) and "novos" in summary_line(snap)


def test_manifest_and_dataset(scenario, tmp_path):
    config, api = scenario
    state.record_execution_start(config.data_dir, run_id="r1", mode="videos", api_keys={"count": 1})
    collect_videos(config, api, ProgressTracker(), run_id="r1", http_check=FakeHttp())
    state.record_execution_end(config.data_dir, "r1", "completed")
    config_path = tmp_path / "cfg.yaml"
    config_path.write_text("x: 1\n", encoding="utf-8")

    path = write_manifest(config, config_path=config_path)
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert path == config.data_dir / "manifest.json"
    assert manifest["collection"]["collection_id"] == "teste"
    assert manifest["parcial"] is False
    assert "default_audio_language" not in json.dumps(manifest)
    totals = manifest["totals"]
    assert totals["windows"] == totals["windows_planned"] == 3
    assert totals["windows_possibly_truncated"] == 1
    assert totals["videos"] == 120 - 1 + 90 + 2 and totals["unavailable"] == 1
    assert manifest["executions"][0]["windows"] == 3 and manifest["api_keys"] == {"count": 1}
    assert manifest["reuse"]["cache_hits"] == 1

    a, b = manifest["queries"]["A"], manifest["queries"]["B"]
    assert a["start_date"] == "2026-07-01" and b["start_date"] == "2026-08-15"
    assert [m["month"] for m in a["months"]] == ["2026-07", "2026-08"]
    assert b["months"][0]["start"] == "2026-08-15"
    assert a["totals"]["hits"] == 122 and b["totals"]["hits"] == 100
    assert b["totals"]["unique_videos"] == 100 and b["totals"]["first_found_here"] == 90
    assert a["totals"]["first_found_here"] + b["totals"]["first_found_here"] == 122 + 90
    august = a["months"][1]
    assert august["sem_detalhes"] == 1 and august["short"] == 3 and august["unknown"] == 0

    build_dataset(config.data_dir)
    derived = config.data_dir / "derived"
    videos = pd.read_parquet(derived / "videos.parquet")
    assert list(videos.columns) == list(VIDEO_COLUMNS)
    assert len(videos) == totals["videos"]
    row = videos.set_index("video_id").loc["a3"]
    assert list(row["queries"]) == ["A", "B"] and row["first_query"] == "A" and row["format"] == "rv"
    assert videos.set_index("video_id").loc["a0", "live_status"] == "past"
    assert videos.set_index("video_id").loc["u1", "format"] == "rv"  # indefinido, resolvido na reclassificação
    channels = pd.read_parquet(derived / "channels.parquet")
    assert list(channels.columns) == list(CHANNEL_COLUMNS)
    hits = pd.read_parquet(derived / "search_hits.parquet")
    assert len(hits) == 122 + 100 and hits.groupby("search_id")["rank"].min().eq(1).all()
    windows = pd.read_parquet(derived / "windows.parquet")
    assert len(windows) == 3 and "video_ids" not in windows.columns


def test_partial_manifest_lists_pending_windows(tmp_path, world):
    config = make_config(tmp_path / "c", [("A", "2026-07-01")], "2026-09-01")
    state.ensure_collection(config.data_dir, config.collection_id, "h")
    manifest = build_manifest(config)
    assert manifest["parcial"] is True
    assert [m["status"] for m in manifest["queries"]["A"]["months"]] == ["pendente", "pendente"]


def test_collect_comments_reads_v2_video_batches(scenario, monkeypatch):
    config, api = scenario
    collect_videos(config, api, ProgressTracker(), run_id="r1", http_check=FakeHttp())
    seen = []

    def fake_threads(api, video_id):
        seen.append(video_id)
        return []

    monkeypatch.setattr("ytcollector.runner.comments.fetch_comment_threads", fake_threads)
    stats = collect_comments(config, api, ProgressTracker())
    # Só vídeos com comentários fazem requisição; todos ficam marcados como feitos.
    assert seen == []
    assert stats.comments_videos_processed == 120 - 1 + 90 + 2
