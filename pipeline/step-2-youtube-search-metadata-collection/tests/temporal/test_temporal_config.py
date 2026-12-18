from pathlib import Path

import pytest

from ytcollector.config import ConfigError, load_config
from ytcollector.temporal.config import check_queries, load_temporal_config, parse_temporal_config

REPO_ROOT = Path(__file__).resolve().parents[2]
PATHS = {
    "collection_config": "c.yaml",
    "videos_path": "v.parquet",
    "channels_path": "ch.parquet",
    "windows_path": "w.parquet",
    "language_prefilter_path": "p.parquet",
    "output_dir": "out",
}


def test_repository_config_loads_and_matches_collection_queries():
    config = load_temporal_config(REPO_ROOT / "analysis" / "configs" / "analise_temporal.yaml")
    collection = load_config(REPO_ROOT / config.collection_config)
    check_queries(config, [q.term for q in collection.queries])
    assert config.context_filter.fuzzy.excludes("extensior")


def test_paths_are_required():
    raw = dict(PATHS)
    del raw["videos_path"]
    with pytest.raises(ConfigError, match="videos_path"):
        parse_temporal_config(raw)


@pytest.mark.parametrize(
    "extra",
    [
        {"input": "x"},
        {"context_filter": {"fuzy": {}}},
        {"context_filter": {"fuzzy": {"max_distance": 1}}},
        {"context_filter": {"variants": {"Ozempic": "ozempik"}}},
        {"context_filter": {"ignore_urls": "sim"}},
    ],
)
def test_invalid_config_aborts(extra):
    with pytest.raises(ConfigError):
        parse_temporal_config({**PATHS, **extra})


def test_unknown_query_in_variants_or_exclusions_aborts():
    config = parse_temporal_config({**PATHS, "context_filter": {"variants": {"Ozenpic": ["x"]}}})
    with pytest.raises(ConfigError, match="Ozenpic"):
        check_queries(config, ["Ozempic"])
    config = parse_temporal_config({**PATHS, "context_filter": {"fuzzy": {"exclude_queries": ["Foo"]}}})
    with pytest.raises(ConfigError, match="Foo"):
        check_queries(config, ["Ozempic"])
    ok = parse_temporal_config({**PATHS, "context_filter": {"variants": {"ozempic": ["ozempik"]}}})
    check_queries(ok, ["Ozempic"])  # sem diferenciar maiúsculas
