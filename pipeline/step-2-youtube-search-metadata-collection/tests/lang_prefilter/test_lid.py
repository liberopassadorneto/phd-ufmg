from pathlib import Path

import pytest

from ytcollector.lang_prefilter.lid import FastTextLanguageIdentifier, model_input, parse_prediction

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = REPO_ROOT / "models" / "lid.176.bin"


class _RecordingModel:
    """Finge ser o modelo do fastText e guarda o texto recebido."""

    def __init__(self):
        self.received = []

    def predict(self, text, k, threshold, on_unicode_error):
        self.received.append(text)
        return ("__label__pt",), (1.0,)


def test_model_receives_lowercase_text():
    identifier = FastTextLanguageIdentifier.__new__(FastTextLanguageIdentifier)
    identifier._model = _RecordingModel()
    identifier.predict("OS MELHORES PROBIÓTICOS NATURAIS!")
    assert identifier._model.received == ["os melhores probióticos naturais!"]
    assert model_input("OZEMPIC Ou Mounjaro") == "ozempic ou mounjaro"


def test_parse_prediction_extracts_top1_top3_and_p_pt():
    labels = ["__label__en", "__label__es", "__label__fr", "__label__pt"]
    probs = [0.7, 0.2, 0.06, 0.04]
    prediction = parse_prediction(labels, probs)
    assert prediction.top1_lang == "en"
    assert prediction.top1_prob == pytest.approx(0.7)
    assert prediction.top3 == (("en", 0.7), ("es", 0.2), ("fr", 0.06))
    assert prediction.p_pt == pytest.approx(0.04)


def test_parse_prediction_sorts_by_probability():
    prediction = parse_prediction(["__label__es", "__label__pt"], [0.1, 0.9])
    assert prediction.top1_lang == "pt"
    assert prediction.top3[0] == ("pt", 0.9)


def test_parse_prediction_clamps_probabilities():
    prediction = parse_prediction(["__label__pt"], [1.0000100135803223])
    assert prediction.p_pt == 1.0 and prediction.top1_prob == 1.0


def test_parse_prediction_without_labels():
    prediction = parse_prediction([], [])
    assert prediction.p_pt == 0.0
    assert prediction.top1_lang is None and prediction.top3 == ()


def test_missing_model_gives_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="lid.176.bin"):
        FastTextLanguageIdentifier(tmp_path / "nao-existe.bin")


@pytest.fixture(scope="module")
def identifier():
    # Caminho absoluto de propósito: no Windows ele tem acentos ("Desinformação"),
    # que o fastText só abre graças a _native_model_path.
    return FastTextLanguageIdentifier(MODEL_PATH.resolve())


@pytest.mark.skipif(not MODEL_PATH.is_file(), reason="models/lid.176.bin não baixado")
class TestRealModel:
    def test_portuguese_text(self, identifier):
        prediction = identifier.predict("Hoje vou explicar como funciona o Ozempic e quais são os efeitos colaterais")
        assert prediction.top1_lang == "pt"
        assert prediction.p_pt > 0.9

    @pytest.mark.parametrize(
        "title",
        [
            "OS MELHORES PROBIÓTICOS NATURAIS!",
            "PODE BEBER CERVEJA APÓS FAZER UMA CIRURGIA PLÁSTICA?",
            "IVETE SANGALO SEPAROU DO MARIDO E TOMOU MOUNJARO",
        ],
    )
    def test_uppercase_portuguese_titles(self, identifier, title):
        # Em maiúsculas, o modelo dava P(pt) < 0.05 para esses títulos.
        assert identifier.predict(title).top1_lang == "pt"

    def test_english_text(self, identifier):
        prediction = identifier.predict("Today I will explain how Ozempic works and what the side effects are")
        assert prediction.top1_lang == "en"
        assert prediction.p_pt < 0.05

    def test_returns_p_pt_when_pt_is_not_top1(self, identifier):
        prediction = identifier.predict("Hoy voy a explicar cómo funciona el Ozempic y cuáles son los efectos")
        assert prediction.top1_lang != "pt"
        assert 0.0 <= prediction.p_pt < prediction.top1_prob
        assert len(prediction.top3) == 3

    def test_empty_text_has_no_prediction(self, identifier):
        assert identifier.predict("") is None

    def test_rejects_multiline_text(self, identifier):
        with pytest.raises(ValueError):
            identifier.predict("linha um\nlinha dois")
