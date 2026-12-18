"""Identificação de idioma com o modelo oficial `lid.176.bin` do fastText.

Usa o pacote `fasttext-predict`, uma versão só de inferência do fastText oficial
(mesmo código C++, mesmo formato de modelo), com wheels para Windows e Linux e
sem depender de numpy. O binário do modelo não fica no repositório: o caminho
vem da config.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence

LABEL_PREFIX = "__label__"
PORTUGUESE_LABEL = "pt"
TOP_N = 3

MODEL_URL = "https://dl.fbaipublicfiles.com/fasttext/supervised-models/lid.176.bin"


@dataclass(frozen=True)
class LanguagePrediction:
    """Resultado do fastText para um texto.

    `p_pt` é a probabilidade de `__label__pt` mesmo quando `pt` não é o top-1.
    """

    p_pt: float
    top1_lang: str | None
    top1_prob: float | None
    top3: tuple[tuple[str, float], ...]


class LanguageIdentifier(Protocol):
    def predict(self, text: str) -> LanguagePrediction | None: ...


def parse_prediction(labels: Sequence[str], probs: Sequence[float]) -> LanguagePrediction:
    """Converte a saída crua do fastText (rótulos e probabilidades) em
    `LanguagePrediction`.

    Pedimos todos os rótulos (`k=-1`), mas o `lid.176.bin` usa softmax
    hierárquico e o fastText poda os ramos com probabilidade abaixo de ~1e-5. Se
    `pt` não aparece, sua probabilidade é desprezível e vale 0. As
    probabilidades são limitadas a [0, 1], porque o fastText às vezes devolve
    1.00001 por arredondamento.
    """
    pairs = [
        (str(label).removeprefix(LABEL_PREFIX), min(max(float(prob), 0.0), 1.0))
        for label, prob in zip(labels, probs, strict=True)
    ]
    pairs.sort(key=lambda pair: (-pair[1], pair[0]))
    p_pt = next((prob for lang, prob in pairs if lang == PORTUGUESE_LABEL), 0.0)
    if not pairs:
        return LanguagePrediction(p_pt=0.0, top1_lang=None, top1_prob=None, top3=())
    return LanguagePrediction(
        p_pt=p_pt,
        top1_lang=pairs[0][0],
        top1_prob=pairs[0][1],
        top3=tuple(pairs[:TOP_N]),
    )


def model_input(text: str) -> str:
    """Texto exatamente como o fastText o recebe: o texto limpo em minúsculas.

    O `lid.176.bin` erra muito em textos todos em maiúsculas, comuns em títulos
    do YouTube. "OS MELHORES PROBIÓTICOS NATURAIS!" sai como espanhol, com P(pt)
    de 0.026; em minúsculas, sai como português. Para reproduzir uma predição a
    partir de `cleaned_text`, use `model_input(cleaned_text)`.
    """
    return text.lower()


def _native_model_path(path: Path) -> str | bytes:
    """Caminho do modelo no formato que o fastText (C++) consegue abrir.

    O fastText abre o arquivo com `std::ifstream` e um caminho de bytes. No
    Windows esses bytes são lidos na code page ANSI, não em UTF-8, então um
    caminho com acentos (ex.: "IC - Desinformação") falha se passado como str.
    Passamos o caminho já codificado na code page ANSI e, se ele tiver
    caracteres fora dela, o nome curto 8.3 do Windows, que é só ASCII.
    """
    text = str(path)
    if os.name != "nt" or text.isascii():
        return text
    try:
        return text.encode("mbcs", errors="strict")
    except UnicodeEncodeError:
        pass
    import ctypes

    buffer = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.kernel32.GetShortPathNameW(text, buffer, len(buffer)) and buffer.value.isascii():
        return buffer.value
    raise OSError(
        f"O fastText não consegue abrir {path} no Windows (caracteres fora da code page ANSI). "
        "Mova o modelo para um caminho só com caracteres ASCII e ajuste `model_path`."
    )


class FastTextLanguageIdentifier:
    """Envolve o modelo do fastText. Texto vazio não tem predição (None). O
    texto vai ao modelo em minúsculas (`model_input`)."""

    def __init__(self, model_path: Path) -> None:
        model_path = Path(model_path)
        if not model_path.is_file():
            raise FileNotFoundError(
                f"Modelo do fastText não encontrado em {model_path}. Baixe o lid.176.bin oficial "
                f"de {MODEL_URL} e ajuste `model_path` na config."
            )
        import fasttext  # import tardio: os testes de unidade não precisam do pacote

        self._model = fasttext.load_model(_native_model_path(model_path.resolve()))

    def predict(self, text: str) -> LanguagePrediction | None:
        if not text:
            return None
        if "\n" in text:
            raise ValueError("O fastText processa uma linha por vez; limpe o texto antes (clean_text).")
        labels, probs = self._model.predict(model_input(text), k=-1, threshold=0.0, on_unicode_error="replace")
        return parse_prediction(labels, probs)
