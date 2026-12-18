import pytest

from ytcollector.temporal.config import ContextFilterConfig, FuzzyConfig
from ytcollector.temporal.context_filter import (
    EXACT,
    FUZZY,
    VARIANT,
    ContextMatcher,
    Mention,
    join_fields,
    match_query,
    normalize,
)

CONFIG = ContextFilterConfig(variants={"Mounjaro": ("monjaro",)})


def match(title="", description="", tags=(), query="Ozempic", config=CONFIG):
    return match_query(title, description, list(tags), query, config)


def test_normalize_handles_case_accents_html_and_styled_letters():
    assert normalize("SEMAGLUTÍDA") == "semaglutida"
    assert normalize("𝐎𝐳𝐞𝐦𝐩𝐢𝐜") == "ozempic"
    assert normalize("Ozempic &amp; Wegovy") == "ozempic & wegovy"
    assert normalize("O​zempic") == "ozempic"


def test_join_fields_keeps_tags_and_skips_missing():
    assert join_fields("t", None, ["a", "b"]) == "t\na | b"
    assert join_fields(None, None, None) == ""


@pytest.mark.parametrize(
    ("kwargs", "query"),
    [
        ({"title": "Tudo sobre SEMAGLUTÍDA"}, "semaglutida"),
        ({"title": "Resultado com 𝐎𝐳𝐞𝐦𝐩𝐢𝐜"}, "Ozempic"),
        ({"description": "veja #OzempicBrasil"}, "Ozempic"),
        ({"description": "efeito pós-ozempic"}, "Ozempic"),
        ({"tags": ["emagrecimento", "ozempic"]}, "Ozempic"),
        ({"title": "Olire para que serve"}, "Olire"),
    ],
)
def test_exact(kwargs, query):
    assert match(query=query, **kwargs) == EXACT


def test_variant_from_config():
    assert match(title="Monjaro funciona?", query="Mounjaro") == VARIANT


@pytest.mark.parametrize(
    ("title", "query"),
    [
        ("meu ozempci chegou", "Ozempic"),  # transposição
        ("caneta mounjar", "Mounjaro"),  # letra faltando
        ("tizerpatida no Brasil", "tirzepatida"),  # termo longo: distância 2
        ("monjauro", "Mounjaro"),  # fuzzy sobre a variante
    ],
)
def test_fuzzy_counts_as_variant(title, query):
    assert match(title=title, query=query) == VARIANT


def test_short_terms_do_not_use_fuzzy():
    assert match(title="azeite de olive", query="Olire") is None


def test_fuzzy_respects_distance_limit():
    assert match(title="ozzemppic", query="Ozempic") is None  # distância 2 em termo curto


def test_excluded_query_has_no_fuzzy():
    config = ContextFilterConfig(fuzzy=FuzzyConfig(exclude_queries=("Extensior",)))
    assert match(title="músculo extensor", query="Extensior", config=config) is None
    assert match(title="Extensior chegou", query="Extensior", config=config) == EXACT
    assert match(title="músculo extensor", query="Extensior") == VARIANT  # sem exclusão


def test_urls_are_ignored_unless_configured():
    description = "compre em https://loja.com/ozempic"
    assert match(description=description) is None
    keep_urls = ContextFilterConfig(ignore_urls=False)
    assert match(description=description, config=keep_urls) == EXACT


def test_line_breaks_separate_words():
    assert normalize("linha um\r\nlinha dois\nfim") == "linha um linha dois fim"
    # Erro de grafia no fim do título (o título e a descrição são unidos por \n).
    assert match(title="Resultado com ozempci", description="Descrição") == VARIANT
    # Um link no fim de uma linha não pode engolir a palavra da linha seguinte.
    assert match(description="Compre: https://loja.com/x\nOzempic funciona?") == EXACT


def test_no_term_returns_none():
    assert match(title="Dieta low carb", description="receitas", tags=["saude"]) is None


def test_each_query_is_evaluated_independently():
    matcher = ContextMatcher(["Ozempic", "Wegovy"], CONFIG)
    prepared = matcher.prepare("Ozempic faz mal?", None, None)
    assert matcher.match(prepared, "Ozempic") == EXACT
    assert matcher.match(prepared, "Wegovy") is None


def test_mentions_report_form_kind_and_count_without_overlap():
    config = ContextFilterConfig(variants={"semaglutida": ("semaglutid",), "Ozempic": ("osempic",)})
    matcher = ContextMatcher(["semaglutida", "Ozempic"], config)
    prepared = matcher.prepare("Semaglutida, semaglutida e semaglutid", "o ozempi e o osempic e o #ozempicbrasil", None)
    assert matcher.mentions(prepared, "semaglutida") == (
        Mention("semaglutida", EXACT, 2),
        Mention("semaglutid", VARIANT, 1),
    )
    # `ozempicbrasil` conta como o termo (substring), não como fuzzy.
    assert matcher.mentions(prepared, "Ozempic") == (
        Mention("ozempic", EXACT, 1),
        Mention("osempic", VARIANT, 1),
        Mention("ozempi", FUZZY, 1),
    )


@pytest.mark.parametrize(
    "text",
    ["ozempic", "ozempci", "o ozempi", "monjaro", "nada a ver", "olire", "músculo extensor", ""],
)
def test_mentions_agree_with_match(text):
    config = ContextFilterConfig(
        variants={"Mounjaro": ("monjaro",)}, fuzzy=FuzzyConfig(exclude_queries=("Extensior",))
    )
    queries = ["Ozempic", "Mounjaro", "Olire", "Extensior"]
    matcher = ContextMatcher(queries, config)
    prepared = matcher.prepare(text, None, None)
    for query in queries:
        assert bool(matcher.mentions(prepared, query)) == (matcher.match(prepared, query) is not None)
