"""resolve._pypi caching: a failed or corrupt cache entry must not stick."""

import json
import os

import pytest

import resolve


class FakeResponse:
    def __init__(self, payload):
        self._payload = json.dumps(payload).encode()

    def read(self, *args):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(resolve, "CACHE", str(tmp_path))
    return tmp_path


def test_network_failure_is_not_cached(cache, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("network down")

    monkeypatch.setattr(resolve.urllib.request, "urlopen", boom)

    assert resolve._pypi("requests") == {}
    assert list(cache.iterdir()) == [], "a failed lookup must leave no cache entry"


def test_a_later_success_after_a_failure_still_resolves(cache, monkeypatch):
    monkeypatch.setattr(
        resolve.urllib.request, "urlopen", lambda *a, **k: FakeResponse({"info": {"version": "2.31.0"}})
    )
    monkeypatch.setattr(resolve.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
    assert resolve._pypi("requests") == {}

    monkeypatch.setattr(
        resolve.urllib.request, "urlopen", lambda *a, **k: FakeResponse({"info": {"version": "2.31.0"}})
    )
    assert resolve._pypi("requests") == {"info": {"version": "2.31.0"}}
    assert os.path.exists(os.path.join(str(cache), "pypi-requests.json"))


def test_a_corrupt_cache_file_is_a_miss(cache, monkeypatch):
    path = cache / "pypi-flask.json"
    path.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(
        resolve.urllib.request, "urlopen", lambda *a, **k: FakeResponse({"info": {"version": "3.0.0"}})
    )

    assert resolve._pypi("flask") == {"info": {"version": "3.0.0"}}
    assert json.loads(path.read_text(encoding="utf-8")) == {"info": {"version": "3.0.0"}}


def test_a_cached_success_is_reused_without_the_network(cache, monkeypatch):
    path = cache / "pypi-httpx.json"
    path.write_text(json.dumps({"info": {"version": "0.27.0"}}), encoding="utf-8")

    def boom(*args, **kwargs):
        raise AssertionError("cache hit must not hit the network")

    monkeypatch.setattr(resolve.urllib.request, "urlopen", boom)
    assert resolve._pypi("httpx") == {"info": {"version": "0.27.0"}}


def test_a_failed_release_lookup_is_not_cached(cache, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("network down")

    monkeypatch.setattr(resolve.urllib.request, "urlopen", boom)

    assert resolve.requires("requests", "2.31.0") == []
    assert list(cache.iterdir()) == [], "a failed lookup must leave no cache entry"

    monkeypatch.setattr(
        resolve.urllib.request,
        "urlopen",
        lambda *a, **k: FakeResponse({"info": {"requires_dist": ["urllib3>=1.21.1"]}}),
    )
    assert resolve.requires("requests", "2.31.0") == ["urllib3>=1.21.1"]


def test_a_corrupt_release_cache_file_is_a_miss(cache, monkeypatch):
    path = cache / "pypi-requests-2.31.0.json"
    path.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(
        resolve.urllib.request,
        "urlopen",
        lambda *a, **k: FakeResponse({"info": {"requires_dist": ["urllib3>=1.21.1"]}}),
    )

    assert resolve.requires("requests", "2.31.0") == ["urllib3>=1.21.1"]
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "info": {"requires_dist": ["urllib3>=1.21.1"]}
    }
