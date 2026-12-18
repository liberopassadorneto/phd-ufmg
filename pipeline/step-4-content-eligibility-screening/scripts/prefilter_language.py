#!/usr/bin/env python3
"""Pré-filtragem de idioma do corpus (título + descrição + metadados).

Lê o derived/videos.parquet do passo 2 (gerado pelo scripts/build_dataset.py de
lá) e grava, em
prefilter/output/, um Parquet com TODOS os vídeos marcados como keep/discard,
uma amostra para auditoria e um manifest. A lógica vive em
lang_prefilter.

Uso:
    uv run python scripts/prefilter_language.py --config prefilter/configs/prefiltro_idioma.yaml
"""

from lang_prefilter.pipeline import main

if __name__ == "__main__":
    main()
