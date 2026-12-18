from datetime import date
from pathlib import Path

import pytest

from ytcollector.config import (
    DEFAULT_MAX_PAGES_COMPLETE,
    ConfigError,
    Query,
    load_config,
)

BASE = """\
collection_id: "coleta_v2"
data_dir: "coletas/v2"
region_code: "BR"
relevance_language: "pt"
end_date: "2026-10-01"
"""


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "cfg.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_queries_are_term_and_start_date_tuples(tmp_path):
    config = load_config(_write(tmp_path, BASE + 'queries:\n  - ["Ozempic", "2017-08-01"]\n  - [Mounjaro, 2021-12-01]\n'))
    assert config.queries == (Query("Ozempic", date(2017, 8, 1)), Query("Mounjaro", date(2021, 12, 1)))
    term, start = config.queries[0]  # é uma tupla
    assert (term, start) == ("Ozempic", date(2017, 8, 1))
    assert config.first_start_date == date(2017, 8, 1)
    assert config.order == "relevance"
    assert config.max_pages_complete == DEFAULT_MAX_PAGES_COMPLETE
    assert not config.reuse.enabled
    assert config.to_dict()["queries"] == [["Ozempic", "2017-08-01"], ["Mounjaro", "2021-12-01"]]


@pytest.mark.parametrize(
    ("queries", "message"),
    [
        ('queries: []\n', "lista não vazia"),
        ('queries:\n  - "Ozempic"\n', "par"),
        ('queries:\n  - ["Ozempic"]\n', "par"),
        ('queries:\n  - ["Ozempic", "2017-08-01", "x"]\n', "par"),
        ('queries:\n  - ["", "2017-08-01"]\n', "termo"),
        ('queries:\n  - ["Ozempic", "2017-13-01"]\n', "data ISO"),
        ('queries:\n  - ["Ozempic", "2026-10-01"]\n', "anterior ao end_date"),
        ('queries:\n  - ["Ozempic", "2017-08-01"]\n  - ["ozempic", "2018-01-01"]\n', "repete"),
    ],
)
def test_invalid_queries(tmp_path, queries, message):
    with pytest.raises(ConfigError, match=message):
        load_config(_write(tmp_path, BASE + queries))


@pytest.mark.parametrize("key", ["start_date: \"2017-08-01\"", "interval_type: monthly", "key_words: []"])
def test_v1_keys_are_rejected(tmp_path, key):
    with pytest.raises(ConfigError, match="v1"):
        load_config(_write(tmp_path, BASE + 'queries:\n  - ["Ozempic", "2017-08-01"]\n' + key + "\n"))


def test_unknown_key_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match="desconhecidas"):
        load_config(_write(tmp_path, BASE + 'queries:\n  - ["Ozempic", "2017-08-01"]\nquerys: []\n'))


def test_collection_id_is_required(tmp_path):
    text = BASE.replace('collection_id: "coleta_v2"\n', "") + 'queries:\n  - ["Ozempic", "2017-08-01"]\n'
    with pytest.raises(ConfigError, match="collection_id"):
        load_config(_write(tmp_path, text))


def test_reuse_and_truncation_blocks(tmp_path):
    text = BASE + (
        'queries:\n  - ["Ozempic", "2017-08-01"]\n'
        "monthly_truncation:\n  max_pages_complete: 6\n"
        "reuse:\n  v1_videos_parquet: v1.parquet\n  v1_processed_lists:\n    shorts: s.txt\n    rv: r.txt\n"
    )
    config = load_config(_write(tmp_path, text))
    assert config.max_pages_complete == 6
    assert config.reuse.v1_videos_parquet == Path("v1.parquet")
    assert config.reuse.v1_processed_lists == {"shorts": Path("s.txt"), "rv": Path("r.txt")}


def test_repository_configs_load():
    root = Path(__file__).resolve().parents[2]
    for name in ("coleta_v2.yaml", "exemplo.yaml", "coleta_teste.yaml"):
        assert load_config(root / "configs" / name).queries
