"""Filtro de contexto: o termo da query aparece no título, na descrição ou nas tags?

Serve só às métricas (não exclui vídeos do dataset). Cada par (vídeo, query que o
achou) é avaliado de forma independente.

Tratamento do texto (título + descrição + tags), feito igual para o texto e para
os termos:
1. entidades HTML (`&#39;`, `&amp;`) viram caracteres;
2. NFKC (letras "estilizadas" como 𝐎𝐳𝐞𝐦𝐩𝐢𝐜 viram letras comuns), quebras de
   linha viram espaço e saem os caracteres invisíveis;
3. URLs saem (opcional; link de loja não diz nada do conteúdo);
4. minúsculas (`casefold`) e remoção de acentos.

Hashtags e @menções ficam (`#ozempic` é evidência forte), por isso este módulo
não usa o `clean_text` do pré-filtro de idioma, que as apaga.

Matching, em ordem:
- `exact`: o termo normalizado é substring do texto (pega `#ozempicbrasil`);
- `variant`: uma variante de grafia da config é substring do texto, ou algum token
  do texto está a uma distância de Damerau-Levenshtein pequena do termo ou de uma
  variante (pega erros como `ozempci`, `monjaro`);
- `None`: nenhum dos dois.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable, Literal

from rapidfuzz.distance import DamerauLevenshtein

from ytcollector.lang_prefilter.cleaning import remove_invisible, remove_urls
from ytcollector.temporal.config import ContextFilterConfig, FuzzyConfig

EXACT = "exact"
VARIANT = "variant"
MatchMethod = Literal["exact", "variant"]

_TOKEN_RE = re.compile(r"[^\W_]+")


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn"))


def normalize(text: str | None, *, ignore_urls: bool = True) -> str:
    """Normaliza um texto (ou termo) para o matching. Devolve "" para vazio/None."""
    if not isinstance(text, str) or not text:
        return ""
    text = unicodedata.normalize("NFKC", html.unescape(text))
    # Quebras de linha viram espaço antes de remove_invisible, que as apagaria (ela
    # é feita para uma linha só): sem isso, palavras de linhas vizinhas grudam e um
    # link no fim de uma linha engole a primeira palavra da seguinte.
    text = " ".join(text.splitlines())
    text = remove_invisible(text)
    if ignore_urls:
        # Antes das minúsculas: a regra de domínio solto do pré-filtro depende da caixa.
        text = remove_urls(text)
    return strip_accents(text.casefold())


def join_fields(title: str | None, description: str | None, tags: Iterable[str] | None) -> str:
    """Título + descrição + tags num texto só (tags separadas por ` | `)."""
    parts = [p for p in (title, description) if isinstance(p, str) and p]
    if tags is not None:
        tag_text = " | ".join(t for t in tags if isinstance(t, str) and t)
        if tag_text:
            parts.append(tag_text)
    return "\n".join(parts)


def tokenize(normalized_text: str) -> set[str]:
    return set(_TOKEN_RE.findall(normalized_text))


@dataclass(frozen=True)
class PreparedText:
    text: str
    tokens: frozenset[str]


@dataclass(frozen=True)
class _QueryTargets:
    term: str
    variants: tuple[str, ...]
    # (alvo, distância máxima) para o fuzzy; só alvos com distância > 0.
    fuzzy: tuple[tuple[str, int], ...]


def _fuzzy_hit(token: str, targets: tuple[tuple[str, int], ...]) -> bool:
    for target, max_distance in targets:
        if abs(len(token) - len(target)) > max_distance:
            continue
        if DamerauLevenshtein.distance(token, target, score_cutoff=max_distance) <= max_distance:
            return True
    return False


class ContextMatcher:
    """Aplica o filtro de contexto para um conjunto fixo de queries.

    O fuzzy é calculado uma vez por token distinto e guardado em cache, então o
    custo cresce com o vocabulário do corpus, não com o número de vídeos.
    """

    def __init__(self, queries: Iterable[str], config: ContextFilterConfig):
        self._ignore_urls = config.ignore_urls
        variants_by_key = {q.casefold(): v for q, v in config.variants.items()}
        self._targets: dict[str, _QueryTargets] = {}
        for query in queries:
            term = normalize(query, ignore_urls=False)
            variants = tuple(
                dict.fromkeys(
                    v for v in (normalize(x, ignore_urls=False) for x in variants_by_key.get(query.casefold(), ()))
                    if v and v != term
                )
            )
            fuzzy = () if config.fuzzy.excludes(query) else _fuzzy_targets((term, *variants), config.fuzzy)
            self._targets[query] = _QueryTargets(term, variants, fuzzy)
        self._fuzzy_cache: dict[str, dict[str, bool]] = {q: {} for q in self._targets}

    @property
    def queries(self) -> list[str]:
        return list(self._targets)

    def prepare(self, title: str | None, description: str | None, tags: Iterable[str] | None) -> PreparedText:
        text = normalize(join_fields(title, description, tags), ignore_urls=self._ignore_urls)
        return PreparedText(text, frozenset(tokenize(text)))

    def match(self, prepared: PreparedText, query: str) -> MatchMethod | None:
        targets = self._targets[query]
        if targets.term and targets.term in prepared.text:
            return EXACT
        if any(v in prepared.text for v in targets.variants):
            return VARIANT
        if targets.fuzzy and self._any_fuzzy(prepared.tokens, query, targets.fuzzy):
            return VARIANT
        return None

    def _any_fuzzy(self, tokens: Iterable[str], query: str, targets: tuple[tuple[str, int], ...]) -> bool:
        cache = self._fuzzy_cache[query]
        for token in tokens:
            hit = cache.get(token)
            if hit is None:
                hit = cache[token] = _fuzzy_hit(token, targets)
            if hit:
                return True
        return False


def _fuzzy_targets(targets: Iterable[str], fuzzy: FuzzyConfig) -> tuple[tuple[str, int], ...]:
    out = []
    for target in targets:
        # O fuzzy é por token, então um alvo com espaço ou hífen não se aplica.
        if not _TOKEN_RE.fullmatch(target):
            continue
        distance = fuzzy.max_distance(target)
        if distance > 0:
            out.append((target, distance))
    return tuple(out)


def match_query(
    title: str | None,
    description: str | None,
    tags: Iterable[str] | None,
    query: str,
    config: ContextFilterConfig,
) -> MatchMethod | None:
    """Atalho para um vídeo e uma query (nos testes e em usos pontuais)."""
    matcher = ContextMatcher([query], config)
    return matcher.match(matcher.prepare(title, description, tags), query)
