from datetime import date

from conftest import FakeAPI

from ytcollector.config import Query
from ytcollector.search import (
    SEARCH_FIELDS,
    STATUS_COMPLETE,
    STATUS_FAILED,
    STATUS_POSSIBLY_TRUNCATED,
    PlannedWindow,
    SearchResult,
    evaluate_window,
    plan_windows,
    search_window,
)


def test_plan_windows_is_monthly_descending_and_clipped():
    queries = [Query("A", date(2026, 6, 15)), Query("B", date(2026, 8, 1))]
    plan = plan_windows(queries, date(2026, 9, 10))
    assert [(w.month, w.query, w.start, w.end) for w in plan] == [
        ("2026-09", "A", date(2026, 9, 1), date(2026, 9, 10)),
        ("2026-09", "B", date(2026, 9, 1), date(2026, 9, 10)),
        ("2026-08", "A", date(2026, 8, 1), date(2026, 9, 1)),
        ("2026-08", "B", date(2026, 8, 1), date(2026, 9, 1)),
        ("2026-07", "A", date(2026, 7, 1), date(2026, 8, 1)),
        ("2026-06", "A", date(2026, 6, 15), date(2026, 7, 1)),
    ]


def test_plan_windows_end_on_first_day_has_no_empty_month():
    plan = plan_windows([Query("A", date(2026, 8, 1))], date(2026, 9, 1))
    assert [(w.start, w.end) for w in plan] == [(date(2026, 8, 1), date(2026, 9, 1))]


def _result(sizes, end_reason="sem_proxima_pagina"):
    return SearchResult(video_ids=[], pages=len(sizes), page_sizes=sizes, total_results_estimate=None,
                        end_reason=end_reason)


def test_evaluate_window():
    assert evaluate_window(_result([50, 50, 12]), 8) == (STATUS_COMPLETE, [])
    assert evaluate_window(_result([]), 8) == (STATUS_COMPLETE, [])
    assert evaluate_window(_result([50, 50]), 8) == (STATUS_POSSIBLY_TRUNCATED, ["ultima_pagina_cheia"])
    # Página final vazia: vale a última página com itens.
    assert evaluate_window(_result([50, 0]), 8) == (STATUS_POSSIBLY_TRUNCATED, ["ultima_pagina_cheia"])
    assert evaluate_window(_result([50] * 7 + [49]), 8) == (STATUS_POSSIBLY_TRUNCATED, ["paginas>=8"])
    assert evaluate_window(_result([10], "falha"), 8) == (STATUS_FAILED, ["falha_na_api"])


WINDOW = PlannedWindow("2026-08", "Ozempic", date(2026, 8, 1), date(2026, 9, 1))


def test_search_paginates_and_requests_only_needed_fields(world):
    ids = [f"v{i}" for i in range(120)] + ["v3"]  # um repetido
    world.add_search("Ozempic", "2026-08-01", "2026-09-01", ids)
    api = FakeAPI(world)
    result = search_window(api, WINDOW, region="BR", language="pt", order="relevance")
    assert result.video_ids == [f"v{i}" for i in range(120)]
    assert result.page_sizes == [50, 50, 21] and result.pages == 3
    assert result.duplicates == 1 and result.restarts == 0
    assert result.total_results_estimate == 1210
    _, kwargs = api.calls[0]
    assert kwargs["fields"] == SEARCH_FIELDS
    assert "videoDuration" not in kwargs
    assert kwargs["publishedAfter"] == "2026-08-01T00:00:00Z" and kwargs["publishedBefore"] == "2026-09-01T00:00:00Z"


def test_search_restarts_when_pagination_crosses_a_quota_wait(world):
    world.add_search("Ozempic", "2026-08-01", "2026-09-01", [f"v{i}" for i in range(120)])
    api = FakeAPI(world)

    def wait_on_second_page(resource, kwargs):
        if kwargs.get("pageToken") == "1" and api.quota_waits == 0:
            api.quota_waits = 1  # todas as chaves esgotaram durante esta requisição

    api.before_request = wait_on_second_page
    result = search_window(api, WINDOW, region="BR", language="pt", order="relevance")
    assert result.restarts == 1
    assert result.video_ids == [f"v{i}" for i in range(120)]
    assert result.pages == 3
    assert api.count("search") == 2 + 3  # duas páginas descartadas, três da busca refeita
