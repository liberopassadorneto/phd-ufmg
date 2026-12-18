"""Amostragem determinística da saída, para auditoria manual.

Cada vídeo recebe uma chave pseudoaleatória `sha256("<seed>:<video_id>")`. Em
cada estrato (por padrão, `decision`), a amostra são os `size_per_stratum`
vídeos de menor chave. Por isso a amostra:

- é a mesma a cada execução com a mesma seed e os mesmos vídeos, qualquer que
  seja a ordem das linhas na entrada;
- muda pouco quando o corpus cresce: um vídeo novo só entra se sua chave for
  menor que a de algum vídeo já sorteado no estrato.
"""

from __future__ import annotations

import hashlib
from typing import Sequence

import pandas as pd

_KEY_COLUMN = "_sample_key"


def sample_key(video_id: str, seed: int) -> str:
    return hashlib.sha256(f"{seed}:{video_id}".encode("utf-8")).hexdigest()


def deterministic_sample(
    df: pd.DataFrame,
    *,
    size_per_stratum: int,
    seed: int,
    strata: Sequence[str] = ("decision",),
) -> pd.DataFrame:
    """Até `size_per_stratum` linhas de cada estrato, ordenadas por estrato e
    chave de amostragem. Requer a coluna `video_id` e as colunas de `strata`."""
    if size_per_stratum <= 0 or df.empty:
        return df.iloc[0:0].copy()
    strata = list(strata)
    keyed = df.assign(**{_KEY_COLUMN: df["video_id"].map(lambda vid: sample_key(str(vid), seed))})
    keyed = keyed.sort_values([*strata, _KEY_COLUMN], kind="mergesort")
    if strata:
        keyed = keyed.groupby(strata, sort=False, dropna=False).head(size_per_stratum)
    else:
        keyed = keyed.head(size_per_stratum)
    return keyed.drop(columns=_KEY_COLUMN).reset_index(drop=True)
