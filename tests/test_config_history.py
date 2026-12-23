"""Per-game config version history: zstd tar snapshots, diff and restore."""

from tkarcade import config as C
from tkarcade import config_history as H


def _save_text(appid: str, text: str) -> None:
    path = C.game_file(appid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_snapshot_dedupes_and_keeps_newest_ten(xdg_env):
    appid = "local-doom"
    for index in range(12):
        _save_text(appid, f'[general]\nname = "Doom {index}"\n')
        assert H.snapshot(appid, "before-save") is True
    # An identical content is not stored twice.
    assert H.snapshot(appid, "before-save") is False
    versions = H.list_versions(appid)
    assert len(versions) == H.KEEP_VERSIONS == 10
    stamps = [int(v["stamp"]) for v in versions]
    assert stamps == sorted(stamps, reverse=True)
    newest = H._find_version(appid, str(versions[0]["name"]))
    assert newest is not None and b"Doom 11" in newest.data
    oldest = H._find_version(appid, str(versions[-1]["name"]))
    assert oldest is not None and b"Doom 2" in oldest.data


def test_diff_and_restore_snapshots_the_current_config(xdg_env):
    appid = "local-quake"
    _save_text(appid, '[general]\nname = "Quake"\n')
    assert H.snapshot(appid, "before-save") is True
    version_name = str(H.list_versions(appid)[0]["name"])
    _save_text(appid, '[general]\nname = "Quake II"\n')
    diff = H.diff_version(appid, version_name)
    assert '-name = "Quake"' in diff and '+name = "Quake II"' in diff
    assert H.restore(appid, version_name) == ""
    assert C.game_file(appid).read_text(encoding="utf-8") == '[general]\nname = "Quake"\n'
    names = [v["reason"] for v in H.list_versions(appid)]
    assert "before-restore" in names
    assert H.restore(appid, "missing.toml") == "That Version No Longer Exists."


def test_corrupt_archive_is_ignored_and_forget_removes_it(xdg_env):
    appid = "local-bad"
    _save_text(appid, '[general]\nname = "Bad"\n')
    path = H.history_path(appid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"not zstd")
    assert H.list_versions(appid) == []
    assert H.snapshot(appid, "before-save") is True
    assert len(H.list_versions(appid)) == 1
    assert H.forget(appid) is True
    assert not path.exists()
    assert H.forget(appid) is False
