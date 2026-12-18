"""Reaproveitamento da coleta v1: cache de classificação Short/RV.

A v2 é substitutiva: a amostra dela vem só das suas buscas. Da v1 se reaproveita
apenas o rótulo Short/RV de cada vídeo, que custou um GET por vídeo, para que um
vídeo da v1 devolvido de novo pela busca da v2 não precise ser reclassificado.

Fontes (todas da coleta v1 do servidor):
- o parquet derivado da v1 (`video_id` + `collection_format`): os vídeos salvos;
- opcionalmente, o `processed_videos.txt` de cada passada. Ele lista os salvos e
  também os descartados por formato errado: um ID da passada Shorts que não foi
  salvo como Short era um RV, e um ID da passada RV que não foi salvo como RV era
  um Short. Sem o parquet não dá para separar os dois casos, então as listas
  exigem o parquet.

`build_classification_cache` é idempotente: refaz o cache inteiro a cada execução.
"""

from __future__ import annotations

import hashlib
import logging
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd

from ytcollector import state
from ytcollector.config import Config

logger = logging.getLogger("ytcollector.reuse")

SOURCE_SAVED = "v1_salvo"
SOURCE_DISCARDED_IN_SHORTS = "v1_descartado_na_passada_shorts"
SOURCE_DISCARDED_IN_RV = "v1_descartado_na_passada_rv"
_V1_LABELS = {"shorts": "short", "rv": "rv"}


class ReuseError(Exception):
    """Fonte da v1 ausente ou fora do formato esperado."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_ids(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def merge_v1_labels(
    saved: dict[str, str], shorts_pass: list[str] | None, rv_pass: list[str] | None
) -> tuple[dict[str, tuple[str, str]], int]:
    """Junta os rótulos da v1. Pura.

    `saved`: video_id -> "short"/"rv" dos vídeos salvos. `shorts_pass`/`rv_pass`:
    IDs processados em cada passada. Devolve video_id -> (rótulo, origem) e quantos
    vídeos ficaram de fora por rótulos contraditórios."""
    labels: dict[str, tuple[str, str]] = {vid: (label, SOURCE_SAVED) for vid, label in saved.items()}
    inferred: dict[str, tuple[str, str]] = {}
    conflicts: set[str] = set()
    for ids, label, source in (
        (shorts_pass or [], "rv", SOURCE_DISCARDED_IN_SHORTS),
        (rv_pass or [], "short", SOURCE_DISCARDED_IN_RV),
    ):
        for vid in ids:
            if vid in saved:
                continue  # salvo numa das passadas: o rótulo salvo vale
            previous = inferred.get(vid)
            if previous is not None and previous[0] != label:
                conflicts.add(vid)
                continue
            inferred[vid] = (label, source)
    for vid in conflicts:
        inferred.pop(vid, None)
    labels.update(inferred)
    return labels, len(conflicts)


def build_classification_cache(config: Config) -> dict:
    """Monta `state/classification_cache.jsonl` da coleta de `config` a partir das
    fontes da v1. Devolve os metadados gravados em `classification_cache.meta.json`."""
    reuse = config.reuse
    if not reuse.enabled:
        raise ReuseError("Nenhuma fonte da v1 configurada em 'reuse'.")
    if reuse.v1_processed_lists and reuse.v1_videos_parquet is None:
        raise ReuseError(
            "As listas processed_videos.txt exigem 'reuse.v1_videos_parquet': sem o parquet não dá para "
            "separar os vídeos salvos dos descartados."
        )

    sources = []
    parquet_path = reuse.v1_videos_parquet
    if parquet_path is None or not parquet_path.is_file():
        raise ReuseError(f"Parquet da v1 não encontrado: {parquet_path}")
    df = pd.read_parquet(parquet_path, columns=["video_id", "collection_format"])
    unknown_formats = sorted(set(df["collection_format"]) - set(_V1_LABELS))
    if unknown_formats:
        raise ReuseError(f"collection_format inesperado no parquet da v1: {unknown_formats}")
    saved = {vid: _V1_LABELS[fmt] for vid, fmt in zip(df["video_id"], df["collection_format"])}
    sources.append({"kind": "v1_videos_parquet", "path": str(parquet_path), "sha256": _sha256(parquet_path),
                    "videos": len(saved)})

    passes: dict[str, list[str]] = {}
    for name, path in reuse.v1_processed_lists.items():
        if not path.is_file():
            raise ReuseError(f"Lista da v1 não encontrada ({name}): {path}")
        passes[name] = _read_ids(path)
        sources.append({"kind": f"v1_processed_{name}", "path": str(path), "sha256": _sha256(path),
                        "videos": len(passes[name])})

    labels, conflicts = merge_v1_labels(saved, passes.get("shorts"), passes.get("rv"))
    entries = [{"video_id": vid, "format": label, "source": source} for vid, (label, source) in labels.items()]
    by_format = Counter(label for label, _ in labels.values())
    by_source = Counter(source for _, source in labels.values())
    meta = {
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "sources": sources,
        "entries": len(entries),
        "by_format": dict(by_format),
        "by_source": dict(by_source),
        "conflicts_dropped": conflicts,
    }
    state.write_classification_cache(config.data_dir, entries, meta)
    logger.info(
        "Cache de classificação da v1: %s vídeos (short=%s, rv=%s) | origem: %s | conflitos descartados: %s",
        len(entries),
        by_format.get("short", 0),
        by_format.get("rv", 0),
        ", ".join(f"{k}={v}" for k, v in by_source.items()),
        conflicts,
    )
    if not passes:
        logger.info(
            "Sem as listas processed_videos.txt da v1, o cache cobre só os vídeos salvos. Os descartados por "
            "formato errado na v1 serão reclassificados por GET se a v2 os encontrar."
        )
    return meta
