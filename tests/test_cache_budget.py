"""Downloadable-cache budget: eviction order and write refusal."""

import os

from tkarcade import cache_budget as B
from tkarcade import xdg


def _seed(rel: str, size: int, mtime: float):
    path = xdg.app_cache_dir() / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    os.utime(path, (mtime, mtime))
    return path


def test_budget_off_never_evicts(xdg_env):
    old = _seed("grids/steam-1-cover.jpg", 600, 1_000_000)
    assert B.budget_bytes() == 0
    assert B.ensure_room(10**9) is True
    assert old.is_file()


def test_ensure_room_evicts_oldest_downloadable_only(xdg_env, monkeypatch):
    old = _seed("grids/steam-1-cover.jpg", 600, 1_000_000)
    new = _seed("grids/steam-2-cover.jpg", 300, 2_000_000)
    provider = _seed("protondb/steam-2.json", 100, 2_000_000)
    manual = _seed("artwork/steam-1/icon.png", 5000, 500_000)
    monkeypatch.setattr(B, "budget_bytes", lambda: 1000)
    assert B.ensure_room(200) is True
    assert not old.exists()
    assert new.is_file()
    assert provider.is_file()
    assert manual.is_file()


def test_ensure_room_refuses_item_larger_than_budget(xdg_env, monkeypatch):
    old = _seed("grids/steam-1-cover.jpg", 600, 1_000_000)
    monkeypatch.setattr(B, "budget_bytes", lambda: 1000)
    assert B.ensure_room(1001) is False
    assert old.is_file()


def test_artwork_store_respects_budget(xdg_env, monkeypatch):
    from tkarcade import artwork_cache as ac

    png = b"\x89PNG\r\n\x1a\n" + b"x" * 50
    monkeypatch.setattr(ac, "_get", lambda url, **kw: (png, ""))
    monkeypatch.setattr(B, "budget_bytes", lambda: 10)
    assert ac._store("local-doom", "cover", "https://x/cover.jpg") is None
    monkeypatch.setattr(B, "budget_bytes", lambda: 0)
    assert ac._store("local-doom", "cover", "https://x/cover.jpg") is not None


def test_ensure_room_serializes_concurrent_calls(xdg_env, monkeypatch):
    """A second caller waits for the first walk+evict decision."""
    import threading

    old = _seed("grids/steam-1-cover.jpg", 600, 1_000_000)
    _seed("grids/steam-2-cover.jpg", 300, 2_000_000)
    monkeypatch.setattr(B, "budget_bytes", lambda: 1000)
    entered = threading.Event()
    release = threading.Event()
    real_groups = B._groups

    def blocking_groups():
        entered.set()
        release.wait(5)
        return real_groups()

    monkeypatch.setattr(B, "_groups", blocking_groups)
    results: dict[str, bool] = {}

    def call(name: str) -> None:
        results[name] = B.ensure_room(200)

    first = threading.Thread(target=call, args=("a",))
    first.start()
    assert entered.wait(5)
    second = threading.Thread(target=call, args=("b",))
    second.start()
    second.join(0.3)
    assert second.is_alive()
    release.set()
    first.join(5)
    second.join(5)
    assert results == {"a": True, "b": True}
    assert not old.exists()


def test_eviction_keeps_the_manifest_and_cleared_mark(xdg_env, monkeypatch):
    """A cleared game whose art is evicted stays cleared (manifest kept)."""
    from tkarcade import artwork_cache as ac

    gid = "steam-570"
    cover = ac.grid_path(gid, "cover").with_suffix(".jpg")
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"x" * 600)
    os.utime(cover, (1_000_000, 1_000_000))
    ac.store_sgdb_id(gid, "4242", "A Game")
    ac._mark_cleared(gid)  # keeps the stored id, sets the cleared mark
    os.utime(ac.manifest_path(gid), (1_000_000, 1_000_000))
    _seed("grids/steam-2-cover.jpg", 300, 2_000_000)
    monkeypatch.setattr(B, "budget_bytes", lambda: 1000)
    assert B.ensure_room(500) is True
    assert not cover.exists()
    assert ac.manifest_path(gid).exists()
    assert ac.is_cleared(gid) is True
    assert ac.stored_sgdb_id(gid) == "4242"


def test_eviction_marks_evicted_kinds_and_auto_fetch_skips_them(xdg_env, monkeypatch):
    from tkarcade import artwork_cache as ac
    from tkarcade.artwork_providers import _missing_kinds

    gid = "steam-570"
    cover = ac.grid_path(gid, "cover").with_suffix(".jpg")
    icon = ac.grid_path(gid, "icon").with_suffix(".png")
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"x" * 400)
    icon.write_bytes(b"x" * 300)
    os.utime(cover, (1_000_000, 1_000_000))
    os.utime(icon, (1_000_000, 1_000_000))
    _seed("grids/steam-2.png", 300, 2_000_000)
    monkeypatch.setattr(B, "budget_bytes", lambda: 1000)
    assert B.ensure_room(450) is True
    assert ac.is_kind_evicted(gid, "cover") is True
    assert ac.is_kind_evicted(gid, "icon") is True
    assert ac.is_cleared(gid) is False
    assert _missing_kinds("570", ("icon", "cover", "banner"), force=False) == ["banner"]
    assert set(_missing_kinds("570", ("icon", "cover", "banner"), force=True)) == {
        "icon",
        "cover",
        "banner",
    }


def test_manual_save_or_fetch_clears_the_evicted_mark(xdg_env, monkeypatch):
    from tkarcade import artwork_cache as ac

    gid = "steam-570"
    cover = ac.grid_path(gid, "cover").with_suffix(".jpg")
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"x" * 600)
    os.utime(cover, (1_000_000, 1_000_000))
    _seed("grids/steam-2.png", 300, 2_000_000)
    monkeypatch.setattr(B, "budget_bytes", lambda: 1000)
    assert B.ensure_room(500) is True
    assert ac.is_kind_evicted(gid, "cover") is True
    ac._write_manifest(gid, "cover", "steam")
    assert ac.is_kind_evicted(gid, "cover") is False
    ac.mark_evicted_key(gid, ["cover", "icon"])
    ac.unmark_cleared(gid)
    assert ac.is_kind_evicted(gid, "cover") is False
    assert ac.is_kind_evicted(gid, "icon") is False


def test_budget_bytes_caches_by_preferences_signature(xdg_env, monkeypatch):
    from tkarcade import config as C

    B._budget_cache = None
    prefs = C.load_preferences()
    prefs.cache_budget_mb = 512
    C.save_preferences(prefs)
    calls = []
    real_load = C.load_preferences

    def counting_load():
        calls.append(1)
        return real_load()

    monkeypatch.setattr(C, "load_preferences", counting_load)
    assert B.budget_bytes() == 512 * 1024 * 1024
    assert B.budget_bytes() == 512 * 1024 * 1024
    assert len(calls) == 1
    prefs.cache_budget_mb = 256
    C.save_preferences(prefs)
    assert B.budget_bytes() == 256 * 1024 * 1024
    assert len(calls) == 2
    B._budget_cache = None


def test_room_for_counts_only_net_growth(xdg_env, monkeypatch):
    """Rewriting a file frees its current size before the budget check."""
    existing = _seed("protondb/steam-570.json", 900, 2_000_000)
    other = _seed("grids/steam-1-cover.jpg", 300, 1_000_000)
    monkeypatch.setattr(B, "budget_bytes", lambda: 1000)
    assert B.room_for(existing, 500) is True
    assert existing.is_file()
    assert not other.exists()
