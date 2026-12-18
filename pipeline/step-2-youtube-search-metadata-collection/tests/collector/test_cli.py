"""A CLI de ponta a ponta com a API falsa: trava da coleta, execuções, seed
automático, manifest e status."""

import json
import logging
import signal

import pandas as pd
import pytest
from conftest import FakeAPI

from ytcollector import cli, state

CONFIG = """\
collection_id: "{collection_id}"
data_dir: "{data_dir}"
region_code: "BR"
relevance_language: "pt"
end_date: "2026-09-01"
queries:
  - ["A", "2026-08-01"]
reuse:
  v1_videos_parquet: "{parquet}"
"""


@pytest.fixture(autouse=True)
def _isolate_logging_and_signals():
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    saved = {name: signal.getsignal(getattr(signal, name)) for name in ("SIGTERM",) if hasattr(signal, name)}
    yield
    for handler in root.handlers:
        if handler not in handlers:
            handler.close()
    root.handlers[:] = handlers
    root.setLevel(level)
    for name, handler in saved.items():
        signal.signal(getattr(signal, name), handler)


@pytest.fixture
def setup(tmp_path, world, monkeypatch):
    world.add_search("A", "2026-08-01", "2026-09-01", ["v1", "s1", "old"])
    for vid in ("v1", "s1", "old"):
        world.add_video(vid, duration="PT10M" if vid == "v1" else "PT30S")
    parquet = tmp_path / "v1.parquet"
    pd.DataFrame({"video_id": ["old"], "collection_format": ["shorts"]}).to_parquet(parquet)
    data_dir = tmp_path / "coleta"

    def write_config(collection_id="coleta_v2", extra=""):
        path = tmp_path / "cfg.yaml"
        path.write_text(
            CONFIG.format(collection_id=collection_id, data_dir=data_dir.as_posix(), parquet=parquet.as_posix())
            + extra,
            encoding="utf-8",
        )
        return path

    http_calls = []

    def fake_check(vid, stats):
        http_calls.append(vid)
        return ("short" if vid.startswith("s") else "rv"), 200

    monkeypatch.setenv("YOUTUBE_API_KEYS", '["chave-de-teste"]')
    monkeypatch.setattr(cli, "YouTubeAPIManager", lambda keys, **kw: FakeAPI(world))
    monkeypatch.setattr("ytcollector.runner.check_short", fake_check)
    return write_config, data_dir, http_calls


def test_run_completes_and_writes_manifest_and_status(setup, capsys):
    write_config, data_dir, http_calls = setup
    config_path = write_config()
    cli.main(["run", "--config", str(config_path)])

    # Seed automático: "old" veio do cache da v1 e não fez GET.
    assert http_calls == ["s1"]
    assert state.load_classification_cache(data_dir) == {"old": "short"}

    executions = state.load_executions(data_dir)
    assert len(executions) == 1 and executions[0]["status"] == "completed"
    assert executions[0]["api_keys"]["count"] == 1 and "chave-de-teste" not in json.dumps(executions)

    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["parcial"] is False and manifest["totals"]["videos"] == 3
    assert manifest["config_sha256"] and manifest["collection"]["collection_id"] == "coleta_v2"

    status = json.loads((data_dir / "logs" / "status.json").read_text(encoding="utf-8"))
    assert status["status"] == "completed" and status["collection_id"] == "coleta_v2"

    cli.main(["status", "--config", str(config_path)])
    assert "CONCLUÍDA" in capsys.readouterr().out

    (data_dir / "manifest.json").unlink()
    cli.main(["manifest", "--config", str(config_path)])
    assert (data_dir / "manifest.json").is_file()


def test_collection_lock_and_config_change(setup):
    write_config, data_dir, _ = setup
    cli.main(["run", "--config", str(write_config())])

    changed = write_config(extra="monthly_truncation:\n  max_pages_complete: 5\n")
    with pytest.raises(SystemExit) as exc:
        cli.main(["run", "--config", str(changed)])
    assert exc.value.code == 1
    cli.main(["run", "--config", str(changed), "--allow-config-change"])
    assert state.load_executions(data_dir)[-1]["config_changed"] is True

    other = write_config(collection_id="outra")
    with pytest.raises(SystemExit) as exc:
        cli.main(["run", "--config", str(other)])
    assert exc.value.code == 1


def test_switching_to_comments_mode_is_not_a_config_change(setup):
    write_config, data_dir, _ = setup
    cli.main(["run", "--config", str(write_config())])
    comments = write_config(extra="comments_collection_mode: true\n# só um comentário no YAML\n")
    cli.main(["run", "--config", str(comments)])
    last = state.load_executions(data_dir)[-1]
    assert last["mode"] == "comments" and last["status"] == "completed" and last["config_changed"] is False
