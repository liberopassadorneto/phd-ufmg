"""Regra de decisão da pré-filtragem.

Um vídeo é MANTIDO se qualquer uma das condições for verdadeira:

- (A) `default_language` ou `default_audio_language` é português (`pt` ou
  `pt-*`, ver `codes.is_portuguese_code`);
- (B) o fastText não está confiante de que o texto é de outro idioma:
  `P(pt) >= limiar_pt`;
- (C) o texto limpo ficou vazio ou mais curto que `min_chars`, curto demais
  para uma predição confiável. Sem evidência para descartar, o vídeo fica.

É DESCARTADO só se nenhuma das três for verdadeira.
"""

from __future__ import annotations

from dataclasses import dataclass

from ytcollector.lang_prefilter.codes import is_portuguese_code

KEEP = "keep"
DISCARD = "discard"


@dataclass(frozen=True)
class Decision:
    keep_by_metadata: bool
    keep_by_fasttext: bool
    keep_by_short_text: bool

    @property
    def keep(self) -> bool:
        return self.keep_by_metadata or self.keep_by_fasttext or self.keep_by_short_text

    @property
    def label(self) -> str:
        return KEEP if self.keep else DISCARD


def decide(
    *,
    default_language: object,
    default_audio_language: object,
    p_pt: float | None,
    cleaned_len: int,
    limiar_pt: float,
    min_chars: int,
) -> Decision:
    """Aplica as condições A, B e C. `p_pt` é None quando não houve predição
    (texto vazio); nesse caso B é falsa e C é verdadeira."""
    return Decision(
        keep_by_metadata=is_portuguese_code(default_language) or is_portuguese_code(default_audio_language),
        keep_by_fasttext=p_pt is not None and p_pt >= limiar_pt,
        keep_by_short_text=cleaned_len == 0 or cleaned_len < min_chars,
    )
