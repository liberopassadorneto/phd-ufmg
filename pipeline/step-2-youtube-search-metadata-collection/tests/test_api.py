import json

import pytest
from googleapiclient.errors import HttpError

from ytcollector import api as api_mod
from ytcollector.api import ApiKeysUnusableError, YouTubeAPIManager


class _Resp(dict):
    def __init__(self, status: int):
        super().__init__()
        self.status = status
        self.reason = ""


def _http_error(status: int, reason: str, message: str) -> HttpError:
    body = {"error": {"message": message, "errors": [{"reason": reason}]}}
    return HttpError(_Resp(status), json.dumps(body).encode())


class _Request:
    methodId = "youtube.search.list"

    def __init__(self, outcome):
        self.outcome = outcome

    def execute(self):
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


@pytest.fixture
def manager_factory(monkeypatch):
    # O "cliente" é a própria chave; o comportamento de cada chave vem de `outcomes`.
    monkeypatch.setattr(api_mod, "build", lambda *a, developerKey, **k: developerKey)
    sleeps = []
    monkeypatch.setattr(api_mod.time, "sleep", sleeps.append)

    def make(outcomes: dict):
        manager = YouTubeAPIManager(list(outcomes), try_again_timeout=0)
        calls = []

        def method(client, **kwargs):
            calls.append(client)
            outcome = outcomes[client]
            return _Request(outcome() if callable(outcome) else outcome)

        return manager, method, calls, sleeps

    return make


def _suspended(key):
    return _http_error(403, "forbidden", f"Permission denied: Consumer 'api_key:{key}' has been suspended.")


def test_suspended_key_rotates_and_leaves_rotation(manager_factory, caplog):
    manager, method, calls, sleeps = manager_factory({"k1": _suspended("k1"), "k2": {"items": [1]}})
    assert manager.make_api_request(method, q="x") == {"items": [1]}
    assert calls == ["k1", "k2"]
    assert manager.unusable_keys == {0}
    assert "k1" not in caplog.text  # a chave não vaza no log

    # Depois da espera da quota, a rotação recomeça pela primeira chave utilizável.
    manager.youtube = manager._next_client()
    assert manager.current_key_index == 1
    assert len(sleeps) == 1


def test_all_keys_unusable_raises(manager_factory):
    manager, method, _, _ = manager_factory({"k1": _suspended("k1"), "k2": _suspended("k2")})
    with pytest.raises(ApiKeysUnusableError):
        manager.make_api_request(method, q="x")


def test_unknown_403_on_search_tries_next_key(manager_factory):
    forbidden = _http_error(403, "forbidden", "The request is not properly authorized.")
    manager, method, calls, _ = manager_factory({"k1": forbidden, "k2": {"items": []}})
    assert manager.make_api_request(method, q="x") == {"items": []}
    assert calls == ["k1", "k2"]
    assert manager.unusable_keys == set()


def test_403_on_item_scoped_method_still_skips(manager_factory):
    forbidden = _http_error(403, "forbidden", "The request is not properly authorized.")
    manager, method, calls, _ = manager_factory({"k1": forbidden, "k2": {"items": []}})
    _Request.methodId = "youtube.commentThreads.list"
    try:
        assert manager.make_api_request(method, videoId="v") is None
    finally:
        _Request.methodId = "youtube.search.list"
    assert calls == ["k1"]
