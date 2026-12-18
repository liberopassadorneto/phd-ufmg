import pytest

from ytcollector.config import ConfigError
from ytcollector.db_export import CONTEXT_RULE, ExportInputError, read_context_filter

_TEMPORAL_YAML = """
collection_config: configs/coleta_v2.yaml
videos_path: coletas/v2/derived/videos.parquet
channels_path: coletas/v2/derived/channels.parquet
windows_path: coletas/v2/derived/windows.parquet
language_prefilter_path: prefilter/output/language_prefilter.parquet
output_dir: analysis/output
context_filter:
  ignore_urls: true
  fuzzy:
    min_term_len: 6
    exclude_queries: [Wegovy]
  variants:
    {variant_query}: [ozempik]
"""


def _write(tmp_path, variant_query="Ozempic"):
    path = tmp_path / "analise_temporal.yaml"
    path.write_text(_TEMPORAL_YAML.format(variant_query=variant_query), encoding="utf-8")
    return path


def test_missing_context_config_is_an_input_error(tmp_path):
    with pytest.raises(ExportInputError, match="--context-config"):
        read_context_filter(tmp_path / "analise_temporal.yaml", ["Ozempic"])


def test_context_config_and_provenance(tmp_path):
    path = _write(tmp_path)
    context_filter, info = read_context_filter(path, ["Ozempic", "Wegovy"])
    assert context_filter.variants == {"Ozempic": ("ozempik",)}
    assert context_filter.fuzzy.exclude_queries == ("Wegovy",)
    assert info["rule"] == CONTEXT_RULE
    assert info["config_path"] == str(path)
    assert info["config"]["variants"] == {"Ozempic": ["ozempik"]}
    assert info["config"]["fuzzy"]["exclude_queries"] == ["Wegovy"]


def test_variants_for_a_query_outside_the_collection_are_rejected(tmp_path):
    path = _write(tmp_path, variant_query="Mounjaro")
    with pytest.raises(ConfigError, match="Mounjaro"):
        read_context_filter(path, ["Ozempic", "Wegovy"])
