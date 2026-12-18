"""Limpeza de texto comum ao filtro de contexto e ao pré-filtro de idioma.

O filtro de contexto (`ytcollector.temporal.context_filter`), que calcula
`has_query_in_metadata` na exportação para o banco, usa estas duas funções. O
pré-filtro de idioma do passo 4 (pacote `lang_prefilter`) as importa daqui.
"""

from __future__ import annotations

import re
import unicodedata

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


def remove_urls(line: str) -> str:
    """URLs com http(s):// ou www. e domínios soltos com TLD conhecido."""
    line = _URL_RE.sub(" ", line)
    return _BARE_DOMAIN_RE.sub(" ", line)
