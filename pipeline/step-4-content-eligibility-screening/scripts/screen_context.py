#!/usr/bin/env python3
"""Filtro de contexto em duas fontes (metadados e transcrição), piloto.

Verifica, em todos os vídeos, se algum termo do dicionário aparece nos metadados
e na transcrição, e grava as evidências de cada fonte. A lógica vive em
context_screen.pipeline.

Uso:
    uv run python scripts/screen_context.py \
        --config context/configs/filtro_contexto.yaml \
        --metadata context/input/metadados.jsonl \
        --transcripts context/input/transcricoes \
        --out context/output
"""

from context_screen.pipeline import main

if __name__ == "__main__":
    main()
