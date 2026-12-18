"""Carga e validação da configuração de coleta (YAML -> Config).

Formato da coleta v2: cada query é um par `[termo, data de início]`, e a coleta é
sempre mensal (ver docs/plano-coleta-v2.md). Chaves desconhecidas ou da v1 abortam
com erro, para nenhuma coleta rodar com um valor implícito.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, NamedTuple

import yaml

# Chaves aceitas no YAML, todas documentadas em configs/exemplo.yaml.
_KNOWN_KEYS = frozenset(
    {
        "comments_collection_mode",
        "collection_id",
        "region_code",
        "relevance_language",
        "end_date",
        "order",
        "queries",
        "monthly_truncation",
        "reuse",
        "try_again_timeout",
        "data_dir",
        "youtube_api_keys_env",
    }
)

# Chaves da v1 que não existem mais, com o motivo mostrado no erro.
_LEGACY_KEYS = {
    "start_date": "cada query tem a sua data de início: use pares [termo, data] em 'queries'",
    "interval_type": "a coleta é sempre mensal; remova a chave",
    "key_words": "a coleta não filtra por título; remova a chave",
    "collection_format": "Shorts e RV são coletados juntos e classificados por vídeo; remova a chave",
    "quota_sleep_hours": "a espera de quota segue a virada diária do Pacífico; remova a chave",
    "annual_probe": "não há sondagem anual; remova a chave",
}

_COLLECTION_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
DEFAULT_MAX_PAGES_COMPLETE = 8
V1_FORMATS = ("shorts", "rv")


class ConfigError(Exception):
    """Configuração ausente, malformada ou com valores inválidos."""


class Query(NamedTuple):
    """Uma query da coleta: o termo buscado e a data a partir da qual é buscado."""

    term: str
    start_date: date


@dataclass(frozen=True)
class ReuseConfig:
    """Fontes da coleta v1 usadas só como cache de classificação Short/RV."""

    v1_videos_parquet: Path | None = None
    # "shorts"/"rv" -> processed_videos.txt da passada correspondente da v1.
    v1_processed_lists: dict[str, Path] = field(default_factory=dict)

    @property
    def enabled(self) -> bool:
        return self.v1_videos_parquet is not None or bool(self.v1_processed_lists)


@dataclass(frozen=True)
class Config:
    comments_collection_mode: bool
    collection_id: str
    region_code: str
    relevance_language: str
    end_date: date
    order: str
    queries: tuple[Query, ...]
    max_pages_complete: int = DEFAULT_MAX_PAGES_COMPLETE
    reuse: ReuseConfig = field(default_factory=ReuseConfig)
    try_again_timeout: float = 60
    data_dir: Path = field(default=Path("."))
    youtube_api_keys_env: str = "YOUTUBE_API_KEYS"

    @property
    def first_start_date(self) -> date:
        return min(q.start_date for q in self.queries)

    def collection_hash(self) -> str:
        """SHA-256 da config resolvida que define a amostra, usado na trava da coleta.

        Fica de fora o modo de execução (`comments_collection_mode`), para que coletar
        os comentários de uma coleta não conte como mudança de config. Comentários e
        formatação do YAML também não mudam o hash."""
        resolved = {k: v for k, v in self.to_dict().items() if k != "comments_collection_mode"}
        return hashlib.sha256(json.dumps(resolved, sort_keys=True).encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        """Config resolvida em tipos JSON (para o manifest)."""
        return {
            "comments_collection_mode": self.comments_collection_mode,
            "collection_id": self.collection_id,
            "region_code": self.region_code,
            "relevance_language": self.relevance_language,
            "end_date": self.end_date.isoformat(),
            "order": self.order,
            "queries": [[q.term, q.start_date.isoformat()] for q in self.queries],
            "monthly_truncation": {"max_pages_complete": self.max_pages_complete},
            "reuse": {
                "v1_videos_parquet": str(self.reuse.v1_videos_parquet) if self.reuse.v1_videos_parquet else None,
                "v1_processed_lists": {k: str(v) for k, v in self.reuse.v1_processed_lists.items()},
            },
            "try_again_timeout": self.try_again_timeout,
            "data_dir": str(self.data_dir),
            "youtube_api_keys_env": self.youtube_api_keys_env,
        }


def config_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _require(raw: dict[str, Any], name: str) -> Any:
    if name not in raw or raw[name] is None:
        raise ConfigError(f"Campo obrigatório ausente na config: {name!r}")
    return raw[name]


def _to_date(value: Any, where: str) -> date:
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ConfigError(f"{where} deve ser uma data ISO (\"AAAA-MM-DD\"), recebido: {value!r}")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ConfigError(f"{where} não é uma data ISO válida: {value!r}") from exc


def _non_empty_str(raw: dict[str, Any], name: str, default: str | None = None) -> str:
    value = raw.get(name, default) if default is not None else _require(raw, name)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Campo {name!r} deve ser uma string não vazia")
    return value.strip()


def _parse_queries(raw: dict[str, Any], end_date: date) -> tuple[Query, ...]:
    items = _require(raw, "queries")
    if not isinstance(items, list) or not items:
        raise ConfigError("Campo 'queries' deve ser uma lista não vazia de pares [termo, data de início]")
    queries: list[Query] = []
    seen: dict[str, int] = {}
    for index, item in enumerate(items, 1):
        where = f"queries[{index}]"
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ConfigError(
                f"{where} deve ser um par [termo, data de início], ex.: [\"Ozempic\", \"2017-08-01\"]; "
                f"recebido: {item!r}"
            )
        term, start = item
        if not isinstance(term, str) or not term.strip():
            raise ConfigError(f"{where}: o termo deve ser uma string não vazia, recebido: {term!r}")
        term = term.strip()
        start_date = _to_date(start, f"{where}: a data de início")
        if start_date >= end_date:
            raise ConfigError(
                f"{where}: a data de início de {term!r} ({start_date}) deve ser anterior ao end_date ({end_date})"
            )
        key = term.casefold()
        if key in seen:
            raise ConfigError(f"{where}: o termo {term!r} repete queries[{seen[key]}]")
        seen[key] = index
        queries.append(Query(term, start_date))
    return tuple(queries)


def _parse_max_pages(raw: dict[str, Any]) -> int:
    block = raw.get("monthly_truncation", {}) or {}
    if not isinstance(block, dict) or set(block) - {"max_pages_complete"}:
        raise ConfigError("Campo 'monthly_truncation' aceita só a chave 'max_pages_complete'")
    value = block.get("max_pages_complete", DEFAULT_MAX_PAGES_COMPLETE)
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ConfigError("Campo 'monthly_truncation.max_pages_complete' deve ser um inteiro >= 1")
    return value


def _parse_reuse(raw: dict[str, Any]) -> ReuseConfig:
    block = raw.get("reuse", {}) or {}
    if not isinstance(block, dict):
        raise ConfigError("Campo 'reuse' deve ser um mapeamento")
    unknown = set(block) - {"v1_videos_parquet", "v1_processed_lists"}
    if unknown:
        raise ConfigError(f"Chaves desconhecidas em 'reuse': {sorted(unknown)}")
    parquet = block.get("v1_videos_parquet")
    if parquet is not None and (not isinstance(parquet, str) or not parquet):
        raise ConfigError("Campo 'reuse.v1_videos_parquet' deve ser um caminho")
    lists = block.get("v1_processed_lists", {}) or {}
    if not isinstance(lists, dict) or set(lists) - set(V1_FORMATS):
        raise ConfigError(f"Campo 'reuse.v1_processed_lists' aceita só as chaves {list(V1_FORMATS)}")
    for name, path in lists.items():
        if not isinstance(path, str) or not path:
            raise ConfigError(f"Campo 'reuse.v1_processed_lists.{name}' deve ser um caminho")
    return ReuseConfig(
        v1_videos_parquet=Path(parquet) if parquet else None,
        v1_processed_lists={name: Path(path) for name, path in lists.items()},
    )


def load_config(path: str | Path) -> Config:
    path = Path(path)
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Não foi possível ler o arquivo de config {path}: {exc}") from exc

    try:
        raw = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML inválido em {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError(f"A raiz de {path} deve ser um mapeamento YAML")

    legacy = [name for name in raw if name in _LEGACY_KEYS]
    if legacy:
        details = "; ".join(f"{name!r}: {_LEGACY_KEYS[name]}" for name in legacy)
        raise ConfigError(f"Chaves da coleta v1 não são mais aceitas em {path}: {details}")
    unknown = sorted(set(raw) - _KNOWN_KEYS)
    if unknown:
        raise ConfigError(f"Chaves desconhecidas em {path}: {unknown}. Aceitas: {sorted(_KNOWN_KEYS)}")

    comments_collection_mode = raw.get("comments_collection_mode", False)
    if not isinstance(comments_collection_mode, bool):
        raise ConfigError("Campo 'comments_collection_mode' deve ser bool (true/false)")

    collection_id = _non_empty_str(raw, "collection_id")
    if not _COLLECTION_ID_RE.match(collection_id):
        raise ConfigError("Campo 'collection_id' aceita só letras, números, '_', '-' e '.'")

    end_date = _to_date(_require(raw, "end_date"), "Campo 'end_date'")
    queries = _parse_queries(raw, end_date)

    try_again_timeout = raw.get("try_again_timeout", 60)
    if not isinstance(try_again_timeout, (int, float)) or isinstance(try_again_timeout, bool) or try_again_timeout <= 0:
        raise ConfigError("Campo 'try_again_timeout' deve ser um número positivo")

    return Config(
        comments_collection_mode=comments_collection_mode,
        collection_id=collection_id,
        region_code=_non_empty_str(raw, "region_code"),
        relevance_language=_non_empty_str(raw, "relevance_language"),
        end_date=end_date,
        order=_non_empty_str(raw, "order", default="relevance"),
        queries=queries,
        max_pages_complete=_parse_max_pages(raw),
        reuse=_parse_reuse(raw),
        try_again_timeout=try_again_timeout,
        data_dir=Path(raw.get("data_dir", ".")),
        youtube_api_keys_env=_non_empty_str(raw, "youtube_api_keys_env", default="YOUTUBE_API_KEYS"),
    )
