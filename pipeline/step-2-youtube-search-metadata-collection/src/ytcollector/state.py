"""Estado de uma coleta, persistido em `<data_dir>/state/`.

- `collection.json`: identidade da coleta (`collection_id` e hash da config resolvida
  da primeira execução, `Config.collection_hash`). É a trava que impede misturar coletas no mesmo `data_dir`.
- `executions.jsonl`: início e fim de cada execução (retomada) desta coleta.
- `windows.jsonl`: o ledger. Uma linha por janela concluída (query x mês), com os
  sinais de paginação, o status de truncamento e os IDs devolvidos, em ordem. É a
  fonte da retomada e do manifest.
- `processed_videos.txt`: vídeos já detalhados e classificados como short ou rv.
- `channels_fetched.txt`: canais cujos detalhes já foram buscados.
- `classification_cache.jsonl` e `.meta.json`: cache de classificação da v1,
  montado por `ytcollector seed` (reuse.py).
- `comments_processed.txt`: vídeos com comentários já coletados.

Arquivos append-only toleram uma última linha cortada por interrupção.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from ytcollector import storage

logger = logging.getLogger("ytcollector.state")

COLLECTION_FILE = "collection.json"
EXECUTIONS_FILE = "executions.jsonl"
WINDOWS_FILE = "windows.jsonl"
PROCESSED_FILE = "processed_videos.txt"
CHANNELS_FILE = "channels_fetched.txt"
CACHE_FILE = "classification_cache.jsonl"
CACHE_META_FILE = "classification_cache.meta.json"
COMMENTS_FILE = "comments_processed.txt"


class CollectionMismatchError(Exception):
    """O `data_dir` pertence a outra coleta, ou a config mudou sem autorização."""


def state_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "state"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # linha cortada por uma interrupção no meio da gravação
    return records


def write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# ------------------------------------------------------------------ trava da coleta


def ensure_collection(
    data_dir: Path, collection_id: str, config_hash: str, *, allow_config_change: bool = False
) -> bool:
    """Confere (ou cria, na primeira execução) a identidade da coleta deste
    `data_dir`. Devolve True se a config mudou e a mudança foi autorizada."""
    path = state_dir(data_dir) / COLLECTION_FILE
    if not path.is_file():
        write_json_atomic(
            path, {"collection_id": collection_id, "config_sha256": config_hash, "created_at": _now()}
        )
        return False
    current = json.loads(path.read_text(encoding="utf-8"))
    if current.get("collection_id") != collection_id:
        raise CollectionMismatchError(
            f"{data_dir} pertence à coleta {current.get('collection_id')!r}, não a {collection_id!r}. "
            "Use outro data_dir para outra coleta."
        )
    if current.get("config_sha256") != config_hash:
        if not allow_config_change:
            raise CollectionMismatchError(
                "A config mudou desde a primeira execução desta coleta. Para seguir mesmo assim, rode "
                "com --allow-config-change (a mudança fica registrada no manifest)."
            )
        return True
    return False


def load_collection(data_dir: Path) -> dict | None:
    path = state_dir(data_dir) / COLLECTION_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


# ------------------------------------------------------------------ execuções


def record_execution_start(data_dir: Path, **fields: Any) -> None:
    _append_jsonl(state_dir(data_dir) / EXECUTIONS_FILE, {"event": "start", "at": _now(), **fields})


def record_execution_end(data_dir: Path, run_id: str, status: str, error: str | None = None) -> None:
    _append_jsonl(
        state_dir(data_dir) / EXECUTIONS_FILE,
        {"event": "end", "at": _now(), "run_id": run_id, "status": status, "error": error},
    )


def load_executions(data_dir: Path) -> list[dict]:
    """Uma entrada por execução, juntando início e fim. Sem fim registrado, a
    execução aparece com status `sem_registro_de_fim` (processo morto)."""
    executions: dict[str, dict] = {}
    for record in _read_jsonl(state_dir(data_dir) / EXECUTIONS_FILE):
        run_id = record.get("run_id")
        if not run_id:
            continue
        entry = executions.setdefault(run_id, {"run_id": run_id, "status": "sem_registro_de_fim"})
        if record["event"] == "start":
            entry.update({k: v for k, v in record.items() if k not in ("event", "at")}, started_at=record["at"])
        elif record["event"] == "end":
            entry.update(ended_at=record["at"], status=record.get("status"), error=record.get("error"))
    return list(executions.values())


# ------------------------------------------------------------------ ledger de janelas


def append_window(data_dir: Path, record: dict) -> None:
    _append_jsonl(state_dir(data_dir) / WINDOWS_FILE, record)


def load_windows(data_dir: Path) -> list[dict]:
    """Janelas concluídas. Se uma janela aparecer mais de uma vez, vale a última."""
    latest: dict[tuple[str, str, str], dict] = {}
    for record in _read_jsonl(state_dir(data_dir) / WINDOWS_FILE):
        latest[(record["query"], record["start"], record["end"])] = record
    return list(latest.values())


# ------------------------------------------------------------------ conjuntos de IDs


def _load_ids(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    return {line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


def _append_ids(path: Path, ids: Iterable[str]) -> None:
    ids = list(ids)
    if not ids:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write("".join(i + "\n" for i in ids))


def load_processed_videos(data_dir: Path) -> set[str]:
    return _load_ids(state_dir(data_dir) / PROCESSED_FILE)


def mark_videos_processed(data_dir: Path, video_ids: Iterable[str]) -> None:
    _append_ids(state_dir(data_dir) / PROCESSED_FILE, video_ids)


def load_fetched_channels(data_dir: Path) -> set[str]:
    return _load_ids(state_dir(data_dir) / CHANNELS_FILE)


def mark_channels_fetched(data_dir: Path, channel_ids: Iterable[str]) -> None:
    _append_ids(state_dir(data_dir) / CHANNELS_FILE, channel_ids)


def load_comments_processed(data_dir: Path) -> set[str]:
    return _load_ids(state_dir(data_dir) / COMMENTS_FILE)


def mark_comments_processed(data_dir: Path, video_id: str) -> None:
    _append_ids(state_dir(data_dir) / COMMENTS_FILE, [video_id])


# ------------------------------------------------------------------ classificação


def write_classification_cache(data_dir: Path, entries: list[dict], meta: dict) -> None:
    """Grava o cache inteiro de uma vez (substitui o anterior)."""
    path = state_dir(data_dir) / CACHE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for entry in entries:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    os.replace(tmp, path)
    write_json_atomic(state_dir(data_dir) / CACHE_META_FILE, meta)


def load_classification_cache(data_dir: Path) -> dict[str, str]:
    """video_id -> "short"/"rv", vindo da v1."""
    return {e["video_id"]: e["format"] for e in _read_jsonl(state_dir(data_dir) / CACHE_FILE)}


def load_classification_cache_meta(data_dir: Path) -> dict | None:
    path = state_dir(data_dir) / CACHE_META_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def latest_classifications(data_dir: Path) -> dict[str, dict]:
    """video_id -> último registro de classificação gravado em raw/classification."""
    latest: dict[str, dict] = {}
    for envelope in storage.iter_raw(data_dir, "classification"):
        record = envelope["response"]
        latest[record["video_id"]] = {**record, "collected_at": envelope["collected_at"]}
    return latest
