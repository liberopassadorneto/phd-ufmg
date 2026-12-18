import math

import pytest

from ytcollector.lang_prefilter.codes import is_portuguese_code


@pytest.mark.parametrize("code", ["pt", "pt-BR", "pt-PT", "PT-pt", "PT", "Pt-Br", "pt-419", " pt-BR "])
def test_portuguese_codes_match(code):
    assert is_portuguese_code(code)


@pytest.mark.parametrize(
    "code",
    [
        "pts",  # começa com "pt" mas não é "pt" nem "pt-"
        "ptbr",
        "pt_BR",  # separador fora do padrão BCP-47
        "por",  # ISO 639-2, não usado pelo YouTube
        "es-PT",  # espanhol de Portugal
        "br-pt",
        "en-pt",
        "gl",
        "en",
        "es-419",
        "zxx",
        "",
        "   ",
        "p",
        "xpt",
        "apt-BR",
    ],
)
def test_non_portuguese_codes_do_not_match(code):
    assert not is_portuguese_code(code)


@pytest.mark.parametrize("missing", [None, math.nan, float("nan")])
def test_missing_code_does_not_match(missing):
    assert not is_portuguese_code(missing)


def test_non_string_values_do_not_match():
    assert not is_portuguese_code(1)
    assert not is_portuguese_code(["pt"])
