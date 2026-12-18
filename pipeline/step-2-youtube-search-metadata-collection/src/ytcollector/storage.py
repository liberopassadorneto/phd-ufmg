"""Armazenamento raw, append-only, imutável: uma linha JSONL por resposta.

Nada de seleção ou achatamento de campos aqui (isso vive só em
`ytcollector.dataset`). Cada linha grava a resposta crua da API, ou um registro
de classificação, com timestamp de coleta e metadados de origem (query, janela,
busca), particionada por tipo e dia de coleta: `raw/<kind>/dt=<AAAA-MM-DD>.jsonl`.

Tipos:
- `search`: uma página de `search.list`;
- `video`: um lote de `videos.list` (até 50 vídeos);
- `channel`: um lote de `channels.list` (até 50 canais);
- `classification`: o rótulo Short/RV de um vídeo e como foi obtido;
- `commentThread`: uma página de `commentThreads.list` ou `comments.list`.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Literal

Kind = Literal["search", "video", "channel", "classification", "commentThread"]


def _raw_dir(data_dir: Path, kind: Kind) -> Path:
    return Path(data_dir) / "raw" / kind


def append_raw(
    data_dir: Path,
    kind: Kind,
    endpoint: str,
    response: dict,
    *,
    collected_at: datetime | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    """Grava `response` em JSONL append-only. Nunca sobrescreve nem descarta."""
    ts = collected_at or datetime.now(timezone.utc)
    directory = _raw_dir(data_dir, kind)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"dt={ts.date().isoformat()}.jsonl"

    envelope = {"collected_at": ts.isoformat(), "kind": kind, "endpoint": endpoint, **(meta or {}), "response": response}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(envelope, ensure_ascii=False) + "\n")


def iter_raw(data_dir: Path, kind: Kind) -> Iterator[dict]:
    """Relê todos os envelopes gravados para `kind`, em ordem cronológica de
    arquivo (por `dt=`). Uma linha cortada por uma interrupção é ignorada."""
    directory = _raw_dir(data_dir, kind)
    if not directory.is_dir():
        return
    for path in sorted(directory.glob("dt=*.jsonl")):
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue
