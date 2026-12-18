#!/usr/bin/env python3
"""Análise temporal da coleta: vídeos, canais novos e engajamento por mês.

Gera, em output_dir, as séries (CSV) e os gráficos (PNG) gerais e por query, nos
recortes bruto, pré-filtro de idioma e pré-filtro de idioma + filtro de contexto.
A lógica vive em ytcollector.temporal.

Uso:
    uv run --group analysis python scripts/temporal_analysis.py --config analysis/configs/analise_temporal.yaml
"""

from ytcollector.temporal.pipeline import main

if __name__ == "__main__":
    main()
