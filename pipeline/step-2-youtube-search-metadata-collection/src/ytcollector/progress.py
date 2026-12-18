"""Acompanhamento de uma execução longa: `<data_dir>/logs/status.json` e `ytcollector status`.

O ProgressTracker guarda em memória a fase e a etapa atual (mês, query, vídeo), o
progresso da coleta, os contadores da execução, o uso da API e os avisos/erros e
marcos recentes. Uma thread de heartbeat grava esse retrato em `status.json` a cada
HEARTBEAT_SECONDS (inclusive durante as esperas de quota, que duram horas) e a cada
SUMMARY_SECONDS loga uma linha "PROGRESSO". `render_status` transforma o
status.json no painel mostrado por `ytcollector status`.

O status.json serve só para acompanhamento: a retomada vem de state/, e a
proveniência, do manifest.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import threading
import time
from collections import Counter, deque
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator, Protocol

from ytcollector.logging_setup import (
    ERRORS_LOG_NAME,
    MAIN_LOG_NAME,
    ContextFilter,
    set_log_context,
)

logger = logging.getLogger("ytcollector.progress")

STATUS_FILE_NAME = "status.json"
HEARTBEAT_SECONDS = 15
SUMMARY_SECONDS = 10 * 60
# Sem heartbeat há mais que isso, o processo provavelmente morreu.
STALE_HEARTBEAT_SECONDS = 4 * HEARTBEAT_SECONDS
# Sem nenhuma atividade, e fora de uma espera declarada (quota, nova tentativa),
# há mais que isso, o processo provavelmente travou.
IDLE_WARNING_SECONDS = 15 * 60
_RECENT_MAX = 15
_RECENT_SHOWN = 8

# Passado em `extra=` de um log INFO, registra a mensagem também nos "últimos
# eventos" do status (marcos: mês concluído, troca de chave, fase...).
MILESTONE = {"milestone": True}

# Limites diários padrão de cada projeto do Google Cloud na YouTube Data API v3,
# como aparecem no painel de cotas do console. As buscas têm cota própria
# ("Search Queries per day", uma por página de resultados) e, fora dela, cada
# requisição conta 1 unidade em "Queries per day".
_SEARCH_METHOD = "youtube.search.list"
_SEARCH_DAILY_LIMIT = 100
_UNITS_DAILY_LIMIT = 10_000

_STATUS_LABELS = {
    "running": "EM EXECUÇÃO",
    "completed": "CONCLUÍDA",
    "failed": "FALHOU",
    "interrupted": "INTERROMPIDA",
}
_MODE_LABELS = {
    "videos": "coleta de vídeos (busca mensal + detalhes + classificação + canais)",
    "comments": "coleta de comentários dos vídeos já coletados",
}
_VIDEO_COLUMNS = (
    ("janelas", "windows"),
    ("páginas", "pages"),
    ("resultados", "items"),
    ("novos", "new_videos"),
    ("já vistos", "already_in_v2"),
    ("indisp.", "unavailable"),
    ("trunc.?", "possibly_truncated"),
    ("falhas", "failed_windows"),
    ("canais", "channels"),
)
_COMMENT_COLUMNS = (
    ("vídeos", "comments_videos_processed"),
    ("threads", "comment_threads"),
    ("respostas", "comment_replies"),
    ("páginas", "comment_pages"),
)


class HasCounters(Protocol):
    def counters(self) -> dict[str, int]: ...


def _now() -> datetime:
    return datetime.now().astimezone()


def nth(index: int, total: int, **info: Any) -> dict:
    """Posição `index` de `total` numa etapa (mês, query, vídeo), com informações
    extras (datas, texto da query, id do vídeo)."""
    return {"index": index, "total": total, **info}


def format_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    if days:
        return f"{days}d {hours:02d}h{minutes:02d}m"
    if hours:
        return f"{hours}h{minutes:02d}m"
    if minutes:
        return f"{minutes}m{secs:02d}s"
    return f"{secs}s"


def _to_json(value: Any) -> Any:
    """Converte recursivamente para tipos JSON (datas viram strings ISO)."""
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _to_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, deque)):
        return [_to_json(v) for v in value]
    return value


class _TrackerHandler(logging.Handler):
    """Encaminha ao tracker os avisos/erros e os marcos (extra=MILESTONE)."""

    def __init__(self, tracker: ProgressTracker):
        super().__init__(logging.INFO)
        self.tracker = tracker
        self.addFilter(ContextFilter())

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno < logging.WARNING and not getattr(record, "milestone", False):
            return
        try:
            self.tracker._record_log(record)
        except Exception:
            self.handleError(record)


class ProgressTracker:
    """Estado vivo de uma execução. Os métodos de atualização são chamados pela
    thread principal (cli/runner/api); a thread de heartbeat só tira snapshots e
    grava o arquivo.

    Nunca loga segurando `_lock`: o handler de log também pega `_lock`, e a
    thread de heartbeat loga, então logar com o lock na mão abriria espaço para
    deadlock. Sem `status_path`, funciona só em memória (sem arquivo nem thread).
    """

    def __init__(
        self,
        status_path: Path | None = None,
        *,
        run_id: str = "",
        mode: str = "",
        config_path: str | None = None,
        collection_id: str | None = None,
    ):
        self.status_path = status_path
        # Anexado ao logger raiz pela CLI para capturar avisos, erros e marcos.
        self.log_handler = _TrackerHandler(self)
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._write_failed = False

        now = _now()
        self._info = {
            "run_id": run_id,
            "pid": os.getpid(),
            "host": socket.gethostname(),
            "config_path": config_path,
            "collection_id": collection_id,
            "mode": mode,
        }
        self._status = "running"
        self._error: str | None = None
        self._started_at = now
        self._finished_at: datetime | None = None
        self._last_activity = now
        self._waiting: dict | None = None
        self._phase: str | None = None
        self._progress: dict[str, Any] | None = None
        self._position: dict[str, Any] = {}
        self._stats: HasCounters | None = None
        self._extra_counts: Counter[str] = Counter()
        self._key_index: int | None = None
        self._key_count: int | None = None
        self._requests_current_key: Counter[str] = Counter()
        self._quota_exceeded = 0
        self._api_requests: Counter[str] = Counter()
        self._wait_counts: Counter[str] = Counter()
        self._log_counts: Counter[str] = Counter()
        self._problems: deque[dict] = deque(maxlen=_RECENT_MAX)
        self._milestones: deque[dict] = deque(maxlen=_RECENT_MAX)

    # ------------------------------------------------------------ ciclo de vida

    def start(self) -> None:
        """Grava o primeiro status e inicia a thread de heartbeat."""
        set_log_context(self._info["mode"] or None)
        self.write()
        if self.status_path is None:
            return
        self._thread = threading.Thread(target=self._heartbeat_loop, name="status-heartbeat", daemon=True)
        self._thread.start()

    def finish(self, outcome: str, error: str | None = None) -> None:
        """Encerra a execução: `outcome` é "completed", "failed" ou "interrupted"."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        with self._lock:
            self._status = outcome
            self._error = error
            self._finished_at = _now()
            self._waiting = None
            duration = (self._finished_at - self._started_at).total_seconds()
        logger.info(
            "===== Execução %s após %s | %s =====",
            _STATUS_LABELS.get(outcome, outcome),
            format_duration(duration),
            summary_line(self.snapshot()),
            extra=MILESTONE,
        )
        self.write()
        set_log_context(None)

    def _heartbeat_loop(self) -> None:
        last_summary = time.monotonic()
        while not self._stop_event.wait(HEARTBEAT_SECONDS):
            try:
                self.write()
                if time.monotonic() - last_summary >= SUMMARY_SECONDS:
                    last_summary = time.monotonic()
                    logger.info("PROGRESSO | %s", summary_line(self.snapshot()))
            except Exception:
                logger.exception("Falha no heartbeat do status; tentando de novo no próximo ciclo.")

    # ------------------------------------------------------------ etapas

    def attach_stats(self, stats: HasCounters) -> None:
        """Contadores da execução, lidos a cada snapshot via `stats.counters()`."""
        with self._lock:
            self._stats = stats
            self._touch()

    def set_phase(self, phase: str | None) -> None:
        with self._lock:
            self._phase = phase
            self._position = {}
            self._touch()
        self.write()

    def set_position(self, **fields: Any) -> None:
        """Atualiza a posição na fase atual (month, query, item, action). Um campo
        passado como None é removido."""
        with self._lock:
            for key, value in fields.items():
                if value is None:
                    self._position.pop(key, None)
                else:
                    self._position[key] = value
            self._touch()

    def set_progress(self, fraction: float, **info: Any) -> None:
        """Fração concluída, com o que a explica (janelas feitas/total no modo
        vídeos, vídeos feitos/total no modo comentários)."""
        with self._lock:
            self._progress = {"fraction": fraction, **info}
            self._touch()

    def add_counts(self, **counts: int) -> None:
        """Contadores extras que não vivem no objeto de estatísticas."""
        with self._lock:
            self._extra_counts.update(counts)
            self._touch()

    # ------------------------------------------------------------ API

    def api_key_changed(self, index: int, count: int) -> None:
        """`index` começa em 1."""
        with self._lock:
            self._key_index = index
            self._key_count = count
            self._requests_current_key = Counter()
            self._touch()

    def api_request(self, method_id: str) -> None:
        """Requisição bem-sucedida (as recusadas não consomem quota)."""
        with self._lock:
            self._api_requests[method_id] += 1
            self._requests_current_key[method_id] += 1
            self._touch()

    def api_quota_exceeded(self) -> None:
        with self._lock:
            self._quota_exceeded += 1

    @contextmanager
    def waiting(self, reason: str, seconds: float) -> Iterator[None]:
        """Marca uma espera declarada (quota esgotada, nova tentativa após erro),
        para o status mostrar "aguardando até X" em vez de parecer travado."""
        now = _now()
        with self._lock:
            self._waiting = {"reason": reason, "since": now, "until": now + timedelta(seconds=seconds)}
            self._wait_counts[reason] += 1
        self.write()
        try:
            yield
        finally:
            with self._lock:
                self._waiting = None
                self._touch()
            self.write()

    # ------------------------------------------------------------ internos

    def _touch(self) -> None:
        # Chamado com _lock já adquirido.
        self._last_activity = _now()

    def _record_log(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if record.exc_info and record.exc_info[1] is not None:
            exc = record.exc_info[1]
            message = f"{message} [{type(exc).__name__}: {exc}]"
        entry = {
            "at": datetime.fromtimestamp(record.created).astimezone(),
            "level": record.levelname,
            "context": getattr(record, "context", "-"),
            "logger": record.name.removeprefix("ytcollector."),
            "message": message[:500],
        }
        with self._lock:
            if record.levelno >= logging.WARNING:
                self._log_counts[record.levelname] += 1
                self._problems.append(entry)
            else:
                self._milestones.append(entry)

    def snapshot(self) -> dict:
        """Retrato atual, só com tipos JSON (é o conteúdo do status.json)."""
        with self._lock:
            counters = Counter(self._extra_counts)
            if self._stats is not None:
                counters.update(self._stats.counters())
            snap = {
                **self._info,
                "status": self._status,
                "error": self._error,
                "started_at": self._started_at,
                "finished_at": self._finished_at,
                "heartbeat_at": _now(),
                "last_activity_at": self._last_activity,
                "waiting": self._waiting,
                "phase": self._phase,
                "progress": self._progress,
                "position": self._position,
                "counters": dict(counters),
                "api": {
                    "key_index": self._key_index,
                    "key_count": self._key_count,
                    "requests_current_key": sum(self._requests_current_key.values()),
                    "searches_current_key": self._requests_current_key[_SEARCH_METHOD],
                    "quota_exceeded": self._quota_exceeded,
                    "requests_total": sum(self._api_requests.values()),
                    "requests": dict(self._api_requests),
                },
                "waits": dict(self._wait_counts),
                "log_counts": dict(self._log_counts),
                "recent_problems": self._problems,
                "recent_events": self._milestones,
            }
            return _to_json(snap)

    def write(self) -> None:
        """Grava o status.json de forma atômica (arquivo temporário + os.replace).
        Uma falha de gravação nunca derruba a coleta."""
        if self.status_path is None:
            return
        snap = self.snapshot()
        error: OSError | None = None
        with self._write_lock:
            tmp = self.status_path.with_name(self.status_path.name + ".tmp")
            try:
                self.status_path.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
                os.replace(tmp, self.status_path)
            except OSError as exc:
                error = exc
        # Fora dos locks (ver docstring da classe); avisa só na primeira falha seguida.
        if error is not None and not self._write_failed:
            logger.warning("Não foi possível gravar %s: %s", self.status_path, error)
        self._write_failed = error is not None


# ---------------------------------------------------------------- apresentação


def _parse(ts: str | None) -> datetime | None:
    return datetime.fromisoformat(ts) if ts else None


def _clock(ts: str | None) -> str:
    parsed = _parse(ts)
    return parsed.strftime("%Y-%m-%d %H:%M:%S") if parsed else "?"


def _since(ts: str | None, now: datetime) -> float:
    parsed = _parse(ts)
    return (now - parsed).total_seconds() if parsed else 0.0


def _n(value: int | None) -> str:
    return f"{value or 0:,}".replace(",", ".")


def _pct(fraction: float | None) -> str:
    return f"{(fraction or 0.0) * 100:5.1f}%"


def _bar(fraction: float | None, width: int = 24) -> str:
    filled = round(max(0.0, min(1.0, fraction or 0.0)) * width)
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def _method_label(method_id: str) -> str:
    return method_id.removeprefix("youtube.").removesuffix(".list")


def _progress_detail(snap: dict) -> str:
    progress = snap.get("progress") or {}
    if "windows_total" in progress:
        detail = f"{_n(progress['windows_done'])}/{_n(progress['windows_total'])} janelas"
        if progress.get("frontier"):
            detail += f" (coletado de {progress['frontier']} até {progress['range_end']})"
        return detail
    if "items_total" in progress:
        return f"{_n(progress['items_done'])}/{_n(progress['items_total'])} vídeos"
    return "iniciando"


def _position_rows(position: dict) -> list[tuple[str, str, str]]:
    rows = []
    if month := position.get("month"):
        rows.append(("mês", f"{month['index']}/{month['total']}", month["month"]))
    if query := position.get("query"):
        window = f" [{query['start']}, {query['end']})" if "start" in query else ""
        rows.append(("query", f"{query['index']}/{query['total']}", f"{query['text']!r}{window}"))
    if item := position.get("item"):
        extra = f" ({_n(item['expected_comments'])} comentários esperados)" if "expected_comments" in item else ""
        rows.append(("vídeo", f"{_n(item['index'])}/{_n(item['total'])}", f"{item.get('video_id', '')}{extra}"))
    if action := position.get("action"):
        rows.append(("ação", "", action))
    return rows


def _remaining_lines(snap: dict) -> list[str]:
    progress = snap.get("progress") or {}
    if snap["status"] == "completed":
        return ["nada: execução concluída"]
    if "windows_total" in progress:
        left = progress["windows_total"] - progress["windows_done"]
        months = progress.get("months_left")
        line = f"{_n(left)} de {_n(progress['windows_total'])} janelas"
        if months is not None:
            line += f", em {_n(months)} meses (até {progress.get('range_start')})"
        lines = [line]
        if snap.get("phase") != "reclassificação":
            lines.append("depois: reclassificação dos vídeos indefinidos e manifest")
        return lines
    if "items_total" in progress:
        return [f"{_n(progress['items_total'] - progress['items_done'])} de {_n(progress['items_total'])} vídeos"]
    return ["ainda calculando"]


def _counters_lines(snap: dict) -> list[str]:
    counters = snap.get("counters") or {}
    if not counters:
        return ["(nada ainda)"]
    columns = _COMMENT_COLUMNS if snap["mode"] == "comments" else _VIDEO_COLUMNS
    widths = [max(len(label), len(_n(counters.get(key)))) for label, key in columns]
    lines = [
        "  ".join(label.rjust(w) for (label, _), w in zip(columns, widths)),
        "  ".join(_n(counters.get(key)).rjust(w) for (_, key), w in zip(columns, widths)),
    ]
    if snap["mode"] != "comments":
        lines.append(
            "trunc.? = janelas possivelmente truncadas pela API | indisp. = sem detalhes na API "
            "(removido ou privado)"
        )
        lines.append(
            f"classificação: cache v1 {_n(counters.get('classified_cache_v1'))} | "
            f"duração > 4 min {_n(counters.get('classified_duration'))} | "
            f"GET /shorts: short {_n(counters.get('classified_http_short'))}, "
            f"rv {_n(counters.get('classified_http_rv'))}, "
            f"indefinido {_n(counters.get('classified_http_unknown'))}"
        )
    return lines


def _log_entry_line(entry: dict) -> str:
    return f"{_clock(entry['at'])} {entry['level']:<7} [{entry['context']}] {entry['logger']}: {entry['message']}"


def _health_lines(snap: dict, now: datetime) -> list[str]:
    status = snap["status"]
    elapsed = format_duration(
        ((_parse(snap["finished_at"]) or now) - _parse(snap["started_at"])).total_seconds()
    )
    if status == "completed":
        return [f"CONCLUÍDA em {_clock(snap['finished_at'])} (duração {elapsed})"]
    if status in ("failed", "interrupted"):
        return [
            f"{_STATUS_LABELS[status]} em {_clock(snap['finished_at'])} após {elapsed}: {snap.get('error') or '?'}",
            "Rode o mesmo comando `run` para retomar de onde parou (detalhes em errors.log).",
        ]

    heartbeat_age = _since(snap["heartbeat_at"], now)
    if heartbeat_age > STALE_HEARTBEAT_SECONDS:
        return [
            f"SEM RESPOSTA: o status diz 'em execução', mas o último heartbeat foi há "
            f"{format_duration(heartbeat_age)} ({_clock(snap['heartbeat_at'])}).",
            "O processo provavelmente morreu (kill -9, falta de memória, reboot). Confira com `ps` e "
            "rode o mesmo comando `run` para retomar.",
        ]

    lines = [f"EM EXECUÇÃO há {elapsed} (desde {_clock(snap['started_at'])})"]
    if waiting := snap.get("waiting"):
        remaining = -_since(waiting["until"], now)
        lines.append(
            f"AGUARDANDO: {waiting['reason']}; retoma por volta de {_clock(waiting['until'])} "
            f"(em {format_duration(remaining)})"
        )
    else:
        idle = _since(snap["last_activity_at"], now)
        if idle > IDLE_WARNING_SECONDS:
            lines.append(f"ATENÇÃO: nenhuma atividade há {format_duration(idle)}; o processo pode estar travado.")
        else:
            lines.append(f"última atividade há {format_duration(idle)}")
    return lines


def render_status(snap: dict, *, log_dir: Path | None = None, now: datetime | None = None) -> str:
    """Painel legível de um status.json (usado por `ytcollector status`)."""
    now = now or _now()
    out: list[str] = []

    def section(title: str, lines: list[str]) -> None:
        out.append("")
        out.append(title)
        out.extend(f"  {line}" for line in lines)

    out.append(
        f"ytcollector | coleta {snap.get('collection_id')} | execução {snap['run_id']} | PID {snap['pid']} @ "
        f"{snap['host']} | config {snap.get('config_path')}"
    )
    health = _health_lines(snap, now)
    out.append(f"Situação: {health[0]}")
    out.extend(f"          {line}" for line in health[1:])
    out.append(f"Modo:     {_MODE_LABELS.get(snap['mode'], snap['mode'])}")
    if snap.get("phase"):
        out.append(f"Fase:     {snap['phase']}")

    fraction = (snap.get("progress") or {}).get("fraction")
    section("PROGRESSO", [f"{_bar(fraction)} {_pct(fraction)}  {_progress_detail(snap)}"])

    rows = _position_rows(snap.get("position") or {})
    title = "ETAPA ATUAL" if snap["status"] == "running" else "ONDE PAROU"
    section(title, [f"{label:<8}{counter:<12}{detail}" for label, counter, detail in rows] or ["-"])

    section("O QUE FALTA", _remaining_lines(snap))
    section("CONTADORES (esta execução)", _counters_lines(snap))

    api = snap["api"]
    api_lines = []
    if api.get("key_index"):
        api_lines.append(
            f"chave atual {api['key_index']}/{api['key_count']} | desde que entrou em uso: "
            f"{_n(api['searches_current_key'])} buscas (limite {_n(_SEARCH_DAILY_LIMIT)}/dia por projeto), "
            f"{_n(api['requests_current_key'])} requisições (limite {_n(_UNITS_DAILY_LIMIT)} unidades/dia "
            "por projeto)"
        )
    by_method = ", ".join(
        f"{_method_label(m)} {_n(n)}" for m, n in sorted(api["requests"].items(), key=lambda kv: -kv[1])
    )
    api_lines.append(f"requisições: {_n(api['requests_total'])}" + (f" ({by_method})" if by_method else ""))
    waits = ", ".join(f"{reason} {n}x" for reason, n in snap["waits"].items())
    api_lines.append(f"quota excedida {api['quota_exceeded']}x" + (f" | esperas: {waits}" if waits else ""))
    section("API", api_lines)

    counts = snap["log_counts"]
    errors = counts.get("ERROR", 0) + counts.get("CRITICAL", 0)
    where = f" (lista completa em {log_dir / ERRORS_LOG_NAME})" if log_dir else ""
    problems = [_log_entry_line(e) for e in snap["recent_problems"][-_RECENT_SHOWN:]]
    section(
        f"AVISOS E ERROS: {_n(counts.get('WARNING'))} avisos, {_n(errors)} erros{where}",
        problems or ["nenhum"],
    )
    events = [_log_entry_line(e) for e in snap["recent_events"][-_RECENT_SHOWN:]]
    section("ÚLTIMOS EVENTOS", events or ["nenhum"])

    if log_dir:
        out.append("")
        out.append(f"Log completo: {log_dir / MAIN_LOG_NAME}")
    return "\n".join(out)


def summary_line(snap: dict) -> str:
    """Resumo de uma linha, logado periodicamente ("PROGRESSO | ...") e ao final."""
    parts = []
    fraction = (snap.get("progress") or {}).get("fraction")
    if fraction is not None:
        parts.append(f"{_pct(fraction).strip()} ({_progress_detail(snap)})")
    position = snap.get("position") or {}
    where = []
    if month := position.get("month"):
        where.append(f"mês {month['month']}")
    if query := position.get("query"):
        where.append(f"query {query['index']}/{query['total']} {query['text']!r}")
    if item := position.get("item"):
        where.append(f"vídeo {item['index']}/{item['total']}")
    if where:
        parts.append(" ".join(where))

    counters = snap.get("counters") or {}
    if snap["mode"] == "comments":
        parts.append(
            f"vídeos {_n(counters.get('comments_videos_processed'))}, threads {_n(counters.get('comment_threads'))}, "
            f"respostas {_n(counters.get('comment_replies'))}"
        )
    else:
        parts.append(
            f"novos {_n(counters.get('new_videos'))}, janelas {_n(counters.get('windows'))}, "
            f"páginas {_n(counters.get('pages'))}"
        )

    api = snap["api"]
    if api.get("key_index"):
        parts.append(
            f"chave {api['key_index']}/{api['key_count']} ({_n(api['searches_current_key'])} buscas, "
            f"{_n(api['requests_current_key'])} req.)"
        )
    if waiting := snap.get("waiting"):
        parts.append(f"AGUARDANDO até {_clock(waiting['until'])}: {waiting['reason']}")
    counts = snap["log_counts"]
    errors = counts.get("ERROR", 0) + counts.get("CRITICAL", 0)
    parts.append(f"avisos {_n(counts.get('WARNING'))}, erros {_n(errors)}")
    return " | ".join(parts)
