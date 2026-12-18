#!/usr/bin/env python3
"""Exporta uma coleta para o PostgreSQL compartilhado do pipeline do doutorado.

A lógica vive em `ytcollector.db_export`. Uso:
    uv run --group db python scripts/export_to_db.py --config configs/coleta_v2.yaml --dry-run
    uv run --group db python scripts/export_to_db.py --config configs/coleta_v2.yaml
"""

import sys

from ytcollector.db_export import main

if __name__ == "__main__":
    sys.exit(main())
