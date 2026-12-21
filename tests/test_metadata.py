"""Metadata registry: cache keying and the provider rate gate (network stubbed)."""

import dataclasses
import json
import time
import urllib.error

from tkarcade import metadata as md


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, size=-1):
        return json.dumps(self._payload).encode()


def _stub(monkeypatch, payload=None, error=None):
    calls = []

    def fake_open(url, timeout=15):
        calls.append(url)
        if error is not None:
            raise error
        return _Resp(payload)

    monkeypatch.setattr("urllib.request.urlopen", fake_open)
    return calls


def _write_cache(provider, game_id, data, saved=None, target=None):
    path = md.cache_path(provider, game_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": md.CACHE_VERSION,
        "saved": int(time.time()) if saved is None else saved,
        "data": data,
    }
    if target is not None:
        payload["target"] = target
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_registry_declares_steam():
    steam = md.PROVIDERS["steam"]
    assert steam.label == "Steam"
    assert steam.needs_key is False
    assert steam.cache_dir == "steam-meta"
    assert steam.fields == md.FIELDS


def test_registry_declares_vndb():
    entry = md.PROVIDERS["vndb"]
    assert entry.label == "VNDB"
    assert entry.needs_key is False
    assert entry.cache_dir == "vndb-meta"
    assert entry.fields == ("description", "developer", "publisher", "date", "tags")
    assert entry.search is not None
    assert entry.releases is not None
    assert entry.resolve_release is not None
    assert entry.min_interval >= 1.0
    assert set(md.cache_dirs()) == {"steam-meta", "vndb-meta", "igdb-meta"}


def test_registry_declares_igdb():
    entry = md.PROVIDERS["igdb"]
    assert entry.label == "IGDB"
    assert entry.needs_key is True
    assert entry.cache_dir == "igdb-meta"
    assert entry.fields == md.FIELDS
    assert entry.search is not None
    assert entry.min_interval > 0


def test_search_is_gated_and_survives_failure(monkeypatch):
    clock = {"now": 100.0}
    sleeps = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr(md.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(md.time, "sleep", fake_sleep)
    monkeypatch.setitem(md._next_call, "vndb", 0.0)
    entry = dataclasses.replace(
        md.PROVIDERS["vndb"], min_interval=0.5, search=lambda query: [{"id": "v1", "name": query}]
    )
    monkeypatch.setitem(md.PROVIDERS, "vndb", entry)
    assert md.search("vndb", "Muv-Luv") == [{"id": "v1", "name": "Muv-Luv"}]
    assert md.search("vndb", "Muv-Luv") == [{"id": "v1", "name": "Muv-Luv"}]
    assert sleeps == [0.5]

    def broken(query):
        raise urllib.error.URLError("down")

    monkeypatch.setitem(md.PROVIDERS, "vndb", dataclasses.replace(entry, search=broken))
    assert md.search("vndb", "Muv-Luv") == []
    # A provider without a search adapter answers nothing, not an error.
    monkeypatch.setitem(md.PROVIDERS, "vndb", dataclasses.replace(entry, search=None))
    assert md.search("vndb", "Muv-Luv") == []


def test_cached_payload_tags_and_genre_are_canonical(xdg_env):
    _write_cache(
        "steam",
        "steam-620",
        {"tags": ["RPG", "rpg", "co-op"], "genre": "action, adventure"},
        target="620",
    )
    data, fresh = md.cached("steam", "steam-620")
    assert fresh is True
    assert data["tags"] == ["Co-op", "RPG"]
    assert data["genre"] == "Action; Adventure"


def test_vndb_cache_follows_the_picked_id(monkeypatch, xdg_env):
    calls = _stub(
        monkeypatch,
        {"results": [{"id": "v2002", "description": "Syn", "released": "2009", "developers": []}]},
    )
    assert md.download("vndb", "local-sg", "v2002")["description"] == "Syn"
    assert md.cached("vndb", "local-sg", "v2002")[1] is True
    # A different pick must never reuse the previous visual novel's fields.
    assert md.cached("vndb", "local-sg", "v2003") == (None, False)
    assert len(calls) == 1


def test_vndb_cache_follows_the_picked_release(monkeypatch, xdg_env):
    calls = []

    def fetch(game_id, target="", timeout=15, release=""):
        calls.append((target, release))
        return {"description": "Syn", "publisher": release, "date": "2009"}

    def resolve_release(game_id, target="", release=""):
        return release

    entry = dataclasses.replace(
        md.PROVIDERS["vndb"],
        fetch=fetch,
        resolve_release=resolve_release,
        min_interval=0.0,
    )
    monkeypatch.setitem(md.PROVIDERS, "vndb", entry)
    assert md.download("vndb", "local-sg", "v2002", "r1")["publisher"] == "r1"
    assert md.cached("vndb", "local-sg", "v2002", "r1")[1] is True
    # Another release must never reuse the previous pick's date and publisher.
    assert md.cached("vndb", "local-sg", "v2002", "r2") == (None, False)
    assert md.download("vndb", "local-sg", "v2002", "r2")["publisher"] == "r2"
    assert calls == [("v2002", "r1"), ("v2002", "r2")]


def test_cache_without_a_release_reads_as_no_release(xdg_env):
    """A payload from before the picker answers only the no-release lookup."""
    _write_cache("vndb", "local-sg", {"date": "2009"}, target="v2002")
    assert md.cached("vndb", "local-sg", "v2002")[1] is True
    assert md.cached("vndb", "local-sg", "v2002", "r1") == (None, False)


def test_releases_use_the_provider_hook(monkeypatch):
    entry = dataclasses.replace(
        md.PROVIDERS["vndb"],
        releases=lambda vn: [{"id": "r1", "name": vn}],
    )
    monkeypatch.setitem(md.PROVIDERS, "vndb", entry)
    assert md.releases("vndb", "v2002") == [{"id": "r1", "name": "v2002"}]
    assert md.releases("vndb", "") == []
    assert md.releases("steam", "620") == []
    assert md.releases("nope", "v2002") == []


def test_releases_survive_failure(monkeypatch):
    def broken(vn):
        raise urllib.error.URLError("down")

    monkeypatch.setitem(
        md.PROVIDERS,
        "vndb",
        dataclasses.replace(md.PROVIDERS["vndb"], releases=broken),
    )
    assert md.releases("vndb", "v2002") == []


def test_download_caches_and_reuses(monkeypatch, xdg_env):
    calls = _stub(monkeypatch, {"70": {"data": {"short_description": "Hi"}}})
    assert md.download("steam", "steam-70")["description"] == "Hi"
    assert md.cache_path("steam", "steam-70").is_file()
    assert md.download("steam", "steam-70")["description"] == "Hi"
    assert len(calls) == 1


def test_changed_target_reads_as_not_cached(monkeypatch, xdg_env):
    calls = _stub(monkeypatch, {"620": {"data": {"short_description": "Portal"}}})
    assert md.download("steam", "local-doom", "620")["description"] == "Portal"
    assert md.cached("steam", "local-doom", "620")[1] is True
    # A changed store link must never fill the previous game's fields.
    assert md.cached("steam", "local-doom", "621") == (None, False)
    assert md.cached("steam", "local-doom") == (None, False)
    assert md.download("steam", "local-doom") is None
    assert len(calls) == 1


def test_stale_cache_is_flagged_and_refetched(monkeypatch, xdg_env):
    _write_cache("steam", "steam-9", {"series": "Old"}, saved=int(time.time()) - md.CACHE_TTL - 1)
    assert md.cached("steam", "steam-9") == ({"series": "Old"}, False)
    calls = _stub(monkeypatch, {"9": {"data": {"short_description": "New"}}})
    assert md.download("steam", "steam-9")["description"] == "New"
    assert md.cached("steam", "steam-9") == (
        {
            "description": "New",
            "developer": "",
            "publisher": "",
            "genre": "",
            "series": "",
            "age_ratings": [],
            "date": "",
            "tags": [],
            "links": [{"name": "Steam", "url": "https://store.steampowered.com/app/9/"}],
        },
        True,
    )
    assert len(calls) == 1


def test_failed_fetch_falls_back_to_the_stale_cache(monkeypatch, xdg_env):
    """An expired entry still fills the preview when the provider fails."""
    _write_cache("steam", "steam-9", {"series": "Old"}, saved=int(time.time()) - md.CACHE_TTL - 1)
    _stub(monkeypatch, error=urllib.error.URLError("down"))
    assert md.download("steam", "steam-9") == {"series": "Old"}
    # The failed refresh leaves the stale entry untouched.
    assert md.cached("steam", "steam-9") == ({"series": "Old"}, False)


def test_empty_answer_is_not_cached(monkeypatch, xdg_env):
    """A store entry with no field is not cached fresh for a month."""
    _stub(monkeypatch, {"70": {"data": {}}})
    assert md.download("steam", "steam-70") is None
    assert md.cached("steam", "steam-70") == (None, False)
    _write_cache("steam", "steam-9", {"series": "Old"}, saved=int(time.time()) - md.CACHE_TTL - 1)
    _stub(monkeypatch, {"9": {"data": {}}})
    assert md.download("steam", "steam-9") == {"series": "Old"}


def test_old_cache_version_reads_as_cold(monkeypatch, xdg_env):
    """A payload from an older build cannot answer for the new tags field."""
    path = md.cache_path("vndb", "steam-1277940")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"saved": int(time.time()), "target": "v21852", "data": {"date": "2017"}}),
        encoding="utf-8",
    )
    assert md.cached("vndb", "steam-1277940", "v21852") == (None, False)
    calls = _stub(monkeypatch, {"results": [{"id": "v21852", "description": "Syn", "tags": []}]})
    assert md.download("vndb", "steam-1277940", "v21852") is not None
    assert len(calls) == 1
    assert md.cached("vndb", "steam-1277940", "v21852")[1] is True


def test_unknown_provider_is_none(xdg_env):
    assert md.download("nope", "steam-70") is None
    assert md.cached("nope", "steam-70") == (None, False)


def test_rate_gate_spaces_calls(monkeypatch):
    clock = {"now": 100.0}
    sleeps = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr(md.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(md.time, "sleep", fake_sleep)
    fake = md.Provider(
        label="Fake",
        cache_dir="fake-meta",
        fields=(),
        resolve=lambda game_id, target="": target or game_id,
        fetch=lambda game_id, target: None,
        min_interval=0.5,
    )
    monkeypatch.setitem(md.PROVIDERS, "fake", fake)
    monkeypatch.setitem(md._next_call, "fake", 0.0)
    md._gate("fake")
    assert sleeps == []
    md._gate("fake")
    assert sleeps == [0.5]
    md._gate("steam")  # Steam declares no interval and never waits.
    assert sleeps == [0.5]
