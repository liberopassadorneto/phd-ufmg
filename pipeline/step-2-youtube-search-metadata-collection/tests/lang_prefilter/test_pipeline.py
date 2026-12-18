"""Teste de ponta a ponta do pipeline com um identificador falso (sem o modelo)."""

import json
from dataclasses import replace
from datetime import datetime, timezone

import pandas as pd
import pyarrow.parquet as pq
import pytest

from ytcollector.lang_prefilter import MODULE_VERSION
from ytcollector.lang_prefilter.config import PrefilterConfig, SampleConfig
from ytcollector.lang_prefilter.lid import LanguagePrediction
from ytcollector.lang_prefilter.pipeline import (
    OUTPUT_SCHEMA,
    PrefilterInputError,
    run_prefilter,
    write_manifest,
    write_sample,
)


class FakeIdentifier:
    """Português se o texto tiver "você", espanhol se tiver "usted", senão inglês."""

    def __init__(self):
        self.calls = []

    def predict(self, text):
        self.calls.append(text)
        if not text:
            return None
        if "você" in text:
            return LanguagePrediction(0.95, "pt", 0.95, (("pt", 0.95), ("gl", 0.03), ("es", 0.02)))
        if "usted" in text:
            return LanguagePrediction(0.10, "es", 0.85, (("es", 0.85), ("pt", 0.10), ("gl", 0.05)))
        return LanguagePrediction(0.0, "en", 0.99, (("en", 0.99), ("de", 0.005), ("fr", 0.005)))


VIDEOS = [
    # A: metadado pt, texto em inglês
    dict(video_id="a", title="How Ozempic works for weight loss", description="", default_language="pt-BR",
         default_audio_language=None, collection_format="rv"),
    # B: pt no top-1
    dict(video_id="b", title="O que você precisa saber sobre Ozempic", description="Explicação completa",
         default_language="en", default_audio_language="en", collection_format="shorts"),
    # B: pt fora do top-1, acima do limiar
    dict(video_id="b2", title="Lo que usted debe saber sobre Ozempic", description="",
         default_language=None, default_audio_language=None, collection_format="shorts"),
    # C: texto vazio depois da limpeza
    dict(video_id="c", title="🔥🔥", description="https://x.com\n#ozempic #wegovy", default_language="en",
         default_audio_language="en", collection_format="shorts"),
    # descartado: inglês, metadado ausente
    dict(video_id="d", title="Ozempic side effects explained by a doctor", description="Watch until the end",
         default_language=None, default_audio_language=None, collection_format="rv"),
]


@pytest.fixture
def config(tmp_path):
    input_path = tmp_path / "videos.parquet"
    pd.DataFrame(VIDEOS).to_parquet(input_path, index=False)
    return PrefilterConfig(
        input_path=input_path,
        output_dir=tmp_path / "prefilter" / "output",
        model_path=tmp_path / "fake.bin",
        limiar_pt=0.05,
        min_chars=20,
        batch_size=2,  # força vários lotes
        sample=SampleConfig(size_per_stratum=2, seed=1),
    )


def test_pipeline_writes_all_videos_with_decisions(config):
    identifier = FakeIdentifier()
    summary = run_prefilter(config, identifier, model_sha256="fakesha")

    table = pq.read_table(config.output_path)
    assert table.schema.equals(OUTPUT_SCHEMA)
    df = table.to_pandas().set_index("video_id")
    assert sorted(df.index) == ["a", "b", "b2", "c", "d"]
    assert df["decision"].to_dict() == {"a": "keep", "b": "keep", "b2": "keep", "c": "keep", "d": "discard"}

    assert df.loc["a", "keep_by_metadata"] and not df.loc["a", "keep_by_fasttext"]
    assert df.loc["b2", "keep_by_fasttext"] and df.loc["b2", "top1_lang"] == "es"
    assert df.loc["b2", "p_pt"] == pytest.approx(0.10)
    assert df.loc["c", "cleaned_text"] == "" and df.loc["c", "cleaned_len"] == 0
    assert pd.isna(df.loc["c", "p_pt"]) and df.loc["c", "keep_by_short_text"]
    assert [item["lang"] for item in df.loc["d", "top3"]] == ["en", "de", "fr"]

    # Proveniência em cada linha.
    assert set(df["config_hash"]) == {config.config_hash()}
    assert set(df["model_sha256"]) == {"fakesha"}
    assert set(df["module_version"]) == {MODULE_VERSION}

    # O fastText nunca recebe texto vazio nem com quebra de linha.
    assert "" not in identifier.calls and all("\n" not in t for t in identifier.calls)
    assert not config.output_path.with_name(config.output_path.name + ".tmp").exists()
    assert not config.kept_ids_path.with_name(config.kept_ids_path.name + ".tmp").exists()

    assert (summary.total, summary.kept, summary.discarded) == (5, 4, 1)
    counts = summary.to_dict()
    assert counts["kept_by_condition"] == {"A_metadata": 1, "B_fasttext": 2, "C_short_text": 1}
    assert counts["discarded_top1_lang"] == {"en": 1}
    # Entrada da v1 (`collection_format`): o formato vai para a coluna `format`.
    assert counts["by_format"] == {"rv": {"keep": 1, "discard": 1}, "shorts": {"keep": 3, "discard": 0}}
    assert df["format"].to_dict() == {"a": "rv", "b": "shorts", "b2": "shorts", "c": "shorts", "d": "rv"}

    languages = counts["language_metadata"]
    assert set(languages) == {"default_audio_language", "default_language"}
    assert languages["default_language"]["total"] == {"(ausente)": 2, "en": 2, "pt-BR": 1}
    assert languages["default_audio_language"]["total"] == {"(ausente)": 3, "en": 2}
    assert languages["default_language"]["by_decision"] == {
        "discard": {"(ausente)": 1},
        "keep": {"en": 2, "(ausente)": 1, "pt-BR": 1},
    }
    assert languages["default_audio_language"]["by_format"] == {
        "rv": {"(ausente)": 2},
        "shorts": {"en": 2, "(ausente)": 1},
    }


def test_pipeline_reads_v2_format_column(config):
    v2 = [{k: v for k, v in video.items() if k != "collection_format"} for video in VIDEOS]
    for video, fmt in zip(v2, ["rv", "short", "short", "unknown", "rv"]):
        video["format"] = fmt
    pd.DataFrame(v2).to_parquet(config.input_path, index=False)
    summary = run_prefilter(config, FakeIdentifier(), model_sha256="fakesha")
    counts = summary.to_dict()
    assert counts["by_format"] == {
        "rv": {"keep": 1, "discard": 1},
        "short": {"keep": 2, "discard": 0},
        "unknown": {"keep": 1, "discard": 0},
    }
    assert set(counts["language_metadata"]["default_language"]["by_format"]) == {"rv", "short", "unknown"}


def test_kept_ids_file_has_only_the_kept_video_ids(config):
    summary = run_prefilter(config, FakeIdentifier(), model_sha256="fakesha")

    kept = pq.read_table(config.kept_ids_path)
    assert kept.column_names == ["video_id"]
    # Mesmos vídeos e mesma ordem da saída completa, filtrada por decision == keep.
    full = pq.read_table(config.output_path).to_pandas()
    assert kept.column("video_id").to_pylist() == full.loc[full["decision"] == "keep", "video_id"].tolist()
    assert kept.column("video_id").to_pylist() == ["a", "b", "b2", "c"]
    assert kept.num_rows == summary.kept

    # Proveniência nos metadados do arquivo, não em colunas.
    metadata = {k.decode(): v.decode() for k, v in kept.schema.metadata.items()}
    assert metadata["config_hash"] == config.config_hash()
    assert metadata["model_sha256"] == "fakesha"
    assert metadata["module_version"] == MODULE_VERSION


def test_kept_ids_file_is_valid_when_nothing_is_kept(config):
    only_discards = [VIDEOS[-1], {**VIDEOS[-1], "video_id": "d2"}]
    pd.DataFrame(only_discards).to_parquet(config.input_path, index=False)
    summary = run_prefilter(config, FakeIdentifier(), model_sha256="fakesha")
    assert summary.kept == 0
    kept = pq.read_table(config.kept_ids_path)
    assert kept.column_names == ["video_id"] and kept.num_rows == 0


def test_sample_and_manifest(config, tmp_path):
    summary = run_prefilter(config, FakeIdentifier(), model_sha256="fakesha")
    sample_path = write_sample(config)
    sample = pd.read_csv(sample_path, encoding="utf-8-sig")
    assert sample["decision"].value_counts().to_dict() == {"keep": 2, "discard": 1}
    assert sample["video_url"].str.startswith("https://www.youtube.com/watch?v=").all()
    # Rodar de novo dá a mesma amostra.
    again = pd.read_csv(write_sample(config), encoding="utf-8-sig")
    assert again["video_id"].tolist() == sample["video_id"].tolist()

    config_file = tmp_path / "cfg.yaml"
    config_file.write_text("limiar_pt: 0.05\n", encoding="utf-8")
    path = write_manifest(
        config,
        config_path=config_file,
        summary=summary,
        model_sha256="fakesha",
        sample_path=sample_path,
        started_at=datetime.now(timezone.utc),
        elapsed_seconds=1.0,
    )
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert manifest["config_hash"] == config.config_hash()
    assert manifest["module_version"] == MODULE_VERSION
    assert manifest["summary"]["total"] == 5
    assert "language_metadata" in manifest["summary"]

    # Tudo o que a pré-filtragem grava fica na pasta de saída, e só lá.
    assert sorted(p.name for p in config.output_dir.iterdir()) == [
        "kept_video_ids.parquet",
        "language_prefilter.parquet",
        "manifest.json",
        "sample.csv",
    ]
    assert manifest["output"]["kept_ids"] == str(config.kept_ids_path)
    assert {path, sample_path, config.output_path} == {
        config.manifest_path,
        config.sample_path,
        config.output_path,
    }
    assert all(p.parent == config.output_dir for p in (path, sample_path, config.output_path))


def test_disabled_sample_removes_stale_file(config):
    run_prefilter(config, FakeIdentifier(), model_sha256="fakesha")
    write_sample(config)
    assert config.sample_path.exists()
    disabled = replace(config, sample=SampleConfig(size_per_stratum=0))
    assert write_sample(disabled) is None
    assert not config.sample_path.exists()


def test_duplicate_video_ids_abort_without_output(config):
    pd.DataFrame(VIDEOS + [VIDEOS[0]]).to_parquet(config.input_path, index=False)
    with pytest.raises(PrefilterInputError, match="duplicado"):
        run_prefilter(config, FakeIdentifier(), model_sha256="fakesha")
    assert not config.output_path.exists()
    assert not config.kept_ids_path.exists()
    assert list(config.output_dir.iterdir()) == []  # nenhum temporário sobrou


def test_missing_input_gives_clear_error(config):
    config.input_path.unlink()
    with pytest.raises(PrefilterInputError, match="build_dataset"):
        run_prefilter(config, FakeIdentifier(), model_sha256="fakesha")


def test_missing_required_column(config):
    pd.DataFrame(VIDEOS).drop(columns=["default_audio_language"]).to_parquet(config.input_path, index=False)
    with pytest.raises(PrefilterInputError, match="default_audio_language"):
        run_prefilter(config, FakeIdentifier(), model_sha256="fakesha")
