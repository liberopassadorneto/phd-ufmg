from pathlib import Path

import pytest

from ytcollector.config import ConfigError
from ytcollector.lang_prefilter.config import (
    DEFAULT_LIMIAR_PT,
    DEFAULT_MIN_CHARS,
    load_prefilter_config,
    parse_prefilter_config,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_defaults():
    config = parse_prefilter_config({})
    assert config.limiar_pt == DEFAULT_LIMIAR_PT
    assert config.min_chars == DEFAULT_MIN_CHARS
    assert config.boilerplate_patterns  # lista padrão não vazia


def test_repository_config_loads():
    config = load_prefilter_config(REPO_ROOT / "prefilter" / "configs" / "prefiltro_idioma.yaml")
    assert 0.0 <= config.limiar_pt <= 1.0
    assert config.sample.strata == ("decision",)


def test_outputs_live_in_their_own_folder_apart_from_the_collection():
    config = parse_prefilter_config({})
    assert config.output_dir == Path("prefilter/output")
    for path in (config.output_path, config.kept_ids_path, config.manifest_path, config.sample_path):
        assert path.parent == config.output_dir
        assert "derived" not in path.parts and "runs" not in path.parts
    custom = parse_prefilter_config({"output_dir": "outra/pasta"})
    assert custom.manifest_path == Path("outra/pasta/manifest.json")


@pytest.mark.parametrize(
    "raw",
    [
        {"limiar": 0.3},  # erro de digitação
        {"limiar_pt": 1.5},
        {"limiar_pt": -0.1},
        {"limiar_pt": "0.3"},
        {"limiar_pt": True},
        {"min_chars": -1},
        {"min_chars": 2.5},
        {"batch_size": 0},
        {"boilerplate_patterns": ["("]},
        {"boilerplate_patterns": "inscreva-se"},
        {"sample": {"strata": ["title"]}},
        {"sample": {"tamanho": 10}},
        # Chaves antigas: as saídas agora ficam todas em `output_dir`.
        {"output_path": "derived/language_prefilter.parquet"},
        {"sample": {"output_path": "derived/language_prefilter_sample.csv"}},
    ],
)
def test_invalid_configs_are_rejected(raw):
    with pytest.raises(ConfigError):
        parse_prefilter_config(raw)


def test_config_hash_depends_only_on_decision_params():
    base = parse_prefilter_config({})
    assert base.config_hash() == parse_prefilter_config({}).config_hash()
    assert base.config_hash() == parse_prefilter_config({"batch_size": 10, "output_dir": "outra/pasta"}).config_hash()
    assert base.config_hash() != parse_prefilter_config({"limiar_pt": 0.5}).config_hash()
    assert base.config_hash() != parse_prefilter_config({"min_chars": 5}).config_hash()
    assert base.config_hash() != parse_prefilter_config({"boilerplate_patterns": []}).config_hash()
