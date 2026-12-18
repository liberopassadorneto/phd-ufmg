"""Config da análise temporal (YAML -> TemporalConfig).

Todos os caminhos de entrada e saída vêm daqui. Chaves desconhecidas abortam a
execução, para que um erro de digitação não passe despercebido.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ytcollector.config import ConfigError


@dataclass(frozen=True)
class FuzzyConfig:
    # Termos (e variantes) com menos letras que isso não usam fuzzy.
    min_term_len: int = 6
    # Distância máxima para termos com menos de long_term_len letras.
    max_distance_short: int = 1
    # Termos com pelo menos tantas letras usam max_distance_long.
    long_term_len: int = 10
    max_distance_long: int = 2
    # Queries sem fuzzy (termo parecido demais com palavras comuns).
    exclude_queries: tuple[str, ...] = ()

    def max_distance(self, term: str) -> int:
        """Distância máxima aceita para `term` (0 = sem fuzzy)."""
        if len(term) < self.min_term_len:
            return 0
        return self.max_distance_long if len(term) >= self.long_term_len else self.max_distance_short

    def excludes(self, query: str) -> bool:
        return query.casefold() in {q.casefold() for q in self.exclude_queries}


@dataclass(frozen=True)
class ContextFilterConfig:
    ignore_urls: bool = True
    fuzzy: FuzzyConfig = field(default_factory=FuzzyConfig)
    # query (como na config da coleta) -> variantes de grafia
    variants: dict[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class TemporalConfig:
    collection_config: Path
    videos_path: Path
    channels_path: Path
    windows_path: Path
    language_prefilter_path: Path
    output_dir: Path
    context_filter: ContextFilterConfig = field(default_factory=ContextFilterConfig)

    def to_dict(self) -> dict[str, Any]:
        cf = self.context_filter
        return {
            "collection_config": str(self.collection_config),
            "videos_path": str(self.videos_path),
            "channels_path": str(self.channels_path),
            "windows_path": str(self.windows_path),
            "language_prefilter_path": str(self.language_prefilter_path),
            "output_dir": str(self.output_dir),
            "context_filter": {
                "ignore_urls": cf.ignore_urls,
                "fuzzy": {
                    "min_term_len": cf.fuzzy.min_term_len,
                    "max_distance_short": cf.fuzzy.max_distance_short,
                    "long_term_len": cf.fuzzy.long_term_len,
                    "max_distance_long": cf.fuzzy.max_distance_long,
                    "exclude_queries": list(cf.fuzzy.exclude_queries),
                },
                "variants": {q: list(v) for q, v in cf.variants.items()},
            },
        }


_PATH_KEYS = (
    "collection_config",
    "videos_path",
    "channels_path",
    "windows_path",
    "language_prefilter_path",
    "output_dir",
)
_TOP_LEVEL_KEYS = set(_PATH_KEYS) | {"context_filter"}
_CONTEXT_KEYS = {"ignore_urls", "fuzzy", "variants"}
_FUZZY_KEYS = {"min_term_len", "max_distance_short", "long_term_len", "max_distance_long", "exclude_queries"}


def _check_keys(raw: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ConfigError(f"Chave(s) desconhecida(s) em {where}: {unknown}. Aceitas: {sorted(allowed)}")


def _mapping(value: Any, where: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ConfigError(f"{where} deve ser um mapeamento YAML")
    return value


def _path(raw: dict[str, Any], name: str) -> Path:
    value = raw.get(name)
    if not isinstance(value, str) or not value:
        raise ConfigError(f"Campo {name!r} é obrigatório e deve ser um caminho (string não vazia)")
    return Path(value)


def _int(raw: dict[str, Any], name: str, default: int, *, minimum: int) -> int:
    value = raw.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ConfigError(f"Campo {name!r} deve ser um inteiro >= {minimum}, recebido: {value!r}")
    return value


def _parse_fuzzy(raw: Any) -> FuzzyConfig:
    raw = _mapping(raw, "'context_filter.fuzzy'")
    _check_keys(raw, _FUZZY_KEYS, "'context_filter.fuzzy'")
    default = FuzzyConfig()
    exclude = raw.get("exclude_queries", [])
    if exclude is None:
        exclude = []
    if not isinstance(exclude, list) or not all(isinstance(q, str) and q for q in exclude):
        raise ConfigError("Campo 'context_filter.fuzzy.exclude_queries' deve ser uma lista de strings")
    return FuzzyConfig(
        min_term_len=_int(raw, "min_term_len", default.min_term_len, minimum=1),
        max_distance_short=_int(raw, "max_distance_short", default.max_distance_short, minimum=0),
        long_term_len=_int(raw, "long_term_len", default.long_term_len, minimum=1),
        max_distance_long=_int(raw, "max_distance_long", default.max_distance_long, minimum=0),
        exclude_queries=tuple(exclude),
    )


def _parse_variants(raw: Any) -> dict[str, tuple[str, ...]]:
    raw = _mapping(raw, "'context_filter.variants'")
    variants: dict[str, tuple[str, ...]] = {}
    for query, items in raw.items():
        if items is None:
            items = []
        if not isinstance(items, list) or not all(isinstance(v, str) and v.strip() for v in items):
            raise ConfigError(f"'context_filter.variants.{query}' deve ser uma lista de strings não vazias")
        variants[str(query)] = tuple(items)
    return variants


def _parse_context_filter(raw: Any) -> ContextFilterConfig:
    raw = _mapping(raw, "'context_filter'")
    _check_keys(raw, _CONTEXT_KEYS, "'context_filter'")
    ignore_urls = raw.get("ignore_urls", True)
    if not isinstance(ignore_urls, bool):
        raise ConfigError(f"Campo 'context_filter.ignore_urls' deve ser true/false, recebido: {ignore_urls!r}")
    return ContextFilterConfig(
        ignore_urls=ignore_urls,
        fuzzy=_parse_fuzzy(raw.get("fuzzy")),
        variants=_parse_variants(raw.get("variants")),
    )


def parse_temporal_config(raw: dict[str, Any]) -> TemporalConfig:
    _check_keys(raw, _TOP_LEVEL_KEYS, "config")
    return TemporalConfig(
        **{name: _path(raw, name) for name in _PATH_KEYS},
        context_filter=_parse_context_filter(raw.get("context_filter")),
    )


def check_queries(config: TemporalConfig, queries: list[str]) -> None:
    """Aborta se `variants` ou `fuzzy.exclude_queries` citam uma query que não
    está na coleta (sem diferenciar maiúsculas, como na config da coleta)."""
    known = {q.casefold() for q in queries}
    cf = config.context_filter
    for where, names in (("variants", cf.variants), ("fuzzy.exclude_queries", cf.fuzzy.exclude_queries)):
        unknown = sorted(q for q in names if q.casefold() not in known)
        if unknown:
            raise ConfigError(f"'context_filter.{where}' cita query(s) fora da coleta: {unknown}. Queries: {queries}")


def load_temporal_config(path: str | Path) -> TemporalConfig:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"Não foi possível ler o arquivo de config {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML inválido em {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"A raiz de {path} deve ser um mapeamento YAML")
    return parse_temporal_config(raw)
