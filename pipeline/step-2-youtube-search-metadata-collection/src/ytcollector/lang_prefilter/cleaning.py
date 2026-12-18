"""Limpeza de título + descrição antes da identificação de idioma.

O objetivo é deixar só texto que reflita o idioma do conteúdo. Saem links,
e-mails, @menções, hashtags, timestamps, telefones, emojis e linhas de
boilerplate da descrição (rótulos de redes sociais, chamadas para inscrição,
avisos de direitos autorais, créditos de música, cabeçalhos de capítulos). O
resultado é uma única linha, porque o `predict` do fastText processa uma linha
por vez, com espaços normalizados.

Cada regra é uma função pura testada isoladamente. `clean_text` aplica todas,
linha a linha, nesta ordem:

1. normalização Unicode NFKC (converte letras "estilizadas", comuns no YouTube,
   como 𝐎𝐳𝐞𝐦𝐩𝐢𝐜, nas letras comuns) e remoção de caracteres invisíveis;
2. emojis;
3. linhas de boilerplate (só na descrição, nunca no título);
4. URLs, e-mails, @menções, hashtags, timestamps e telefones;
5. tokens sem nenhuma letra ou dígito (separadores como `---`, `|`, `()`).

As linhas que sobram são unidas com espaço. A caixa original é mantida, para o
texto salvo na saída ser legível na auditoria; a conversão para minúsculas
acontece só na entrada do fastText (ver `lid.model_input`).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable, Sequence

# --------------------------------------------------------------------------- #
# Boilerplate
# --------------------------------------------------------------------------- #

# Padrões (regex, sem diferenciar maiúsculas) de linhas de boilerplate da
# descrição. Uma linha que casa com qualquer um deles é descartada inteira.
# Podem ser substituídos pela chave `boilerplate_patterns` da config.
DEFAULT_BOILERPLATE_PATTERNS: tuple[str, ...] = (
    # Rótulo de rede social ou contato seguido de ":" ("Instagram: @fulano").
    r"^[\W_]*(?:instagram|insta|tik ?tok|facebook|twitter|threads|kwai|linkedin|telegram"
    r"|whats ?app|youtube|spotify|discord|twitch|pinterest|snapchat|linktree|site|website"
    r"|blog|e-?mail|contato|contact|business(?: inquiries)?|parcerias?|publicidade|loja"
    r"|shop|store)\s*:",
    # Chamadas para inscrição, sininho e like.
    r"\b(?:inscreva-se|se inscrev[ae]|inscreve-te|subscreve|subscribe|suscr[ií]bete"
    r"|ative o sininho|ativa o sininho|activa la campana|turn on (?:post )?notifications"
    r"|hit the bell|like and subscribe|deixe (?:o )?seu like|dale like)\b",
    # Avisos de direitos autorais e uso justo (muitas vezes colados em inglês em
    # vídeos de outros idiomas).
    r"\b(?:copyright|direitos autorais|derechos de autor|all rights reserved"
    r"|todos os direitos reservados|fair use|uso justo|section 107|disclaimer|aviso legal)\b",
    # Créditos de música.
    r"^[\W_]*(?:music|m[úu]sica|song|track|trilha sonora|bgm)\s*(?:by|por|de)?\s*:",
    # Cabeçalhos de capítulos.
    r"^[\W_]*(?:chapters|cap[íi]tulos|timestamps|[íi]ndice|sum[áa]rio)\s*:?\s*$",
)


def compile_boilerplate_patterns(patterns: Iterable[str]) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p, re.IGNORECASE) for p in patterns)


def is_boilerplate_line(line: str, patterns: Sequence[re.Pattern[str]]) -> bool:
    return any(p.search(line) for p in patterns)


# --------------------------------------------------------------------------- #
# Regras de remoção (cada uma recebe e devolve uma linha)
# --------------------------------------------------------------------------- #

_URL_RE = re.compile(r"""(?:https?://|www\.)[^\s<>"']+""", re.IGNORECASE)

# Domínio "solto", sem http:// nem www. (youtu.be/x, bit.ly/x, site.com.br).
# Sensível a maiúsculas de propósito: "acabou.Com isso" (espaço esquecido depois
# do ponto) não é domínio.
_TLDS = (
    "com|net|org|br|pt|io|me|ly|gl|tv|co|be|ee|gg|cc|info|app|link|site|online|shop"
    "|store|blog|bio|page|xyz|club|live|health|gov|edu"
)
_BARE_DOMAIN_RE = re.compile(
    r"(?<![\w@.])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:" + _TLDS + r")(?:\.[a-z]{2})?"
    r"""(?![\w-])(?:/[^\s<>"']*)?"""
)

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# Sem exigir espaço antes do @: pega menções grudadas em palavras ou umas nas
# outras ("Monjaro@fulano", "@a@b@c"). Os e-mails já saíram antes.
_MENTION_RE = re.compile(r"@\w[\w.-]*")

# Uma sequência de hashtags separadas só por espaço, pontuação leve ou nada
# ("#a #b", "#a#b"), inclusive grudada no fim de uma palavra ("Monjaro#shorts").
# Só não conta depois de "&", para não pegar entidades HTML como "&#39;". "C#"
# não casa porque o # não é seguido de letra.
_HASHTAG_RUN_RE = re.compile(r"(?<!&)#\w+(?:[\s,;|/·•]*#\w+)*")
_HAS_WORD_RE = re.compile(r"[^\W_]")

# 00:00, 1:23, 12:34:56. Não pega razões como 1:1 nem horários como 10:30h.
_TIMESTAMP_RE = re.compile(r"(?<![\w:.,/])(?:\d{1,2}:)?\d{1,2}:[0-5]\d(?![\w:])")

# Telefones nos formatos mais comuns (BR, internacional, 0800, EUA). Não pega
# anos (2024), intervalos de anos (2017-2026) nem doses (2,4 mg).
_PHONE_RE = re.compile(
    r"""
    (?<![\w+])
    (?:
        \+\d{1,3}[\s.-]?(?:\(\d{1,4}\)[\s.-]?)?\d{1,5}(?:[\s.-]?\d{2,5}){1,4}  # +55 11 99999-9999
      | \(\d{2,4}\)\s?\d{4,5}[\s.-]?\d{4}                                   # (11) 99503-8838
      | \b\d{2}\s\d{4,5}-\d{4}                                              # 11 99503-8838
      | \b9\d{4}-\d{4}                                                      # 99503-8838
      | \b0[3589]00[\s.-]?\d{3}[\s.-]?\d{4}                                 # 0800 123 4567
      | \b\d{3}[.-]\d{3}[.-]\d{4}                                           # 555-123-4567
      | \b\d{10,13}                                                         # 5511995038838
    )
    (?!\w)
    """,
    re.VERBOSE,
)

_EMOJI_RE = re.compile(
    "["
    "\U0001F000-\U0001FAFF"  # pictogramas, emoticons, transporte, bandeiras (indicadores regionais)
    "☀-➿"  # símbolos diversos e dingbats (☀ ✅ ❤)
    "⌀-⏿"  # símbolos técnicos (⌚ ⏰ ⏩)
    "⬀-⯿"  # setas e símbolos (⭐ ⬆)
    "←-⇿"  # setas (↔ ↩)
    "■-◿"  # formas geométricas usadas como marcadores (▶ ◼)
    "︀-️"  # seletores de variação
    "‍"  # zero width joiner (sequências como 👨‍⚕️)
    "⃣"  # keycap (1️⃣)
    "\U000E0020-\U000E007F"  # tags (bandeiras de subdivisões)
    "©®〰〽㊗㊙"
    "]+"
)

_WHITESPACE_RE = re.compile(r"\s+")


def remove_invisible(line: str) -> str:
    """Remove caracteres de controle e de formatação invisíveis (zero width
    space, marcas de direção, BOM). Tabulações viram espaço."""
    out = []
    for ch in line:
        if ch in "\t\v\f":
            out.append(" ")
        elif unicodedata.category(ch) not in ("Cc", "Cf"):
            out.append(ch)
    return "".join(out)


def remove_emojis(line: str) -> str:
    return _EMOJI_RE.sub(" ", line)


def remove_urls(line: str) -> str:
    """URLs com http(s):// ou www. e domínios soltos com TLD conhecido."""
    line = _URL_RE.sub(" ", line)
    return _BARE_DOMAIN_RE.sub(" ", line)


def remove_emails(line: str) -> str:
    return _EMAIL_RE.sub(" ", line)


def remove_mentions(line: str) -> str:
    """Remove @menções (o @ e o nome), inclusive grudadas em palavras ou umas
    nas outras. Rode depois de `remove_emails`."""
    return _MENTION_RE.sub(" ", line)


def remove_hashtags(line: str) -> str:
    """Remove hashtags.

    - Tags coladas ao texto (duas ou mais em sequência, ou uma ou mais no fim da
      linha, como em "Ozempic funciona? #shorts", "#ozempic #wegovy" ou
      "Monjaro#shorts") somem inteiras, símbolo e palavra.
    - Uma hashtag isolada no meio de uma frase ("falei de #ozempic hoje") perde
      só o símbolo, porque a palavra faz parte da frase.
    """

    def _replace(match: re.Match[str]) -> str:
        run = match.group(0)
        trailing = not _HAS_WORD_RE.search(line[match.end():])
        if run.count("#") >= 2 or trailing:
            return " "
        # Espaço antes: uma hashtag grudada ("Ozempic#novidade") vira duas palavras.
        return " " + run[1:]

    return _HASHTAG_RUN_RE.sub(_replace, line)


def remove_timestamps(line: str) -> str:
    return _TIMESTAMP_RE.sub(" ", line)


def remove_phone_numbers(line: str) -> str:
    return _PHONE_RE.sub(" ", line)


def drop_symbol_only_tokens(line: str) -> str:
    """Descarta tokens sem nenhuma letra ou dígito (`---`, `|`, `()`, `...`)."""
    return " ".join(token for token in line.split() if _HAS_WORD_RE.search(token))


def normalize_whitespace(text: str) -> str:
    """Troca qualquer sequência de espaços, tabs ou quebras de linha por um único
    espaço e apara as pontas. O texto resultante ocupa uma única linha."""
    return _WHITESPACE_RE.sub(" ", text).strip()


def _clean_line(line: str) -> str:
    line = remove_urls(line)
    line = remove_emails(line)
    line = remove_mentions(line)
    line = remove_hashtags(line)
    line = remove_timestamps(line)
    line = remove_phone_numbers(line)
    return drop_symbol_only_tokens(line)


def _prepare_lines(text: str | None) -> list[str]:
    if not isinstance(text, str) or not text:
        return []
    text = unicodedata.normalize("NFKC", text)
    return [remove_emojis(remove_invisible(line)) for line in text.splitlines()]


def clean_text(
    title: str | None,
    description: str | None,
    boilerplate_patterns: Sequence[re.Pattern[str]] = (),
) -> str:
    """Concatena título e descrição, aplica as regras de limpeza e devolve uma
    única linha de texto (possivelmente vazia)."""
    lines = _prepare_lines(title)
    lines += [line for line in _prepare_lines(description) if not is_boilerplate_line(line, boilerplate_patterns)]
    cleaned = (_clean_line(line) for line in lines)
    return normalize_whitespace(" ".join(line for line in cleaned if line))
