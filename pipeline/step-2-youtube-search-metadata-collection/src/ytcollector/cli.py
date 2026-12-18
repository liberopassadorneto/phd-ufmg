"""Ponto de entrada CLI.

- `run --config <yaml>`: executa a coleta (vídeos ou comentários, conforme
  `comments_collection_mode`). Retoma de onde parou, confere a trava da coleta e,
  no modo vídeos, grava `<data_dir>/manifest.json` ao final (também se a execução
  for interrompida ou falhar, marcado como parcial).
- `seed --config <yaml>`: monta o cache de classificação Short/RV a partir da v1.
- `manifest --config <yaml>`: regera o manifest a partir do estado salvo.
- `status --config <yaml>`: painel de acompanhamento (lê `<data_dir>/logs/status.json`).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from ytcollector import state
from ytcollector.api import ApiKeysMissingError, YouTubeAPIManager, load_api_keys
from ytcollector.config import Config, ConfigError, config_sha256, load_config
from ytcollector.logging_setup import add_file_logging, setup_logging
from ytcollector.manifest import git_commit_hash, key_fingerprints, write_manifest
from ytcollector.progress import (
    MILESTONE,
    STATUS_FILE_NAME,
    ProgressTracker,
    render_status,
)
from ytcollector.reuse import ReuseError, build_classification_cache
from ytcollector.runner import collect_comments, collect_videos

logger = logging.getLogger("ytcollector.cli")

LOG_DIR_NAME = "logs"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ytcollector")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Executa (ou retoma) a coleta descrita num YAML")
    run_parser.add_argument("--config", required=True, type=Path, help="Caminho do YAML da coleta")
    run_parser.add_argument(
        "--allow-config-change",
        action="store_true",
        help="Aceita retomar com uma config diferente da primeira execução (fica registrado no manifest)",
    )
    run_parser.add_argument("--log-level", default="INFO", help="DEBUG, INFO, WARNING, ERROR (default: INFO)")

    seed_parser = subparsers.add_parser("seed", help="Monta o cache de classificação Short/RV a partir da v1")
    seed_parser.add_argument("--config", required=True, type=Path, help="Caminho do YAML da coleta")

    manifest_parser = subparsers.add_parser("manifest", help="Regera <data_dir>/manifest.json do estado salvo")
    manifest_parser.add_argument("--config", required=True, type=Path, help="Caminho do YAML da coleta")

    status_parser = subparsers.add_parser(
        "status", help="Mostra etapa, progresso, o que falta e erros da execução (em andamento ou última)"
    )
    status_parser.add_argument(
        "--config", type=Path, help="YAML da coleta (usado só para achar o data_dir; default: data_dir '.')"
    )
    status_parser.add_argument(
        "--watch", type=float, metavar="SEGUNDOS", help="Atualiza a tela a cada SEGUNDOS até Ctrl+C"
    )
    return parser


def _load_config_or_exit(path: Path) -> Config:
    try:
        return load_config(path)
    except ConfigError as exc:
        logger.error("Config inválida: %s", exc)
        raise SystemExit(1) from exc


def _raise_interrupt(signum: int, frame: object) -> None:
    raise KeyboardInterrupt(f"sinal {signal.Signals(signum).name}")


def _install_signal_handlers() -> None:
    """SIGTERM (`kill`, `systemctl stop`) e SIGHUP (terminal fechado) viram
    KeyboardInterrupt, para a interrupção ficar registrada no log e no status em
    vez de matar o processo em silêncio. Sinais já ignorados (ex.: SIGHUP sob
    `nohup`) continuam ignorados."""
    for name in ("SIGTERM", "SIGHUP"):
        signum = getattr(signal, name, None)
        if signum is not None and signal.getsignal(signum) == signal.SIG_DFL:
            signal.signal(signum, _raise_interrupt)


def _seed_if_needed(config: Config) -> None:
    """Monta o cache da v1 na primeira execução, se `reuse` estiver configurado."""
    if config.comments_collection_mode or not config.reuse.enabled:
        return
    if state.load_classification_cache_meta(config.data_dir) is not None:
        return
    logger.info("Cache de classificação da v1 ainda não montado; montando agora (ytcollector seed).")
    build_classification_cache(config)


def _write_manifest_safely(config: Config, config_path: Path) -> None:
    try:
        write_manifest(config, config_path=config_path)
    except Exception:
        logger.exception("Não foi possível gravar o manifest; rode `ytcollector manifest` depois.")


def _run(args: argparse.Namespace, log_level: int) -> None:
    config = _load_config_or_exit(args.config)
    try:
        api_keys = load_api_keys(config.youtube_api_keys_env)
    except ApiKeysMissingError as exc:
        logger.error(str(exc))
        raise SystemExit(1) from exc

    data_dir = config.data_dir
    log_dir = data_dir / LOG_DIR_NAME
    add_file_logging(log_dir, log_level)

    config_hash = config.collection_hash()
    try:
        config_changed = state.ensure_collection(
            data_dir, config.collection_id, config_hash, allow_config_change=args.allow_config_change
        )
    except state.CollectionMismatchError as exc:
        logger.error(str(exc))
        raise SystemExit(1) from exc

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    mode = "comments" if config.comments_collection_mode else "videos"
    tracker = ProgressTracker(
        log_dir / STATUS_FILE_NAME,
        run_id=run_id,
        mode=mode,
        config_path=str(args.config),
        collection_id=config.collection_id,
    )
    logging.getLogger().addHandler(tracker.log_handler)

    logger.info(
        "===== Início da execução %s | coleta %s | config=%s | modo=%s | PID %s =====",
        run_id,
        config.collection_id,
        args.config,
        mode,
        os.getpid(),
        extra=MILESTONE,
    )
    if config_changed:
        logger.warning("A config mudou desde a primeira execução desta coleta (--allow-config-change).")
    logger.info(
        "Plano: %s queries | janelas mensais de %s a %s (exclusivo) | %s chaves de API | dados em %s",
        len(config.queries),
        config.first_start_date,
        config.end_date,
        len(api_keys),
        data_dir,
    )
    state.record_execution_start(
        data_dir,
        run_id=run_id,
        mode=mode,
        pid=os.getpid(),
        git_commit=git_commit_hash(),
        config_sha256=config_sha256(args.config),
        collection_config_hash=config_hash,
        config_changed=config_changed,
        api_keys=key_fingerprints(api_keys),
    )

    _install_signal_handlers()
    tracker.start()
    try:
        _seed_if_needed(config)
        api = YouTubeAPIManager(api_keys, try_again_timeout=config.try_again_timeout, tracker=tracker)
        started = time.monotonic()
        if config.comments_collection_mode:
            collect_comments(config, api, tracker)
        else:
            collect_videos(config, api, tracker, run_id=run_id)
        logger.debug("Coleta concluída em %.0fs.", time.monotonic() - started)
    except KeyboardInterrupt as exc:
        reason = str(exc) or "Ctrl+C"
        logger.warning("Execução interrompida (%s). O progresso salvo em state/ permite retomar.", reason)
        state.record_execution_end(data_dir, run_id, "interrupted", f"interrompida ({reason})")
        if mode == "videos":
            _write_manifest_safely(config, args.config)
        tracker.finish("interrupted", error=f"interrompida ({reason})")
        raise SystemExit(130) from None
    except Exception as exc:
        logger.critical("Execução abortada por erro inesperado: %s: %s", type(exc).__name__, exc, exc_info=True)
        state.record_execution_end(data_dir, run_id, "failed", f"{type(exc).__name__}: {exc}")
        if mode == "videos":
            _write_manifest_safely(config, args.config)
        tracker.finish("failed", error=f"{type(exc).__name__}: {exc}")
        raise SystemExit(1) from None
    else:
        state.record_execution_end(data_dir, run_id, "completed")
        if mode == "videos":
            _write_manifest_safely(config, args.config)
        tracker.finish("completed")
    finally:
        logging.getLogger().removeHandler(tracker.log_handler)


def _seed(args: argparse.Namespace) -> None:
    config = _load_config_or_exit(args.config)
    collection = state.load_collection(config.data_dir)
    if collection and collection.get("collection_id") != config.collection_id:
        logger.error(
            "%s pertence à coleta %r, não a %r.", config.data_dir, collection.get("collection_id"), config.collection_id
        )
        raise SystemExit(1)
    try:
        build_classification_cache(config)
    except ReuseError as exc:
        logger.error(str(exc))
        raise SystemExit(1) from exc


def _manifest(args: argparse.Namespace) -> None:
    config = _load_config_or_exit(args.config)
    collection = state.load_collection(config.data_dir)
    if collection is None:
        logger.error("Nenhuma coleta iniciada em %s (state/collection.json ausente).", config.data_dir)
        raise SystemExit(1)
    if collection.get("collection_id") != config.collection_id:
        logger.error(
            "%s pertence à coleta %r, não a %r.", config.data_dir, collection.get("collection_id"), config.collection_id
        )
        raise SystemExit(1)
    write_manifest(config, config_path=args.config)


def _read_status(path: Path) -> dict | None:
    # O arquivo é trocado atomicamente, mas no Windows a troca pode colidir com a
    # leitura; uma segunda tentativa resolve.
    for attempt in range(3):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, json.JSONDecodeError):
            if attempt == 2:
                raise
            time.sleep(0.2)
    return None


def _status(args: argparse.Namespace) -> None:
    data_dir = _load_config_or_exit(args.config).data_dir if args.config else Path(".")
    log_dir = data_dir / LOG_DIR_NAME
    status_path = log_dir / STATUS_FILE_NAME

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        while True:
            snapshot = _read_status(status_path)
            if snapshot is None:
                text = (
                    f"Nenhum status em {status_path}. Nenhuma execução foi iniciada com este data_dir "
                    "(confira o --config)."
                )
            else:
                text = render_status(snapshot, log_dir=log_dir)
            if args.watch:
                print("\033[2J\033[H", end="")  # limpa a tela
            print(text, flush=True)
            if not args.watch:
                if snapshot is None:
                    raise SystemExit(1)
                return
            time.sleep(args.watch)
    except KeyboardInterrupt:
        pass


def main(argv: list[str] | None = None) -> None:
    load_dotenv()
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        log_level = getattr(logging, args.log_level.upper(), logging.INFO)
        setup_logging(log_level)
        _run(args, log_level)
    elif args.command == "seed":
        setup_logging(logging.INFO)
        _seed(args)
    elif args.command == "manifest":
        setup_logging(logging.INFO)
        _manifest(args)
    elif args.command == "status":
        setup_logging(logging.WARNING)
        _status(args)


if __name__ == "__main__":
    main()
