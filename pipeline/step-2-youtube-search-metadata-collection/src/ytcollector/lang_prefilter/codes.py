"""Normalização dos códigos de idioma do YouTube (`defaultLanguage` e
`defaultAudioLanguage`), que chegam como tags BCP-47 (`pt`, `pt-BR`, `en-US`...)."""

from __future__ import annotations


def is_portuguese_code(code: object) -> bool:
    """True se `code` é `pt` ou começa com `pt-`, sem diferenciar maiúsculas.

    Casa `pt`, `pt-BR`, `PT-pt`, `pt-419`. Não casa `pts`, `ptbr`, `pt_BR`,
    `por`, `es-PT`, `br-pt` nem substrings soltas. Valor ausente (None, NaN,
    string vazia) não casa.
    """
    if not isinstance(code, str):
        return False
    normalized = code.strip().lower()
    return normalized == "pt" or normalized.startswith("pt-")
