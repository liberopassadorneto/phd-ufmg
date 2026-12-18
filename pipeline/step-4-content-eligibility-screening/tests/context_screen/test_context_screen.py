import csv
import json

import pytest

from ytcollector.config import ConfigError
from context_screen.pipeline import load_screen_config, prepare_transcript, read_transcript, run, srt_to_text

_BASE = """
collection_config: configs/coleta_v2.yaml
videos_path: v.parquet
channels_path: c.parquet
windows_path: w.parquet
language_prefilter_path: p.parquet
output_dir: out
context_filter:
  ignore_urls: true
  fuzzy:
    exclude_queries: [Extensior]
  variants:
    Mounjaro: [monjaro]
"""

_SCREEN = """
base_context_config: {base}
collection_terms: [Ozempic, Mounjaro, Extensior]
extra_terms:
  caneta emagrecedora: [canetas emagrecedoras, caneta pra emagrecer]
"""


@pytest.fixture
def config_path(tmp_path):
    base = tmp_path / "analise_temporal.yaml"
    base.write_text(_BASE, encoding="utf-8")
    path = tmp_path / "filtro_contexto.yaml"
    path.write_text(_SCREEN.format(base=base.as_posix()), encoding="utf-8")
    return path


def test_config_merges_base_variants_and_extra_terms(config_path):
    config = load_screen_config(config_path)
    assert config.terms == ("Ozempic", "Mounjaro", "Extensior", "caneta emagrecedora")
    assert config.context_filter.variants["Mounjaro"] == ("monjaro",)
    assert config.context_filter.variants["caneta emagrecedora"] == ("canetas emagrecedoras", "caneta pra emagrecer")
    assert config.context_filter.fuzzy.exclude_queries == ("Extensior",)


def test_config_rejects_repeated_terms(tmp_path, config_path):
    text = config_path.read_text(encoding="utf-8").replace("caneta emagrecedora:", "ozempic:")
    config_path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match="repetidos"):
        load_screen_config(config_path)


def test_prepare_transcript_keeps_urls_and_collapses_spaces():
    prepared = prepare_transcript("Entra no  ozempic.com.br\n\ne usa a CANETA   emagrecedora")
    assert prepared.text == "entra no ozempic.com.br e usa a caneta emagrecedora"


def test_run_checks_both_sources_for_every_video(tmp_path, config_path):
    meta = [
        # só metadados (hashtag), fala de outro assunto
        {"video_id": "a", "title": "Receita fit #ozempic", "description": "", "tags": [], "has_query_in_metadata": True},
        # só transcrição, com erro de transcrição (fuzzy) e frase do dicionário
        {"video_id": "b", "title": "Emagreci 10 kg", "description": "", "tags": ["dieta"], "has_query_in_metadata": False},
        # nenhum dos dois
        {"video_id": "c", "title": "Treino de perna", "description": "", "tags": [], "has_query_in_metadata": False},
        # sem transcrição
        {"video_id": "d", "title": "Mounjaro chegou", "description": "", "tags": [], "has_query_in_metadata": True},
    ]
    meta_path = tmp_path / "meta.jsonl"
    meta_path.write_text("\n".join(json.dumps(m) for m in meta), encoding="utf-8")
    tx = tmp_path / "tx"
    tx.mkdir()
    (tx / "a.txt").write_text("hoje vou fazer um bolo de cenoura", encoding="utf-8")
    (tx / "b.txt").write_text("eu tomei o ozempi e depois as canetas emagrecedoras, o ozempi", encoding="utf-8")
    (tx / "c.txt").write_text("", encoding="utf-8")

    summary = run(load_screen_config(config_path), meta_path, tx, tmp_path / "out")

    with (tmp_path / "out" / "triagem.csv").open(encoding="utf-8") as fh:
        rows = {r["video_id"]: r for r in csv.DictReader(fh)}
    assert "description" not in rows["a"] and rows["a"]["title"] == "Receita fit #ozempic"
    assert (rows["a"]["meta_match"], rows["a"]["tx_match"]) == ("True", "False")
    assert rows["b"]["tx_termos"] == "Ozempic;caneta emagrecedora"
    assert rows["b"]["tx_evidencias"] == "Ozempic: ozempi~×2 | caneta emagrecedora: canetas emagrecedoras*×1"
    assert rows["b"]["tx_so_fuzzy"] == "False"
    assert rows["c"]["tx_status"] == "vazia"
    assert rows["d"]["tx_status"] == "sem_transcricao" and rows["d"]["tx_match"] == ""

    assert summary["com_transcricao"] == 3
    assert summary["metadados_x_transcricao"] == {
        "meta=True|tx=True": 0,
        "meta=True|tx=False": 1,
        "meta=False|tx=True": 1,
        "meta=False|tx=False": 1,
    }
    assert summary["passa_meta_ou_tx"] == 2 and summary["passa_meta_e_tx"] == 0 and summary["passa_tx"] == 1
    assert summary["conferencia_has_query_in_metadata"]["divergencias"] == 0


def test_srt_to_text_drops_numbers_times_tags_and_repeated_lines():
    srt = (
        "\ufeff1\n00:00:00,040 --> 00:00:05,680\nTô usando o <i>Ozempic</i>\n\n"
        "2\n00:00:02,720 --> 00:00:08,320\nTô usando o Ozempic\nhá seis semanas\n\n"
        "3\n00:00:05,680 --> 00:00:11,000\n10 quilos a menos\n"
    )
    assert srt_to_text(srt) == "Tô usando o Ozempic há seis semanas 10 quilos a menos"


def test_read_transcript_prefers_txt_then_srt(tmp_path):
    (tmp_path / "a.txt").write_text("texto do whisper", encoding="utf-8")
    (tmp_path / "a.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nlegenda\n", encoding="utf-8")
    (tmp_path / "b.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nlegenda\n", encoding="utf-8")
    assert read_transcript(tmp_path, "a") == "texto do whisper"
    assert read_transcript(tmp_path, "b") == "legenda"
    assert read_transcript(tmp_path, "c") is None
