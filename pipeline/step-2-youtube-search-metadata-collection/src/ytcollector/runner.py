"""Orquestração da coleta v2: busca mensal, detalhes, classificação e canais.

`collect_videos` percorre as janelas de `search.plan_windows` (meses do mais
recente para o mais antigo; dentro do mês, as queries na ordem da config). Para
cada janela ainda não concluída, ela:

1. busca na API e grava as páginas cruas em raw/search;
2. avalia o sinal de truncamento (`search.evaluate_window`);
3. busca os detalhes dos vídeos novos em lotes de 50 (raw/video), classifica cada
   um como Short ou RV (raw/classification) e busca os canais novos (raw/channel);
4. registra a janela no ledger `state/windows.jsonl`.

Uma janela só entra no ledger depois do passo 3. Se a execução cair no meio, a
janela é refeita na retomada, e os vídeos já processados são pulados.

`collect_comments` coleta os comentários dos vídeos já coletados.
"""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Callable

from ytcollector import comments, search, state, storage, videos
from ytcollector.api import YouTubeAPIManager
from ytcollector.classify import (
    METHOD_CACHE_V1,
    METHOD_DURATION,
    Classification,
    ClassificationStats,
    check_short,
    classify_item,
)
from ytcollector.config import Config
from ytcollector.progress import MILESTONE, ProgressTracker, nth

logger = logging.getLogger("ytcollector.runner")

HttpCheck = Callable[[str, ClassificationStats], tuple[Classification, int | None]]


@dataclass
class VideoRunStats:
    """Contadores de uma execução do modo vídeos (só desta execução)."""

    windows: int = 0
    pages: int = 0
    items: int = 0
    new_videos: int = 0
    already_in_v2: int = 0
    unavailable: int = 0
    possibly_truncated: int = 0
    failed_windows: int = 0
    channels: int = 0
    classified_cache_v1: int = 0
    classified_duration: int = 0
    classified_http_short: int = 0
    classified_http_rv: int = 0
    classified_http_unknown: int = 0
    reclassified: int = 0

    def counters(self) -> dict[str, int]:
        return asdict(self)


@dataclass
class CommentRunStats:
    comments_videos_processed: int = 0

    def counters(self) -> dict[str, int]:
        return asdict(self)


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class _VideoCollector:
    """Estado de uma execução do modo vídeos. Separado em classe só para não
    passar uma dúzia de argumentos entre as funções."""

    def __init__(
        self,
        config: Config,
        api: YouTubeAPIManager,
        tracker: ProgressTracker,
        run_id: str,
        http_check: HttpCheck,
    ):
        self.config = config
        self.data_dir = config.data_dir
        self.api = api
        self.tracker = tracker
        self.run_id = run_id
        self.http_check = http_check
        self.stats = VideoRunStats()
        self.classification_stats = ClassificationStats()
        self.processed = state.load_processed_videos(self.data_dir)
        self.channels_done = state.load_fetched_channels(self.data_dir)
        self.cache = state.load_classification_cache(self.data_dir)

    # ------------------------------------------------------------ vídeos novos

    def _record_classification(self, video_id: str, fmt: str, method: str, http_status, duration, meta) -> None:
        storage.append_raw(
            self.data_dir,
            "classification",
            "classification",
            {
                "video_id": video_id,
                "format": fmt,
                "method": method,
                "http_status": http_status,
                "duration_seconds": duration,
            },
            meta=meta,
        )

    def _count_classification(self, fmt: str, method: str) -> None:
        if method == METHOD_CACHE_V1:
            self.stats.classified_cache_v1 += 1
        elif method == METHOD_DURATION:
            self.stats.classified_duration += 1
        else:
            name = f"classified_http_{fmt}"
            setattr(self.stats, name, getattr(self.stats, name) + 1)

    def process_new_videos(self, video_ids: list[str], meta: dict) -> Counter[str]:
        """Detalhes em lote, classificação e canais dos vídeos novos de uma janela."""
        outcome: Counter[str] = Counter()
        total = len(video_ids)
        done = 0
        for batch in videos.chunked(video_ids):
            response = videos.fetch_videos(self.api, batch)[0]
            storage.append_raw(self.data_dir, "video", "videos.list", response, meta=meta)
            items = {item["id"]: item for item in response.get("items", [])}
            missing = [vid for vid in batch if vid not in items]
            outcome["unavailable"] += len(missing)
            if missing:
                logger.debug("Sem detalhes na API (removidos ou privados): %s", ", ".join(missing))

            finished: list[str] = []
            new_channels: list[str] = []
            for vid in batch:
                done += 1
                item = items.get(vid)
                if item is None:
                    continue
                self.tracker.set_position(item=nth(done, total, video_id=vid))
                duration = videos.get_duration_seconds(item)
                result = classify_item(vid, duration, self.cache, self.classification_stats, http_check=self.http_check)
                self._record_classification(vid, result.format, result.method, result.http_status, duration, meta)
                self._count_classification(result.format, result.method)
                outcome["details"] += 1
                outcome[result.format] += 1
                if result.method == METHOD_CACHE_V1:
                    outcome["from_cache"] += 1
                if result.format in ("short", "rv"):
                    finished.append(vid)
                channel_id = videos.get_channel_id(item)
                if channel_id and channel_id not in self.channels_done and channel_id not in new_channels:
                    new_channels.append(channel_id)

            self.processed.update(finished)
            state.mark_videos_processed(self.data_dir, finished)
            if new_channels:
                for channel_response in videos.fetch_channels(self.api, new_channels):
                    storage.append_raw(self.data_dir, "channel", "channels.list", channel_response, meta=meta)
                self.channels_done.update(new_channels)
                state.mark_channels_fetched(self.data_dir, new_channels)
                self.stats.channels += len(new_channels)
        self.tracker.set_position(item=None)
        return outcome

    # ------------------------------------------------------------ janelas

    def collect_window(self, window: search.PlannedWindow) -> bool:
        """Busca e processa uma janela. Devolve True se ela entrou no ledger."""
        search_id = uuid.uuid4().hex
        meta = {
            "search_id": search_id,
            "run_id": self.run_id,
            "query": window.query,
            "window_start": window.start.isoformat(),
            "window_end": window.end.isoformat(),
        }
        self.tracker.set_position(action="buscando na API")
        result = search.search_window(
            self.api,
            window,
            region=self.config.region_code,
            language=self.config.relevance_language,
            order=self.config.order,
        )
        searched_at = _now_iso()
        for page_number, response in enumerate(result.responses, 1):
            storage.append_raw(self.data_dir, "search", "search.list", response, meta={**meta, "page": page_number})

        status, reasons = search.evaluate_window(result, self.config.max_pages_complete)
        self.stats.windows += 1
        self.stats.pages += result.pages
        self.stats.items += len(result.video_ids)
        if status == search.STATUS_POSSIBLY_TRUNCATED:
            self.stats.possibly_truncated += 1
        elif status == search.STATUS_FAILED:
            self.stats.failed_windows += 1

        new_ids = [vid for vid in result.video_ids if vid not in self.processed]
        already = len(result.video_ids) - len(new_ids)
        self.stats.already_in_v2 += already
        self.tracker.set_position(action="detalhes e classificação")
        outcome = self.process_new_videos(new_ids, meta)
        self.stats.new_videos += outcome["details"]
        self.stats.unavailable += outcome["unavailable"]

        summary = (
            f"{window.query!r} [{window.start}, {window.end}): {len(result.video_ids)} vídeos em {result.pages} "
            f"páginas, {status}{' (' + ', '.join(reasons) + ')' if reasons else ''} | novos={outcome['details']} "
            f"já_vistos={already} indisponíveis={outcome['unavailable']} short={outcome['short']} "
            f"rv={outcome['rv']} indefinidos={outcome['unknown']} cache_v1={outcome['from_cache']}"
        )
        if status == search.STATUS_COMPLETE:
            logger.info(summary)
        elif status == search.STATUS_POSSIBLY_TRUNCATED:
            logger.warning("%s; janela mensal possivelmente truncada", summary)
        else:
            logger.warning("%s; a busca falhou e a janela será refeita na próxima execução", summary)
            return False

        state.append_window(
            self.data_dir,
            {
                "search_id": search_id,
                "run_id": self.run_id,
                "query": window.query,
                "month": window.month,
                "start": window.start.isoformat(),
                "end": window.end.isoformat(),
                "searched_at": searched_at,
                "pages": result.pages,
                "page_sizes": result.page_sizes,
                "items": len(result.video_ids),
                "duplicates": result.duplicates,
                "restarts": result.restarts,
                "total_results_estimate": result.total_results_estimate,
                "end_reason": result.end_reason,
                "status": status,
                "reasons": reasons,
                "new_videos": outcome["details"],
                "already_in_v2": already,
                "unavailable": outcome["unavailable"],
                "from_cache": outcome["from_cache"],
                "video_ids": result.video_ids,
            },
        )
        return True

    # ------------------------------------------------------------ reclassificação

    def reclassify_unknowns(self) -> None:
        latest = state.latest_classifications(self.data_dir)
        pending = [vid for vid, rec in latest.items() if rec["format"] == "unknown" and vid not in self.processed]
        if not pending:
            return
        self.tracker.set_phase("reclassificação")
        logger.info("Reclassificando %s vídeos com classificação indefinida.", len(pending), extra=MILESTONE)
        resolved: list[str] = []
        for index, vid in enumerate(pending, 1):
            self.tracker.set_position(item=nth(index, len(pending), video_id=vid))
            label, status = self.http_check(vid, self.classification_stats)
            self._record_classification(
                vid, label, "http", status, latest[vid].get("duration_seconds"),
                {"run_id": self.run_id, "reclassification": True},
            )
            if label != "unknown":
                resolved.append(vid)
        self.processed.update(resolved)
        state.mark_videos_processed(self.data_dir, resolved)
        self.stats.reclassified += len(resolved)
        logger.info(
            "Reclassificação: %s de %s resolvidos; %s seguem indefinidos.",
            len(resolved),
            len(pending),
            len(pending) - len(resolved),
            extra=MILESTONE,
        )

    # ------------------------------------------------------------ execução

    def run(self) -> VideoRunStats:
        config = self.config
        plan = search.plan_windows(config.queries, config.end_date)
        done = {(w["query"], w["start"], w["end"]) for w in state.load_windows(self.data_dir)}
        months: list[str] = []
        by_month: dict[str, list[search.PlannedWindow]] = {}
        for window in plan:
            if window.month not in by_month:
                months.append(window.month)
                by_month[window.month] = []
            by_month[window.month].append(window)

        total = len(plan)
        done_count = sum(1 for w in plan if w.key in done)
        self.tracker.attach_stats(self.stats)
        self.tracker.set_phase("busca mensal")

        def report() -> None:
            months_left = sum(1 for m in months if any(w.key not in done for w in by_month[m]))
            self.tracker.set_progress(
                done_count / total if total else 1.0,
                windows_done=done_count,
                windows_total=total,
                months_left=months_left,
                range_start=config.first_start_date,
                range_end=config.end_date,
            )

        report()
        logger.info(
            "Coleta %s | %s queries | %s meses (%s a %s) | %s janelas, %s já concluídas | %s vídeos já "
            "processados | cache da v1 com %s vídeos.",
            config.collection_id,
            len(config.queries),
            len(months),
            months[-1] if months else "-",
            months[0] if months else "-",
            total,
            done_count,
            len(self.processed),
            len(self.cache),
            extra=MILESTONE,
        )

        for month_index, month in enumerate(months, 1):
            windows = by_month[month]
            if all(w.key in done for w in windows):
                continue
            self.tracker.set_position(month=nth(month_index, len(months), month=month), query=None, item=None)
            for query_index, window in enumerate(windows, 1):
                if window.key in done:
                    continue
                self.tracker.set_position(
                    query=nth(query_index, len(windows), text=window.query, start=window.start, end=window.end)
                )
                if self.collect_window(window):
                    done.add(window.key)
                    done_count += 1
                report()
            logger.info("Mês %s concluído (%s queries).", month, len(windows), extra=MILESTONE)

        self.reclassify_unknowns()
        logger.info(
            "Coleta de vídeos finalizada nesta execução: janelas=%s páginas=%s novos=%s possivelmente_truncadas=%s "
            "falhas=%s | classificação: cache_v1=%s duração=%s GET short=%s rv=%s indefinido=%s.",
            self.stats.windows,
            self.stats.pages,
            self.stats.new_videos,
            self.stats.possibly_truncated,
            self.stats.failed_windows,
            self.stats.classified_cache_v1,
            self.stats.classified_duration,
            self.stats.classified_http_short,
            self.stats.classified_http_rv,
            self.stats.classified_http_unknown,
            extra=MILESTONE,
        )
        return self.stats


def collect_videos(
    config: Config,
    api: YouTubeAPIManager,
    tracker: ProgressTracker | None = None,
    *,
    run_id: str = "",
    http_check: HttpCheck | None = None,
) -> VideoRunStats:
    """Busca mensal, detalhes, classificação e canais (ver docstring do módulo).
    `http_check` substitui o GET de classificação (testes)."""
    collector = _VideoCollector(config, api, tracker or ProgressTracker(), run_id, http_check or check_short)
    return collector.run()


def collect_comments(
    config: Config, api: YouTubeAPIManager, tracker: ProgressTracker | None = None
) -> CommentRunStats:
    """Comentários e respostas dos vídeos já coletados, pulando os já feitos."""
    tracker = tracker or ProgressTracker()
    stats = CommentRunStats()
    tracker.attach_stats(stats)
    tracker.set_phase("comentários")
    data_dir = config.data_dir

    latest: dict[str, dict] = {}
    for envelope in storage.iter_raw(data_dir, "video"):
        for item in envelope["response"].get("items", []):
            latest[item["id"]] = item  # ordem cronológica de leitura: a última gravação vence

    if not latest:
        logger.info("Nenhum vídeo coletado ainda nesta coleta.")
        return stats

    done = state.load_comments_processed(data_dir)
    pending = {vid: item for vid, item in latest.items() if vid not in done}
    total = len(pending)
    logger.info("%s/%s vídeos pendentes de coleta de comentários.", total, len(latest))
    tracker.set_progress(0.0 if total else 1.0, items_done=0, items_total=total)
    tracker.set_position(action="coletando comentários")

    for i, (video_id, item) in enumerate(pending.items(), 1):
        comment_count = int(item.get("statistics", {}).get("commentCount") or 0)
        tracker.set_position(item=nth(i, total, video_id=video_id, expected_comments=comment_count))
        if comment_count > 0:
            pages = comments.fetch_comment_threads(api, video_id)
            threads = replies = 0
            for page in pages:
                storage.append_raw(data_dir, "commentThread", page.endpoint, page.response, meta={"video_id": video_id})
                if page.endpoint == "commentThreads.list":
                    threads += len(page.response.get("items", []))
                else:
                    replies += len(page.response.get("items", []))
            tracker.add_counts(comment_pages=len(pages), comment_threads=threads, comment_replies=replies)
            logger.info(
                "[%s/%s] %s: %s threads + %s respostas em %s páginas (%s comentários esperados).",
                i,
                total,
                video_id,
                threads,
                replies,
                len(pages),
                comment_count,
            )
        state.mark_comments_processed(data_dir, video_id)
        stats.comments_videos_processed += 1
        tracker.set_progress(i / total, items_done=i, items_total=total)

    logger.info("Coleta de comentários finalizada (ou nada mais a coletar).")
    return stats
