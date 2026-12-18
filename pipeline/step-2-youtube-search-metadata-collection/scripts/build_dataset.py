#!/usr/bin/env python3
"""Constrói o dataset derivado (Parquet) de uma coleta a partir do raw e do ledger.

A lógica vive em `ytcollector.dataset`. Uso:
    uv run python scripts/build_dataset.py --config configs/coleta_v2.yaml
"""

from ytcollector.dataset import main

if __name__ == "__main__":
    main()
