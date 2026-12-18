import math

import pytest

from ytcollector.lang_prefilter.decision import DISCARD, KEEP, decide
from ytcollector.lang_prefilter.lid import parse_prediction

LIMIAR = 0.05
MIN_CHARS = 20
LONG = 200  # texto limpo longo o bastante para a predição valer


def run(*, lang=None, audio=None, p_pt=None, length=LONG, limiar=LIMIAR, min_chars=MIN_CHARS):
    return decide(
        default_language=lang,
        default_audio_language=audio,
        p_pt=p_pt,
        cleaned_len=length,
        limiar_pt=limiar,
        min_chars=min_chars,
    )


def test_metadata_alone_keeps_even_if_fasttext_says_other_language():
    d = run(lang="pt-BR", audio="en", p_pt=0.0)
    assert (d.keep_by_metadata, d.keep_by_fasttext, d.keep_by_short_text) == (True, False, False)
    assert d.label == KEEP


def test_audio_language_alone_keeps():
    d = run(lang="en", audio="PT-pt", p_pt=0.0)
    assert d.keep_by_metadata and d.label == KEEP


def test_missing_metadata_falls_back_to_fasttext():
    assert run(lang=None, audio=None, p_pt=0.9).label == KEEP
    assert run(lang=math.nan, audio=math.nan, p_pt=0.9).keep_by_fasttext
    d = run(lang=None, audio=None, p_pt=0.001)
    assert (d.keep_by_metadata, d.keep_by_fasttext, d.keep_by_short_text) == (False, False, False)
    assert d.label == DISCARD


def test_non_portuguese_metadata_with_low_p_pt_is_discarded():
    assert run(lang="es-PT", audio="pts", p_pt=0.0).label == DISCARD


def test_empty_text_is_kept_without_prediction():
    d = run(lang="en", audio="en", p_pt=None, length=0)
    assert (d.keep_by_metadata, d.keep_by_fasttext, d.keep_by_short_text) == (False, False, True)
    assert d.label == KEEP


def test_empty_text_is_kept_even_with_min_chars_zero():
    assert run(lang="en", p_pt=None, length=0, min_chars=0).label == KEEP


def test_short_text_is_kept_even_if_fasttext_is_confident_of_other_language():
    d = run(lang="en", audio="en", p_pt=0.0, length=MIN_CHARS - 1)
    assert d.keep_by_short_text and not d.keep_by_fasttext
    assert d.label == KEEP


def test_text_with_exactly_min_chars_is_not_short():
    assert not run(p_pt=0.0, length=MIN_CHARS).keep_by_short_text
    assert run(p_pt=0.0, length=MIN_CHARS).label == DISCARD


def test_threshold_is_inclusive():
    assert run(p_pt=LIMIAR).keep_by_fasttext
    assert not run(p_pt=LIMIAR - 1e-9).keep_by_fasttext


def test_pt_outside_top1_still_counts():
    # Espanhol no top-1, português em segundo com probabilidade acima do limiar.
    prediction = parse_prediction(["__label__es", "__label__pt", "__label__gl"], [0.80, 0.15, 0.05])
    assert prediction.top1_lang == "es"
    assert prediction.p_pt == pytest.approx(0.15)
    d = run(lang="es", audio="es", p_pt=prediction.p_pt)
    assert d.keep_by_fasttext and d.label == KEEP


def test_pt_absent_from_prediction_means_zero():
    prediction = parse_prediction(["__label__en", "__label__de"], [0.97, 0.03])
    assert prediction.p_pt == 0.0
    assert run(lang="en", p_pt=prediction.p_pt).label == DISCARD


def test_all_conditions_can_hold_together():
    d = run(lang="pt", p_pt=0.99, length=5)
    assert (d.keep_by_metadata, d.keep_by_fasttext, d.keep_by_short_text) == (True, True, True)
