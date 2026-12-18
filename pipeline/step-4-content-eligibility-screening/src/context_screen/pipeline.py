"""Filtro de contexto em duas fontes: metadados e transcrição (piloto).

Para cada vídeo, verifica, de forma independente, se algum termo do dicionário
aparece:
1. nos metadados (título + descrição + tags), com o mesmo tratamento de texto e as
   mesmas regras de `has_query_in_metadata` (termo, variantes de grafia e fuzzy);
2. na transcrição inteira, com as mesmas regras, sem remover URLs (fala não tem
   link) e com espaços repetidos reduzidos a um.

As duas verificações rodam em todos os vídeos, para que a regra final (metadados
OU transcrição, os dois, ou só a transcrição) possa ser escolhida depois, com a
tabela cruzada em mãos. Para cada fonte ficam registrados os termos achados e as
evidências (forma achada, tipo de casamento e contagem).

O casamento usa o `ContextMatcher` do passo 2 (`ytcollector.temporal.context_filter`),
o mesmo que calcula `has_query_in_metadata` na exportação para o banco.

Entradas:
- `--metadata`: JSONL com `video_id`, `title`, `description` e `tags` (lista).
  Os demais campos escalares (ex.: `filtro_atual`, `has_query_in_metadata`) são
  copiados para a saída.
- `--transcripts`: diretório com um `<video_id>.txt` (texto puro, ex.: Whisper) ou
  `<video_id>.srt` (legenda do YouTube) por vídeo.

Saídas em `--out`:
- `triagem.csv`: uma linha por vídeo;
- `resumo.json`: dicionário usado, contagens e a conferência com
  `has_query_in_metadata` (quando a entrada traz essa coluna).
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml

from ytcollector.config import ConfigError
from ytcollector.logging_setup import setup_logging
from ytcollector.temporal.config import ContextFilterConfig, check_queries, load_temporal_config
from ytcollector.temporal.context_filter import FUZZY, ContextMatcher, Mention, PreparedText, normalize, tokenize

logger = logging.getLogger(__name__)

_CONFIG_KEYS = {"base_context_config", "collection_terms", "extra_terms"}
# Campos da entrada que não vão para a saída (texto longo ou usado só no matching).
_DROP_FIELDS = {"description", "tags"}


# ------------------------------------------------------------------ config


@dataclass(frozen=True)
class ScreenConfig:
    collection_terms: tuple[str, ...]
    extra_terms: tuple[str, ...]
    context_filter: ContextFilterConfig
    provenance: dict[str, Any]

    @property
    def terms(self) -> tuple[str, ...]:
        return self.collection_terms + self.extra_terms


def _string_list(value: Any, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ConfigError(f"'{where}' deve ser uma lista de strings não vazias")
    return value


def parse_screen_config(raw: Any) -> ScreenConfig:
    if not isinstance(raw, dict):
        raise ConfigError("A raiz da config do filtro de contexto deve ser um mapeamento YAML")
    unknown = sorted(set(raw) - _CONFIG_KEYS)
    if unknown:
        raise ConfigError(f"Campos desconhecidos na config do filtro de contexto: {unknown}")
    if "base_context_config" not in raw:
        raise ConfigError("Campo obrigatório ausente: 'base_context_config'")
    base_path = Path(raw["base_context_config"])
    collection = _string_list(raw.get("collection_terms"), "collection_terms")
    extra_raw = raw.get("extra_terms") or {}
    if not isinstance(extra_raw, dict):
        raise ConfigError("'extra_terms' deve mapear cada termo para a lista das variantes dele")
    extra = {str(term): tuple(_string_list(v or [], f"extra_terms.{term}")) for term, v in extra_raw.items()}

    seen = [t.casefold() for t in [*collection, *extra]]
    dup = sorted({t for t in seen if seen.count(t) > 1})
    if dup:
        raise ConfigError(f"Termos repetidos no dicionário: {dup}")

    base = load_temporal_config(base_path)
    check_queries(base, collection)
    base_cf = base.context_filter
    context_filter = ContextFilterConfig(
        ignore_urls=base_cf.ignore_urls,
        fuzzy=base_cf.fuzzy,
        variants={**base_cf.variants, **extra},
    )
    provenance = {
        "base_context_config": str(base_path),
        "base_context_filter": base.to_dict()["context_filter"],
        "collection_terms": list(collection),
        "extra_terms": {t: list(v) for t, v in extra.items()},
    }
    return ScreenConfig(tuple(collection), tuple(extra), context_filter, provenance)


def load_screen_config(path: str | Path) -> ScreenConfig:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"Não foi possível ler o arquivo de config {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML inválido em {path}: {exc}") from exc
    config = parse_screen_config(raw)
    config.provenance["config_path"] = str(path)
    return config


# ------------------------------------------------------------------ matching


@dataclass(frozen=True)
class SourceResult:
    """Resultado de uma fonte (metadados ou transcrição) para um vídeo."""

    mentions: tuple[tuple[str, Mention], ...]  # (termo do dicionário, evidência)

    @property
    def matched(self) -> bool:
        return bool(self.mentions)

    @property
    def terms(self) -> list[str]:
        return list(dict.fromkeys(term for term, _ in self.mentions))

    @property
    def count(self) -> int:
        return sum(m.count for _, m in self.mentions)

    @property
    def only_fuzzy(self) -> bool:
        return self.matched and all(m.kind == FUZZY for _, m in self.mentions)

    def evidence(self) -> str:
        """Ex.: `Ozempic: ozempic×2, ozempi~×1 | Wegovy: wegovy×1` (`~` = fuzzy,
        `*` = variante da config)."""
        by_term: dict[str, list[str]] = {}
        for term, m in self.mentions:
            mark = {"exact": "", "variant": "*", "fuzzy": "~"}[m.kind]
            by_term.setdefault(term, []).append(f"{m.form}{mark}×{m.count}")
        return " | ".join(f"{term}: {', '.join(forms)}" for term, forms in by_term.items())


def screen(matcher: ContextMatcher, prepared: PreparedText, terms: Iterable[str]) -> SourceResult:
    return SourceResult(tuple((term, m) for term in terms for m in matcher.mentions(prepared, term)))


def prepare_transcript(text: str) -> PreparedText:
    """Mesmo tratamento dos metadados, sem remover URLs e com espaços reduzidos."""
    normalized = " ".join(normalize(text, ignore_urls=False).split())
    return PreparedText(normalized, frozenset(tokenize(normalized)))


_SRT_INDEX_RE = re.compile(r"^\d+$")
_SRT_TIME_RE = re.compile(r"^\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}\s*-->")
_SRT_TAG_RE = re.compile(r"<[^>]{1,40}>")


def srt_to_text(srt: str) -> str:
    """Texto falado de uma legenda SRT: sem numeração, horários e marcações
    (`<i>`, `<font>`), e sem repetir uma linha igual à anterior (legendas
    automáticas às vezes repetem a linha ao rolar)."""
    lines: list[str] = []
    for raw in srt.lstrip("﻿").splitlines():
        line = _SRT_TAG_RE.sub("", raw).strip()
        if not line or _SRT_INDEX_RE.match(line) or _SRT_TIME_RE.match(line):
            continue
        if lines and lines[-1] == line:
            continue
        lines.append(line)
    return " ".join(lines)


def read_transcript(transcripts_dir: Path, video_id: str) -> str | None:
    """`<video_id>.txt` (texto puro, ex.: Whisper) ou `<video_id>.srt` (legenda do
    YouTube). None se não houver nenhum dos dois."""
    txt = transcripts_dir / f"{video_id}.txt"
    if txt.is_file():
        return txt.read_text(encoding="utf-8")
    srt = transcripts_dir / f"{video_id}.srt"
    if srt.is_file():
        return srt_to_text(srt.read_text(encoding="utf-8"))
    return None


# ------------------------------------------------------------------ execução


def _bool(value: bool | None) -> str:
    return "" if value is None else str(value)


def screen_rows(config: ScreenConfig, metadata: list[dict], transcripts_dir: Path) -> list[dict]:
    matcher = ContextMatcher(config.terms, config.context_filter)
    rows = []
    for item in metadata:
        video_id = item["video_id"]
        prepared_meta = matcher.prepare(item.get("title"), item.get("description"), item.get("tags") or [])
        meta = screen(matcher, prepared_meta, config.terms)
        meta_collection = any(matcher.match(prepared_meta, t) is not None for t in config.collection_terms)

        text = read_transcript(transcripts_dir, video_id)
        if text is not None:
            words = len(text.split())
            tx: SourceResult | None = screen(matcher, prepare_transcript(text), config.terms)
            tx_status = "ok" if words else "vazia"
        else:
            words, tx, tx_status = None, None, "sem_transcricao"

        row = {k: v for k, v in item.items() if k not in _DROP_FIELDS and not isinstance(v, (list, dict))}
        tx_match = tx.matched if tx is not None else None
        row.update(
            {
                "meta_queries_coleta": meta_collection,
                "meta_match": meta.matched,
                "meta_termos": ";".join(meta.terms),
                "meta_so_fuzzy": meta.only_fuzzy,
                "meta_evidencias": meta.evidence(),
                "tx_status": tx_status,
                "tx_palavras": words,
                "tx_match": tx_match,
                "tx_termos": ";".join(tx.terms) if tx else "",
                "tx_mencoes": tx.count if tx else None,
                "tx_so_fuzzy": tx.only_fuzzy if tx else None,
                "tx_evidencias": tx.evidence() if tx else "",
                "passa_meta_ou_tx": meta.matched or bool(tx_match),
                "passa_meta_e_tx": meta.matched and bool(tx_match),
                "passa_tx": tx_match,
            }
        )
        rows.append(row)
    return rows


def summarize(rows: list[dict], config: ScreenConfig) -> dict[str, Any]:
    with_tx = [r for r in rows if r["tx_status"] != "sem_transcricao"]
    cross = Counter((r["meta_match"], r["tx_match"]) for r in with_tx)
    summary: dict[str, Any] = {
        "dicionario": config.provenance,
        "videos": len(rows),
        "com_transcricao": len(with_tx),
        "transcricao_vazia": sum(r["tx_status"] == "vazia" for r in rows),
        "metadados_x_transcricao": {
            f"meta={m}|tx={t}": cross.get((m, t), 0) for m in (True, False) for t in (True, False)
        },
        "passa_meta_ou_tx": sum(r["passa_meta_ou_tx"] for r in with_tx),
        "passa_meta_e_tx": sum(r["passa_meta_e_tx"] for r in with_tx),
        "passa_tx": sum(bool(r["passa_tx"]) for r in with_tx),
        "meta_so_fuzzy": sum(r["meta_so_fuzzy"] for r in rows),
        "tx_so_fuzzy": sum(bool(r["tx_so_fuzzy"]) for r in with_tx),
        "termos_meta": Counter(t for r in rows for t in r["meta_termos"].split(";") if t).most_common(),
        "termos_tx": Counter(t for r in with_tx for t in r["tx_termos"].split(";") if t).most_common(),
    }
    if rows and "has_query_in_metadata" in rows[0]:
        diverge = [r["video_id"] for r in rows if bool(r["has_query_in_metadata"]) != r["meta_queries_coleta"]]
        summary["conferencia_has_query_in_metadata"] = {"divergencias": len(diverge), "videos": diverge[:50]}
    return summary


def read_metadata(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            if not isinstance(item, dict) or not item.get("video_id"):
                raise ValueError(f"{path}:{n}: cada linha deve ser um objeto JSON com 'video_id'")
            rows.append(item)
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: _bool(v) if isinstance(v, bool) or v is None else v for k, v in r.items()})


def run(config: ScreenConfig, metadata_path: Path, transcripts_dir: Path, out_dir: Path) -> dict[str, Any]:
    if not transcripts_dir.is_dir():
        raise FileNotFoundError(f"Diretório de transcrições não encontrado: {transcripts_dir}")
    rows = screen_rows(config, read_metadata(metadata_path), transcripts_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(rows, out_dir / "triagem.csv")
    summary = summarize(rows, config)
    summary["entradas"] = {"metadata": str(metadata_path), "transcripts": str(transcripts_dir)}
    (out_dir / "resumo.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Filtro de contexto em metadados e transcrições (piloto).")
    parser.add_argument("--config", required=True, type=Path, help="YAML do dicionário (filtro_contexto.yaml)")
    parser.add_argument("--metadata", required=True, type=Path, help="JSONL com video_id, title, description, tags")
    parser.add_argument("--transcripts", required=True, type=Path, help="Diretório com <video_id>.txt ou <video_id>.srt")
    parser.add_argument("--out", required=True, type=Path, help="Diretório de saída")
    args = parser.parse_args(argv)
    setup_logging()
    summary = run(load_screen_config(args.config), args.metadata, args.transcripts, args.out)
    logger.info("Vídeos: %s (com transcrição: %s)", summary["videos"], summary["com_transcricao"])
    for key, n in summary["metadados_x_transcricao"].items():
        logger.info("  %s: %s", key, n)
    if "conferencia_has_query_in_metadata" in summary:
        logger.info("Divergências com has_query_in_metadata: %s", summary["conferencia_has_query_in_metadata"]["divergencias"])


if __name__ == "__main__":
    main()
