"""Pipeline da pré-filtragem de idioma.

Lê `derived/videos.parquet` (gerado por scripts/build_dataset.py, já com um
registro por vídeo) em lotes, limpa título + descrição, roda o fastText, aplica
a regra de decisão e grava UM Parquet com todos os vídeos, mantidos e
descartados, e outro só com os `video_id` dos mantidos. Depois grava uma
amostra determinística para auditoria manual e um manifest JSON com a config,
as versões e o resumo das contagens. Todos os arquivos ficam em `output_dir`
(padrão `prefilter/output/`), separados dos arquivos da coleta.

A saída é escrita num arquivo temporário e só substitui a anterior no fim, então
uma execução interrompida nunca deixa um Parquet pela metade.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import subprocess
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any, Sequence

import pyarrow as pa
import pyarrow.parquet as pq

from ytcollector.config import ConfigError
from ytcollector.lang_prefilter import MODULE_VERSION
from ytcollector.lang_prefilter.cleaning import clean_text, compile_boilerplate_patterns
from ytcollector.lang_prefilter.config import PrefilterConfig, load_prefilter_config
from ytcollector.lang_prefilter.decision import DISCARD, KEEP, decide
from ytcollector.lang_prefilter.lid import (
    FastTextLanguageIdentifier,
    LanguageIdentifier,
)
from ytcollector.lang_prefilter.sampling import deterministic_sample
from ytcollector.logging_setup import setup_logging
from ytcollector.progress import format_duration

logger = logging.getLogger("ytcollector.lang_prefilter")

_REPO_ROOT = Path(__file__).resolve().parents[3]

REQUIRED_INPUT_COLUMNS = ("video_id", "title", "description", "default_language", "default_audio_language")
# `format` (coleta v2: short/rv/unknown) ou `collection_format` (coleta v1: shorts/rv).
OPTIONAL_INPUT_COLUMNS = ("format", "collection_format")
# Campos de idioma dos metadados, cujas distribuições vão para o manifest.
LANGUAGE_FIELDS = ("default_audio_language", "default_language")
MISSING_LANGUAGE = "(ausente)"

OUTPUT_SCHEMA = pa.schema(
    [
        ("video_id", pa.string()),
        ("format", pa.string()),
        ("title", pa.string()),
        ("cleaned_text", pa.string()),
        ("cleaned_len", pa.int32()),
        ("default_language", pa.string()),
        ("default_audio_language", pa.string()),
        ("p_pt", pa.float64()),
        ("top1_lang", pa.string()),
        ("top1_prob", pa.float64()),
        ("top3", pa.list_(pa.struct([("lang", pa.string()), ("prob", pa.float64())]))),
        ("keep_by_metadata", pa.bool_()),
        ("keep_by_fasttext", pa.bool_()),
        ("keep_by_short_text", pa.bool_()),
        ("decision", pa.string()),
        ("config_hash", pa.string()),
        ("model_sha256", pa.string()),
        ("module_version", pa.string()),
    ]
)

# Arquivo só com os IDs dos vídeos mantidos. A proveniência vai nos metadados
# do Parquet, não em colunas, para que a única coluna seja `video_id`.
KEPT_IDS_SCHEMA = pa.schema([("video_id", pa.string())])

_PROVENANCE_COLUMNS = ("config_hash", "model_sha256", "module_version")
_CONDITION_NAMES = ("A", "B", "C")


class PrefilterInputError(ValueError):
    """Entrada ausente ou fora do formato esperado."""


# --------------------------------------------------------------------------- #
# Um vídeo
# --------------------------------------------------------------------------- #


def process_video(
    record: dict[str, Any],
    *,
    identifier: LanguageIdentifier,
    boilerplate_patterns: Sequence[Any],
    config: PrefilterConfig,
    provenance: dict[str, str],
) -> dict[str, Any]:
    """Limpa, prediz e decide um vídeo. Devolve a linha da saída."""
    cleaned = clean_text(record.get("title"), record.get("description"), boilerplate_patterns)
    prediction = identifier.predict(cleaned) if cleaned else None
    decision = decide(
        default_language=record.get("default_language"),
        default_audio_language=record.get("default_audio_language"),
        p_pt=prediction.p_pt if prediction else None,
        cleaned_len=len(cleaned),
        limiar_pt=config.limiar_pt,
        min_chars=config.min_chars,
    )
    return {
        "video_id": record["video_id"],
        "format": record.get("format") or record.get("collection_format"),
        "title": record.get("title"),
        "cleaned_text": cleaned,
        "cleaned_len": len(cleaned),
        "default_language": record.get("default_language"),
        "default_audio_language": record.get("default_audio_language"),
        "p_pt": prediction.p_pt if prediction else None,
        "top1_lang": prediction.top1_lang if prediction else None,
        "top1_prob": prediction.top1_prob if prediction else None,
        "top3": [{"lang": lang, "prob": prob} for lang, prob in prediction.top3] if prediction else None,
        "keep_by_metadata": decision.keep_by_metadata,
        "keep_by_fasttext": decision.keep_by_fasttext,
        "keep_by_short_text": decision.keep_by_short_text,
        "decision": decision.label,
        **provenance,
    }


# --------------------------------------------------------------------------- #
# Resumo
# --------------------------------------------------------------------------- #


def _combination_label(flags: tuple[bool, bool, bool]) -> str:
    names = [name for name, flag in zip(_CONDITION_NAMES, flags, strict=True) if flag]
    return "+".join(names) if names else "nenhuma (descartado)"


def _pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "-"


@dataclass
class PrefilterSummary:
    total: int = 0
    # (A, B, C) -> nº de vídeos
    combinations: Counter[tuple[bool, bool, bool]] = field(default_factory=Counter)
    discarded_top1_lang: Counter[str] = field(default_factory=Counter)
    # (format, decision) -> nº de vídeos
    by_format: Counter[tuple[str, str]] = field(default_factory=Counter)
    # campo de idioma -> recorte ("total", "decision:keep", "format:short"...) -> código -> nº
    languages: dict[str, dict[str, Counter[str]]] = field(
        default_factory=lambda: {name: {} for name in LANGUAGE_FIELDS}
    )

    def add(self, row: dict[str, Any]) -> None:
        self.total += 1
        flags = (row["keep_by_metadata"], row["keep_by_fasttext"], row["keep_by_short_text"])
        self.combinations[flags] += 1
        if row["decision"] == DISCARD:
            self.discarded_top1_lang[row["top1_lang"] or "(sem predição)"] += 1
        fmt = row.get("format") or "(ausente)"
        self.by_format[(fmt, row["decision"])] += 1
        for name in LANGUAGE_FIELDS:
            code = row.get(name) or MISSING_LANGUAGE
            for cut in ("total", f"decision:{row['decision']}", f"format:{fmt}"):
                self.languages[name].setdefault(cut, Counter())[code] += 1

    def language_metadata(self) -> dict[str, Any]:
        """Distribuição de cada campo de idioma no total, por decisão e por formato,
        do código mais frequente ao menos; vídeos sem o campo contam como "(ausente)"."""

        def ordered(counter: Counter[str]) -> dict[str, int]:
            return dict(counter.most_common())

        out: dict[str, Any] = {}
        for name, cuts in self.languages.items():
            out[name] = {
                "total": ordered(cuts.get("total", Counter())),
                "by_decision": {
                    cut.split(":", 1)[1]: ordered(c) for cut, c in sorted(cuts.items()) if cut.startswith("decision:")
                },
                "by_format": {
                    cut.split(":", 1)[1]: ordered(c) for cut, c in sorted(cuts.items()) if cut.startswith("format:")
                },
            }
        return out

    @property
    def discarded(self) -> int:
        return self.combinations[(False, False, False)]

    @property
    def kept(self) -> int:
        return self.total - self.discarded

    def kept_by(self, index: int) -> int:
        return sum(n for flags, n in self.combinations.items() if flags[index])

    def to_dict(self) -> dict[str, Any]:
        formats = sorted({fmt for fmt, _ in self.by_format})
        return {
            "total": self.total,
            "kept": self.kept,
            "discarded": self.discarded,
            "kept_by_condition": {
                "A_metadata": self.kept_by(0),
                "B_fasttext": self.kept_by(1),
                "C_short_text": self.kept_by(2),
            },
            "condition_combinations": {
                _combination_label(flags): n
                for flags, n in sorted(self.combinations.items(), key=lambda item: item[0], reverse=True)
            },
            "discarded_top1_lang": dict(self.discarded_top1_lang.most_common()),
            "by_format": {
                fmt: {KEEP: self.by_format[(fmt, KEEP)], DISCARD: self.by_format[(fmt, DISCARD)]} for fmt in formats
            },
            "language_metadata": self.language_metadata(),
        }

    def log(self) -> None:
        total = self.total
        logger.info("===== Resumo da pré-filtragem de idioma =====")
        logger.info(
            "Total: %s | mantidos: %s (%s) | descartados: %s (%s)",
            total,
            self.kept,
            _pct(self.kept, total),
            self.discarded,
            _pct(self.discarded, total),
        )
        logger.info(
            "Mantidos por condição (não exclusivas): A metadado=%s | B fastText=%s | C texto curto/vazio=%s",
            self.kept_by(0),
            self.kept_by(1),
            self.kept_by(2),
        )
        combos = " | ".join(
            f"{_combination_label(flags)}={n}"
            for flags, n in sorted(self.combinations.items(), key=lambda item: item[0], reverse=True)
            if any(flags)
        )
        logger.info("Mantidos por combinação de condições (exclusivas): %s", combos or "-")
        top1 = ", ".join(
            f"{lang}={n} ({_pct(n, self.discarded)})" for lang, n in self.discarded_top1_lang.most_common()
        )
        logger.info("Descartados por top1_lang: %s", top1 or "-")
        for fmt in sorted({fmt for fmt, _ in self.by_format}):
            kept, discarded = self.by_format[(fmt, KEEP)], self.by_format[(fmt, DISCARD)]
            logger.info("Formato %s: mantidos=%s | descartados=%s", fmt, kept, discarded)


# --------------------------------------------------------------------------- #
# Execução
# --------------------------------------------------------------------------- #


def _log_progress(summary: PrefilterSummary, total_rows: int, started: float) -> None:
    elapsed = time.monotonic() - started
    rate = summary.total / elapsed if elapsed > 0 else 0.0
    remaining = (total_rows - summary.total) / rate if rate > 0 else 0.0
    logger.info(
        "Progresso: %s/%s vídeos (%s) | mantidos %s | descartados %s | %.0f vídeos/s | falta ~%s",
        summary.total,
        total_rows,
        _pct(summary.total, total_rows),
        summary.kept,
        summary.discarded,
        rate,
        format_duration(remaining),
    )


def run_prefilter(
    config: PrefilterConfig,
    identifier: LanguageIdentifier,
    *,
    model_sha256: str,
) -> PrefilterSummary:
    """Processa toda a entrada em lotes e grava `config.output_path` (todos os
    vídeos) e `config.kept_ids_path` (só os IDs dos mantidos).

    Os dois arquivos são escritos em temporários e só substituem os anteriores
    juntos, no fim, para nunca ficarem dessincronizados."""
    input_path = config.input_path
    if not input_path.is_file():
        raise PrefilterInputError(
            f"Entrada {input_path} não encontrada. Gere-a antes com "
            "`uv run python scripts/build_dataset.py --config configs/<coleta>.yaml`."
        )
    parquet = pq.ParquetFile(input_path)
    available = set(parquet.schema_arrow.names)
    missing = [c for c in REQUIRED_INPUT_COLUMNS if c not in available]
    if missing:
        raise PrefilterInputError(f"Colunas obrigatórias ausentes em {input_path}: {missing}")
    columns = [*REQUIRED_INPUT_COLUMNS, *(c for c in OPTIONAL_INPUT_COLUMNS if c in available)]
    total_rows = parquet.metadata.num_rows

    patterns = compile_boilerplate_patterns(config.boilerplate_patterns)
    provenance = {
        "config_hash": config.config_hash(),
        "model_sha256": model_sha256,
        "module_version": MODULE_VERSION,
    }

    output_path = config.output_path
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_name(output_path.name + ".tmp")
    kept_path = config.kept_ids_path
    kept_tmp_path = kept_path.with_name(kept_path.name + ".tmp")
    kept_schema = KEPT_IDS_SCHEMA.with_metadata(provenance)

    logger.info("Entrada: %s (%s vídeos, lotes de %s)", input_path, total_rows, config.batch_size)
    summary = PrefilterSummary()
    seen: set[str] = set()
    started = time.monotonic()
    writer = pq.ParquetWriter(tmp_path, OUTPUT_SCHEMA, compression="zstd")
    kept_writer = pq.ParquetWriter(kept_tmp_path, kept_schema, compression="zstd")
    completed = False
    try:
        for batch in parquet.iter_batches(batch_size=config.batch_size, columns=columns):
            rows = []
            for record in batch.to_pylist():
                video_id = record["video_id"]
                if video_id in seen:
                    raise PrefilterInputError(
                        f"video_id duplicado na entrada: {video_id}. A entrada deve ter um registro por "
                        "vídeo (como o derived/videos.parquet do build_dataset.py)."
                    )
                seen.add(video_id)
                row = process_video(
                    record,
                    identifier=identifier,
                    boilerplate_patterns=patterns,
                    config=config,
                    provenance=provenance,
                )
                summary.add(row)
                rows.append(row)
            writer.write_table(pa.Table.from_pylist(rows, schema=OUTPUT_SCHEMA))
            kept_ids = [row["video_id"] for row in rows if row["decision"] == KEEP]
            if kept_ids:
                kept_writer.write_table(pa.Table.from_arrays([pa.array(kept_ids, pa.string())], schema=kept_schema))
            _log_progress(summary, total_rows, started)
        writer.close()
        kept_writer.close()
        os.replace(tmp_path, output_path)
        os.replace(kept_tmp_path, kept_path)
        completed = True
    finally:
        if not completed:
            writer.close()
            kept_writer.close()
            tmp_path.unlink(missing_ok=True)
            kept_tmp_path.unlink(missing_ok=True)

    logger.info("Saída: %s (%s vídeos) em %s", output_path, summary.total, format_duration(time.monotonic() - started))
    logger.info("IDs dos mantidos: %s (%s vídeos)", kept_path, summary.kept)
    return summary


# --------------------------------------------------------------------------- #
# Amostra para auditoria
# --------------------------------------------------------------------------- #


def _format_top3(value: Any) -> str:
    if value is None:
        return ""
    return "; ".join(f"{item['lang']}:{item['prob']:.4f}" for item in value)


def write_sample(config: PrefilterConfig) -> Path | None:
    """Grava a amostra determinística da saída em CSV (UTF-8 com BOM, que o
    Excel abre direto). Devolve o caminho, ou None se a amostra está desligada."""
    sample = config.sample
    if sample.size_per_stratum == 0:
        # Uma amostra de execução anterior não corresponderia mais à saída atual.
        config.sample_path.unlink(missing_ok=True)
        logger.info("Amostra desligada (sample.size_per_stratum = 0).")
        return None

    index = pq.read_table(config.output_path, columns=["video_id", *sample.strata]).to_pandas()
    chosen = deterministic_sample(
        index, size_per_stratum=sample.size_per_stratum, seed=sample.seed, strata=sample.strata
    )
    ids = chosen["video_id"].tolist()
    if ids:
        rows = pq.read_table(config.output_path, filters=[("video_id", "in", ids)]).to_pandas()
        rows = rows.set_index("video_id").loc[ids].reset_index()
    else:
        rows = pq.read_table(config.output_path).to_pandas().iloc[0:0]
    rows.insert(1, "video_url", "https://www.youtube.com/watch?v=" + rows["video_id"].astype(str))
    rows["top3"] = rows["top3"].map(_format_top3)
    rows = rows.drop(columns=list(_PROVENANCE_COLUMNS))

    path = config.sample_path
    path.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(path, index=False, encoding="utf-8-sig")
    logger.info(
        "Amostra: %s vídeos (até %s por estrato %s, seed %s) -> %s",
        len(rows),
        sample.size_per_stratum,
        list(sample.strata),
        sample.seed,
        path,
    )
    return path


# --------------------------------------------------------------------------- #
# Proveniência
# --------------------------------------------------------------------------- #


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_commit_hash() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=_REPO_ROOT, capture_output=True, text=True, check=False
        )
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _library_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in ("fasttext-predict", "pyarrow", "pandas"):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def write_manifest(
    config: PrefilterConfig,
    *,
    config_path: Path,
    summary: PrefilterSummary,
    model_sha256: str,
    sample_path: Path | None,
    started_at: datetime,
    elapsed_seconds: float,
) -> Path:
    manifest = {
        "run_at": started_at.isoformat(),
        "elapsed_seconds": round(elapsed_seconds, 1),
        "module_version": MODULE_VERSION,
        "config_hash": config.config_hash(),
        "config": config.to_dict(),
        "config_path": str(config_path),
        "config_sha256": file_sha256(config_path),
        "git_commit": _git_commit_hash(),
        "library_versions": _library_versions(),
        "model": {"path": str(config.model_path), "sha256": model_sha256},
        "input": {"path": str(config.input_path), "sha256": file_sha256(config.input_path)},
        "output": {
            "dir": str(config.output_dir),
            "parquet": str(config.output_path),
            "kept_ids": str(config.kept_ids_path),
            "sample": str(sample_path) if sample_path else None,
        },
        "summary": summary.to_dict(),
    }
    path = config.manifest_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Manifest gravado em %s", path)
    return path


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Pré-filtragem de idioma: marca cada vídeo como keep/discard (ver README)."
    )
    parser.add_argument("--config", required=True, type=Path, help="YAML da pré-filtragem")
    parser.add_argument("--log-level", default="INFO", help="DEBUG, INFO (default), WARNING, ERROR")
    args = parser.parse_args(argv)

    setup_logging(getattr(logging, args.log_level.upper(), logging.INFO))
    try:
        config = load_prefilter_config(args.config)
    except ConfigError as exc:
        logger.error("Config inválida: %s", exc)
        raise SystemExit(1) from exc

    logger.info(
        "Pré-filtragem de idioma v%s | limiar_pt=%s (PROVISÓRIO) | min_chars=%s | config_hash=%s",
        MODULE_VERSION,
        config.limiar_pt,
        config.min_chars,
        config.config_hash()[:12],
    )
    started_at = datetime.now(timezone.utc)
    started = time.monotonic()
    try:
        identifier = FastTextLanguageIdentifier(config.model_path)
        model_sha256 = file_sha256(config.model_path)
        logger.info("Modelo: %s (sha256 %s)", config.model_path, model_sha256[:12])
        summary = run_prefilter(config, identifier, model_sha256=model_sha256)
    except (FileNotFoundError, PrefilterInputError) as exc:
        logger.error(str(exc))
        raise SystemExit(1) from exc

    sample_path = write_sample(config)
    summary.log()
    write_manifest(
        config,
        config_path=args.config,
        summary=summary,
        model_sha256=model_sha256,
        sample_path=sample_path,
        started_at=started_at,
        elapsed_seconds=time.monotonic() - started,
    )


if __name__ == "__main__":
    main()
