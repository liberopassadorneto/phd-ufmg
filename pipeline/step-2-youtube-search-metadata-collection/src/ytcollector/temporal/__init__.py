"""Análise temporal de uma coleta: vídeos, canais novos e engajamento por mês.

Três recortes: `raw` (todos os vídeos), `lang` (passaram no pré-filtro de
idioma) e `lang_context` (`lang` + filtro de contexto). O filtro de contexto
só serve às métricas: verifica, para cada par (vídeo, query que o achou), se o
termo da query aparece em título + descrição + tags.

Uso:
    uv run python scripts/temporal_analysis.py --config analysis/configs/analise_temporal.yaml
"""
