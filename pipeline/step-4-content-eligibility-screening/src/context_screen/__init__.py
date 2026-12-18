"""Filtro de contexto (tema) em duas fontes: metadados e transcrição. Piloto.

Verifica, em todos os vídeos, se algum termo do dicionário aparece nos metadados
(título + descrição + tags) e na transcrição, e grava as evidências de cada fonte.
A lógica está em `pipeline.py`. O README do passo 4 descreve as entradas, as
saídas e o estado do piloto.

Uso:
    uv run python scripts/screen_context.py --config context/configs/filtro_contexto.yaml \
        --metadata context/input/metadados.jsonl --transcripts context/input/transcricoes \
        --out context/output
"""
