"""Pré-filtragem de idioma do corpus.

Filtro barato e de alta sensibilidade (recall) baseado em título, descrição e
metadados: descarta só os vídeos que com segurança NÃO têm fala em português.
Falsos positivos são aceitáveis; descartar um vídeo em português é o erro a
minimizar. A regra de decisão está em `decision.py` e no README (seção
"Pré-filtragem de idioma").

Uso:
    uv run python scripts/prefilter_language.py --config prefilter/configs/prefiltro_idioma.yaml
"""

# Versão da lógica deste módulo (limpeza + regra de decisão + formato da saída).
# Vai em cada linha da saída (`module_version`). Suba-a sempre que uma mudança
# puder alterar o resultado para a mesma entrada e a mesma config.
MODULE_VERSION = "1.2.0"
