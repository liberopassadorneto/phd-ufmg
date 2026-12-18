"""Janelas mensais por query, busca paginada instrumentada e avaliação de truncamento.

A coleta v2 é sempre mensal: cada query é buscada mês a mês, do mês da sua data de
início até o `end_date` (exclusivo). A busca devolve, além dos vídeos, os sinais de
paginação que decidem se a janela pode ter sido cortada pela API. O `totalResults`
da API é só uma estimativa, registrada mas nunca usada para decidir nada.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

from dateutil.relativedelta import relativedelta

from ytcollector.api import YouTubeAPIManager
from ytcollector.config import Query

logger = logging.getLogger("ytcollector.search")

MAX_RESULTS_PER_PAGE = 50
# Só o necessário para a amostra e a auditoria: o ID e a data de cada vídeo, o
# token da próxima página e a estimativa de totalResults.
SEARCH_FIELDS = "nextPageToken,pageInfo(totalResults,resultsPerPage),items(id/videoId,snippet/publishedAt)"
# Quantas vezes uma janela é refeita do zero porque a paginação atravessou uma
# espera de quota. Depois disso, a paginação segue com o que tiver.
MAX_ATOMIC_RESTARTS = 3

STATUS_COMPLETE = "completa"
STATUS_POSSIBLY_TRUNCATED = "possivelmente_truncada"
STATUS_FAILED = "falhou"


@dataclass(frozen=True)
class PlannedWindow:
    """Uma busca da coleta: uma query num mês, `[start, end)`."""

    month: str  # "AAAA-MM"
    query: str
    start: date
    end: date

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.query, self.start.isoformat(), self.end.isoformat())


def _month_start(d: date) -> date:
    return d.replace(day=1)


def plan_windows(queries: Iterable[Query], end_date: date) -> list[PlannedWindow]:
    """Todas as janelas da coleta, na ordem em que são buscadas: meses do mais
    recente para o mais antigo e, dentro do mês, as queries na ordem da config.

    Cada janela é o mês de calendário cortado pela data de início da query e pelo
    `end_date`. Uma query não tem janela antes do mês da sua data de início."""
    queries = list(queries)
    if not queries:
        return []
    first = min(q.start_date for q in queries)
    month = _month_start(end_date - relativedelta(days=1))
    windows: list[PlannedWindow] = []
    while month >= _month_start(first):
        month_end = month + relativedelta(months=1)
        for query in queries:
            start = max(month, query.start_date)
            end = min(month_end, end_date)
            if start < end:
                windows.append(PlannedWindow(month.strftime("%Y-%m"), query.term, start, end))
        month -= relativedelta(months=1)
    return windows


@dataclass
class SearchResult:
    video_ids: list[str]  # na ordem da API, sem repetição
    pages: int
    page_sizes: list[int]
    total_results_estimate: int | None
    end_reason: str  # "sem_proxima_pagina" ou "falha"
    duplicates: int = 0
    restarts: int = 0
    responses: list[dict] = field(default_factory=list)  # páginas cruas, para raw/search

    @property
    def last_page_full(self) -> bool:
        sizes = [s for s in self.page_sizes if s > 0]
        return bool(sizes) and sizes[-1] >= MAX_RESULTS_PER_PAGE


def evaluate_window(result: SearchResult, max_pages_complete: int) -> tuple[str, list[str]]:
    """Status da janela e os motivos. Pura.

    Uma janela é possivelmente truncada se a API parou de dar páginas enquanto a
    última ainda vinha cheia, ou se a busca chegou a `max_pages_complete` páginas.
    Na v1, listas que acabaram num múltiplo exato de 50 apareceram ~10 vezes mais
    que os valores vizinhos, sinal de que a API corta a lista em página cheia."""
    if result.end_reason == "falha":
        return STATUS_FAILED, ["falha_na_api"]
    reasons = []
    if result.last_page_full:
        reasons.append("ultima_pagina_cheia")
    if result.pages >= max_pages_complete:
        reasons.append(f"paginas>={max_pages_complete}")
    return (STATUS_POSSIBLY_TRUNCATED if reasons else STATUS_COMPLETE), reasons


def search_window(
    api: YouTubeAPIManager,
    window: PlannedWindow,
    *,
    region: str,
    language: str,
    order: str,
) -> SearchResult:
    """Busca paginada de uma janela até a API não dar mais páginas.

    Busca atômica: se a quota de todas as chaves acabar no meio da paginação, o
    coletor espera a virada diária (~20 h) e a janela é refeita da página 1, para
    não juntar páginas de dois momentos diferentes."""
    method = lambda client, **kw: client.search().list(**kw)
    restarts = 0
    while True:
        responses: list[dict] = []
        ids: list[str] = []
        seen: set[str] = set()
        sizes: list[int] = []
        duplicates = 0
        total: int | None = None
        end_reason = "sem_proxima_pagina"
        page_token: str | None = None
        crossed_wait = False
        while True:
            waits_before = getattr(api, "quota_waits", 0)
            resp = api.make_api_request(
                method,
                part="snippet",
                q=window.query,
                maxResults=MAX_RESULTS_PER_PAGE,
                type="video",
                order=order,
                publishedAfter=f"{window.start.isoformat()}T00:00:00Z",
                publishedBefore=f"{window.end.isoformat()}T00:00:00Z",
                regionCode=region,
                relevanceLanguage=language,
                pageToken=page_token,
                fields=SEARCH_FIELDS,
            )
            if responses and getattr(api, "quota_waits", 0) != waits_before and restarts < MAX_ATOMIC_RESTARTS:
                crossed_wait = True
                break
            if resp is None:
                end_reason = "falha"
                break
            responses.append(resp)
            items = resp.get("items", [])
            sizes.append(len(items))
            for item in items:
                video_id = (item.get("id") or {}).get("videoId")
                if not video_id:
                    continue
                if video_id in seen:
                    duplicates += 1
                    continue
                seen.add(video_id)
                ids.append(video_id)
            total = resp.get("pageInfo", {}).get("totalResults", total)
            page_token = resp.get("nextPageToken")
            if not page_token:
                break
        if crossed_wait:
            restarts += 1
            logger.info(
                "%r %s: a paginação atravessou uma espera de quota; refazendo a janela da página 1 (%s/%s).",
                window.query,
                _fmt(window),
                restarts,
                MAX_ATOMIC_RESTARTS,
            )
            continue
        logger.debug(
            "%r %s: %s vídeos em %s páginas %s (totalResults=%s, motivo do fim: %s).",
            window.query,
            _fmt(window),
            len(ids),
            len(responses),
            sizes,
            total,
            end_reason,
        )
        return SearchResult(
            video_ids=ids,
            pages=len(responses),
            page_sizes=sizes,
            total_results_estimate=total,
            end_reason=end_reason,
            duplicates=duplicates,
            restarts=restarts,
            responses=responses,
        )


def _fmt(window: PlannedWindow) -> str:
    return f"[{window.start}, {window.end})"
