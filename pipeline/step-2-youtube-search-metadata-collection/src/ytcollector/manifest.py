"""Manifest de uma coleta: `<data_dir>/manifest.json`.

Um manifest descreve uma única coleta (`collection_id`) e reúne todas as execuções
de retomada dela. É calculado do estado salvo (ledger de janelas, registros de
classificação e execuções), então pode ser regerado a qualquer momento com
`ytcollector manifest`. Não traz campos de idioma: isso é do manifest do
pré-filtro de idioma.

Para cada query, `months` traz uma entrada por janela mensal planejada, do mês da
data de início da query até o `end_date`. Janelas ainda não buscadas aparecem com
status `pendente`, e o manifest fica com `"parcial": true`.
"""

from __future__ import annotations

import hashlib
import logging
import subprocess
import tomllib
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from ytcollector import search, state
from ytcollector.classify import METHOD_CACHE_V1
from ytcollector.config import Config

logger = logging.getLogger("ytcollector.manifest")

MANIFEST_FILE_NAME = "manifest.json"
STATUS_PENDING = "pendente"
_REPO_ROOT = Path(__file__).resolve().parents[2]
_WINDOW_FIELDS = (
    "searched_at",
    "run_id",
    "pages",
    "page_sizes",
    "items",
    "total_results_estimate",
    "status",
    "reasons",
    "new_videos",
    "already_in_v2",
    "unavailable",
    "from_cache",
)


def git_commit_hash() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=_REPO_ROOT, capture_output=True, text=True, check=False
        )
    except OSError:
        return None
    if result.returncode != 0:
        logger.warning("Não foi possível obter o hash do commit git: %s", result.stderr.strip())
        return None
    return result.stdout.strip()


def dependency_versions() -> dict[str, str]:
    lock_path = _REPO_ROOT / "uv.lock"
    if not lock_path.is_file():
        logger.warning("uv.lock não encontrado em %s; versões de libs omitidas.", lock_path)
        return {}
    with lock_path.open("rb") as f:
        data = tomllib.load(f)
    return {pkg["name"]: pkg["version"] for pkg in data.get("package", []) if "version" in pkg}


def key_fingerprints(api_keys: list[str]) -> dict:
    """Chaves por contagem e impressão digital (SHA-256 truncado), nunca pelo valor."""
    return {
        "count": len(api_keys),
        "fingerprints": [hashlib.sha256(key.encode("utf-8")).hexdigest()[:12] for key in api_keys],
    }


def _format_counts(video_ids, formats: dict[str, str]) -> dict[str, int]:
    counts = Counter(formats.get(vid, "sem_detalhes") for vid in video_ids)
    return {"short": counts["short"], "rv": counts["rv"], "unknown": counts["unknown"],
            "sem_detalhes": counts["sem_detalhes"]}


def build_manifest(config: Config, *, config_path: Path | None = None) -> dict[str, Any]:
    data_dir = config.data_dir
    plan = search.plan_windows(config.queries, config.end_date)
    ledger = {(w["query"], w["start"], w["end"]): w for w in state.load_windows(data_dir)}
    classifications = state.latest_classifications(data_dir)
    formats = {vid: rec["format"] for vid, rec in classifications.items()}
    executions = state.load_executions(data_dir)

    # Cada vídeo é atribuído à primeira busca (no tempo) que o encontrou.
    first_found: dict[str, tuple[str, str, str]] = {}
    for key, record in sorted(ledger.items(), key=lambda kv: kv[1]["searched_at"]):
        for vid in record["video_ids"]:
            first_found.setdefault(vid, key)
    first_found_by_window = Counter(first_found.values())

    queries: dict[str, dict] = {}
    by_query: dict[str, list[search.PlannedWindow]] = defaultdict(list)
    for window in plan:
        by_query[window.query].append(window)

    all_hits: set[str] = set()
    pages_total = 0
    truncated_total = 0
    for query in config.queries:
        months = []
        query_ids: set[str] = set()
        hits = pages = truncated = done = 0
        searched = []
        for window in sorted(by_query[query.term], key=lambda w: w.start):
            record = ledger.get(window.key)
            entry: dict[str, Any] = {"month": window.month, "start": window.start.isoformat(),
                                     "end": window.end.isoformat()}
            if record is None:
                entry["status"] = STATUS_PENDING
                months.append(entry)
                continue
            done += 1
            entry.update({field: record.get(field) for field in _WINDOW_FIELDS})
            entry["first_found_here"] = first_found_by_window[window.key]
            entry.update(_format_counts(record["video_ids"], formats))
            months.append(entry)
            query_ids.update(record["video_ids"])
            hits += record["items"]
            pages += record["pages"]
            truncated += record["status"] == search.STATUS_POSSIBLY_TRUNCATED
            searched.append(record["searched_at"])
        all_hits |= query_ids
        pages_total += pages
        truncated_total += truncated
        queries[query.term] = {
            "start_date": query.start_date.isoformat(),
            "first_searched_at": min(searched) if searched else None,
            "last_searched_at": max(searched) if searched else None,
            "totals": {
                "hits": hits,
                "unique_videos": len(query_ids),
                "first_found_here": sum(1 for key in first_found.values() if key[0] == query.term),
                **_format_counts(query_ids, formats),
                "pages": pages,
                "windows": done,
                "windows_planned": len(by_query[query.term]),
                "windows_possibly_truncated": truncated,
            },
            "months": months,
        }

    detailed = [vid for vid in all_hits if vid in formats]
    by_format = Counter(formats[vid] for vid in detailed)
    cache_hits = sum(1 for vid in detailed if classifications[vid].get("method") == METHOD_CACHE_V1)
    cache_meta = state.load_classification_cache_meta(data_dir)
    last_start = next((e for e in reversed(executions) if e.get("started_at")), {})
    windows_done = sum(1 for w in plan if w.key in ledger)

    return {
        "collection": state.load_collection(data_dir),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "parcial": windows_done < len(plan),
        "config": config.to_dict(),
        "config_path": str(config_path) if config_path else None,
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest() if config_path else None,
        "git_commit": git_commit_hash(),
        "dependency_versions": dependency_versions(),
        "api_keys": last_start.get("api_keys"),
        "parameters": {"window": "mensal", "max_pages_complete": config.max_pages_complete},
        "executions": [
            {
                **execution,
                "pages": sum(r["pages"] for r in ledger.values() if r.get("run_id") == execution["run_id"]),
                "windows": sum(1 for r in ledger.values() if r.get("run_id") == execution["run_id"]),
                "new_videos": sum(r["new_videos"] for r in ledger.values() if r.get("run_id") == execution["run_id"]),
            }
            for execution in executions
        ],
        "reuse": {
            "cache": cache_meta,
            "cache_hits": cache_hits,
            "http_classifications_avoided": cache_hits,
        },
        "totals": {
            "videos": len(detailed),
            "short": by_format["short"],
            "rv": by_format["rv"],
            "unknown": by_format["unknown"],
            "unavailable": len(all_hits) - len(detailed),
            "search_pages": pages_total,
            "windows": windows_done,
            "windows_planned": len(plan),
            "windows_possibly_truncated": truncated_total,
        },
        "queries": queries,
    }


def write_manifest(config: Config, *, config_path: Path | None = None) -> Path:
    manifest = build_manifest(config, config_path=config_path)
    path = Path(config.data_dir) / MANIFEST_FILE_NAME
    state.write_json_atomic(path, manifest)
    logger.info(
        "Manifest gravado em %s (%s vídeos, %s/%s janelas%s).",
        path,
        manifest["totals"]["videos"],
        manifest["totals"]["windows"],
        manifest["totals"]["windows_planned"],
        ", parcial" if manifest["parcial"] else "",
    )
    return path
