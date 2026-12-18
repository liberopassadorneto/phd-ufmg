"""Config da pré-filtragem de idioma (YAML -> PrefilterConfig).

Os parâmetros da regra de decisão (`limiar_pt`, `min_chars`) e os padrões de
boilerplate vivem só aqui e no YAML, nunca espalhados pelo código. Chaves
desconhecidas no YAML abortam a execução, para que um erro de digitação (ex.:
`limiar: 0.3`) não passe despercebido com o valor padrão.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ytcollector.config import ConfigError
from ytcollector.lang_prefilter.cleaning import DEFAULT_BOILERPLATE_PATTERNS

# PROVISÓRIO. Valor baixo e conservador: só descarta quando o fastText dá menos
# de 5% de chance ao português. O valor definitivo será calibrado em um conjunto
# de desenvolvimento rotulado manualmente.
DEFAULT_LIMIAR_PT = 0.05

# Abaixo disso (em caracteres do texto limpo) a predição do fastText não é
# confiável e o vídeo é mantido. Valor inicial, também ajustável na calibração.
DEFAULT_MIN_CHARS = 20

DEFAULT_BATCH_SIZE = 5_000
DEFAULT_SAMPLE_SIZE_PER_STRATUM = 100
DEFAULT_SAMPLE_SEED = 2026

# Tudo o que a pré-filtragem grava fica em `output_dir`, separado dos arquivos
# da coleta (derived/, runs/), sempre com estes nomes.
DEFAULT_OUTPUT_DIR = Path("prefilter/output")
OUTPUT_FILE_NAME = "language_prefilter.parquet"
KEPT_IDS_FILE_NAME = "kept_video_ids.parquet"
MANIFEST_FILE_NAME = "manifest.json"
SAMPLE_FILE_NAME = "sample.csv"

# Colunas da saída que podem servir de estrato da amostra.
SAMPLE_STRATA_COLUMNS = (
    "decision",
    "format",
    "top1_lang",
    "keep_by_metadata",
    "keep_by_fasttext",
    "keep_by_short_text",
)


@dataclass(frozen=True)
class SampleConfig:
    size_per_stratum: int = DEFAULT_SAMPLE_SIZE_PER_STRATUM
    seed: int = DEFAULT_SAMPLE_SEED
    strata: tuple[str, ...] = ("decision",)


@dataclass(frozen=True)
class PrefilterConfig:
    input_path: Path = Path("derived/videos.parquet")
    output_dir: Path = DEFAULT_OUTPUT_DIR
    model_path: Path = Path("models/lid.176.bin")
    limiar_pt: float = DEFAULT_LIMIAR_PT
    min_chars: int = DEFAULT_MIN_CHARS
    batch_size: int = DEFAULT_BATCH_SIZE
    boilerplate_patterns: tuple[str, ...] = DEFAULT_BOILERPLATE_PATTERNS
    sample: SampleConfig = field(default_factory=SampleConfig)

    @property
    def output_path(self) -> Path:
        """Parquet com todos os vídeos, mantidos e descartados."""
        return self.output_dir / OUTPUT_FILE_NAME

    @property
    def kept_ids_path(self) -> Path:
        """Parquet só com a coluna `video_id` dos vídeos mantidos (`keep`)."""
        return self.output_dir / KEPT_IDS_FILE_NAME

    @property
    def manifest_path(self) -> Path:
        return self.output_dir / MANIFEST_FILE_NAME

    @property
    def sample_path(self) -> Path:
        return self.output_dir / SAMPLE_FILE_NAME

    def decision_params(self) -> dict[str, Any]:
        """Tudo da config que pode mudar o resultado de um vídeo."""
        return {
            "limiar_pt": self.limiar_pt,
            "min_chars": self.min_chars,
            "boilerplate_patterns": list(self.boilerplate_patterns),
        }

    def config_hash(self) -> str:
        """SHA-256 da forma canônica (JSON ordenado) de `decision_params`."""
        canonical = json.dumps(self.decision_params(), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_path": str(self.input_path),
            "output_dir": str(self.output_dir),
            "model_path": str(self.model_path),
            "limiar_pt": self.limiar_pt,
            "min_chars": self.min_chars,
            "batch_size": self.batch_size,
            "boilerplate_patterns": list(self.boilerplate_patterns),
            "sample": {
                "size_per_stratum": self.sample.size_per_stratum,
                "seed": self.sample.seed,
                "strata": list(self.sample.strata),
            },
        }


_TOP_LEVEL_KEYS = {
    "input_path",
    "output_dir",
    "model_path",
    "limiar_pt",
    "min_chars",
    "batch_size",
    "boilerplate_patterns",
    "sample",
}
_SAMPLE_KEYS = {"size_per_stratum", "seed", "strata"}


def _check_keys(raw: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ConfigError(f"Chave(s) desconhecida(s) em {where}: {unknown}. Aceitas: {sorted(allowed)}")


def _path(raw: dict[str, Any], name: str, default: Path) -> Path:
    value = raw.get(name, default)
    if not isinstance(value, (str, Path)) or not str(value):
        raise ConfigError(f"Campo {name!r} deve ser um caminho (string não vazia)")
    return Path(value)


def _int(raw: dict[str, Any], name: str, default: int, *, minimum: int) -> int:
    value = raw.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ConfigError(f"Campo {name!r} deve ser um inteiro >= {minimum}, recebido: {value!r}")
    return value


def _parse_sample(raw: Any) -> SampleConfig:
    if raw is None:
        return SampleConfig()
    if not isinstance(raw, dict):
        raise ConfigError("Campo 'sample' deve ser um mapeamento YAML")
    _check_keys(raw, _SAMPLE_KEYS, "'sample'")
    default = SampleConfig()
    strata = raw.get("strata", list(default.strata))
    if not isinstance(strata, list) or not all(isinstance(s, str) for s in strata):
        raise ConfigError("Campo 'sample.strata' deve ser uma lista de strings")
    invalid = sorted(set(strata) - set(SAMPLE_STRATA_COLUMNS))
    if invalid:
        raise ConfigError(f"Estrato(s) inválido(s) em 'sample.strata': {invalid}. Use {list(SAMPLE_STRATA_COLUMNS)}")
    return SampleConfig(
        size_per_stratum=_int(raw, "size_per_stratum", default.size_per_stratum, minimum=0),
        seed=_int(raw, "seed", default.seed, minimum=0),
        strata=tuple(strata),
    )


def parse_prefilter_config(raw: dict[str, Any]) -> PrefilterConfig:
    _check_keys(raw, _TOP_LEVEL_KEYS, "config")
    default = PrefilterConfig()

    limiar_pt = raw.get("limiar_pt", default.limiar_pt)
    if isinstance(limiar_pt, bool) or not isinstance(limiar_pt, (int, float)) or not 0.0 <= limiar_pt <= 1.0:
        raise ConfigError(f"Campo 'limiar_pt' deve ser um número entre 0 e 1, recebido: {limiar_pt!r}")

    patterns = raw.get("boilerplate_patterns", list(default.boilerplate_patterns))
    if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
        raise ConfigError("Campo 'boilerplate_patterns' deve ser uma lista de strings (regex)")
    for pattern in patterns:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ConfigError(f"Regex inválida em 'boilerplate_patterns': {pattern!r}: {exc}") from exc

    return PrefilterConfig(
        input_path=_path(raw, "input_path", default.input_path),
        output_dir=_path(raw, "output_dir", default.output_dir),
        model_path=_path(raw, "model_path", default.model_path),
        limiar_pt=float(limiar_pt),
        min_chars=_int(raw, "min_chars", default.min_chars, minimum=0),
        batch_size=_int(raw, "batch_size", default.batch_size, minimum=1),
        boilerplate_patterns=tuple(patterns),
        sample=_parse_sample(raw.get("sample")),
    )


def load_prefilter_config(path: str | Path) -> PrefilterConfig:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"Não foi possível ler o arquivo de config {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML inválido em {path}: {exc}") from exc
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError(f"A raiz de {path} deve ser um mapeamento YAML")
    return parse_prefilter_config(raw)
