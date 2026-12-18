"""Configuração central de logging (substitui os prints/log() do notebook).

Console (stderr) desde o início e, depois que a config é lida, arquivos em
`<data_dir>/logs/` (ver `add_file_logging`). Cada linha traz data e hora
completas (a coleta roda por dias) e o modo em andamento (`[videos]`/`[comments]`),
definido pelo ProgressTracker via `set_log_context`.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_FORMAT = "%(asctime)s %(levelname)-7s [%(context)s] %(shortname)s: %(message)s"
_DATEFMT = "%Y-%m-%d %H:%M:%S"

MAIN_LOG_NAME = "collector.log"
ERRORS_LOG_NAME = "errors.log"

# Rotação por tamanho: até ~200 MB de log completo e ~50 MB de erros por data_dir.
_MAIN_MAX_BYTES = 20 * 1024 * 1024
_MAIN_BACKUPS = 10
_ERRORS_MAX_BYTES = 10 * 1024 * 1024
_ERRORS_BACKUPS = 5

# Bibliotecas de terceiros ficam em WARNING mesmo com --log-level DEBUG: em DEBUG a
# googleapiclient loga a URL completa de cada requisição, que inclui a chave de API
# (`key=AIza...`), e o urllib3 loga cada conexão aberta.
_THIRD_PARTY_LOGGERS = ("googleapiclient", "urllib3", "httplib2")

_context = "-"


def set_log_context(value: str | None) -> None:
    """Define o rótulo mostrado entre colchetes em cada linha (ex.: o modo)."""
    global _context
    _context = value or "-"


class ContextFilter(logging.Filter):
    """Acrescenta `context` e `shortname` (nome do logger sem o prefixo do pacote)."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.context = _context
        record.shortname = record.name.removeprefix("ytcollector.")
        return True


def _attach(handler: logging.Handler, level: int) -> None:
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(_FORMAT, datefmt=_DATEFMT))
    handler.addFilter(ContextFilter())
    logging.getLogger().addHandler(handler)


def setup_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    root.setLevel(level)
    _attach(logging.StreamHandler(), level)
    for name in _THIRD_PARTY_LOGGERS:
        logging.getLogger(name).setLevel(max(level, logging.WARNING))


def add_file_logging(log_dir: Path, level: int = logging.INFO) -> None:
    """Grava `collector.log` (tudo a partir de `level`) e `errors.log` (só WARNING+)
    em `log_dir`, ambos com rotação por tamanho e em modo append entre execuções."""
    log_dir.mkdir(parents=True, exist_ok=True)
    _attach(
        RotatingFileHandler(
            log_dir / MAIN_LOG_NAME, maxBytes=_MAIN_MAX_BYTES, backupCount=_MAIN_BACKUPS, encoding="utf-8"
        ),
        level,
    )
    _attach(
        RotatingFileHandler(
            log_dir / ERRORS_LOG_NAME, maxBytes=_ERRORS_MAX_BYTES, backupCount=_ERRORS_BACKUPS, encoding="utf-8"
        ),
        logging.WARNING,
    )
