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

`ContextMatcher.mentions` devolve as evidências do mesmo casamento (forma achada,
tipo e quantas vezes aparece), separando o fuzzy (`fuzzy`) da variante escrita
na config (`variant`). Serve à triagem de transcrições do passo 4 (pacote
`context_screen`).
"""

from __future__ import annotations

import html
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Literal

from rapidfuzz.distance import DamerauLevenshtein

from ytcollector.temporal.config import ContextFilterConfig, FuzzyConfig
from ytcollector.text_cleaning import remove_invisible, remove_urls

EXACT = "exact"
VARIANT = "variant"
FUZZY = "fuzzy"
MatchMethod = Literal["exact", "variant"]
MentionKind = Literal["exact", "variant", "fuzzy"]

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
class Mention:
    """Uma forma achada no texto normalizado para um termo."""

    form: str  # o termo, a variante ou a palavra parecida (fuzzy), já normalizados
    kind: MentionKind
    count: int


@dataclass(frozen=True)
class _QueryTargets:
    term: str
    variants: tuple[str, ...]
    # (alvo, distância máxima) para o fuzzy; só alvos com distância > 0.
    fuzzy: tuple[tuple[str, int], ...]
    # Termo e variantes, do mais longo ao mais curto, para contar sem sobreposição
    # (`semaglutida` não conta também como a variante `semaglutid`).
    substrings: re.Pattern[str] | None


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
            forms = sorted((f for f in (term, *variants) if f), key=len, reverse=True)
            substrings = re.compile("|".join(map(re.escape, forms))) if forms else None
            self._targets[query] = _QueryTargets(term, variants, fuzzy, substrings)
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

    def mentions(self, prepared: PreparedText, query: str) -> tuple[Mention, ...]:
        """Evidências do casamento de `query` no texto: cada forma achada, o tipo
        (`exact`, `variant` ou `fuzzy`) e quantas vezes aparece. Vazio se, e só se,
        `match` devolve None.

        Termo e variantes contam como substring, sem sobreposição. Uma palavra só
        conta como fuzzy se não contém o termo nem uma variante (já contados).
        """
        targets = self._targets[query]
        found: Counter[str] = Counter()
        if targets.substrings is not None:
            found.update(m.group() for m in targets.substrings.finditer(prepared.text))
        # Ordem: o termo, depois as variantes (mais frequentes primeiro), depois o fuzzy.
        out = [
            Mention(form, EXACT if form == targets.term else VARIANT, n)
            for form, n in sorted(found.items(), key=lambda item: (item[0] != targets.term, -item[1], item[0]))
        ]
        if targets.fuzzy:
            token_counts = Counter(_TOKEN_RE.findall(prepared.text))
            fuzzy = [
                (token, n)
                for token, n in token_counts.items()
                if (targets.substrings is None or not targets.substrings.search(token))
                and self._fuzzy_cached(token, query, targets.fuzzy)
            ]
            out.extend(Mention(token, FUZZY, n) for token, n in sorted(fuzzy, key=lambda item: (-item[1], item[0])))
        return tuple(out)

    def _fuzzy_cached(self, token: str, query: str, targets: tuple[tuple[str, int], ...]) -> bool:
        cache = self._fuzzy_cache[query]
        hit = cache.get(token)
        if hit is None:
            hit = cache[token] = _fuzzy_hit(token, targets)
        return hit

    def _any_fuzzy(self, tokens: Iterable[str], query: str, targets: tuple[tuple[str, int], ...]) -> bool:
        return any(self._fuzzy_cached(token, query, targets) for token in tokens)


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
