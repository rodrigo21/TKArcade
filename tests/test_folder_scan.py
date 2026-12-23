"""Folder scan: depth, helper filtering, launch mapping and added detection."""

from pathlib import Path

from tkarcade import config as C
from tkarcade import folder_scan as F


def _fake_mapping(kind, target, browser=""):
    if kind == "windows":
        if "NoWine" in target:
            return "wine", target, "", "Wine or UMU is not installed.", ""
        return "wine", target, "", "", ""
    if kind == "java":
        if "Bad" in target:
            return "native", "", "", "Java is not installed.", ""
        return "native", "/usr/bin/java", "-jar x", "", ""
    if kind == "html":
        if "NoBrowser" in target:
            return "native", "", "", "No browser opener is available.", ""
        return "native", "/usr/bin/xdg-open", target, "", ""
    return "native", target, "", "", ""


def _touch(path: Path, executable: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n", encoding="utf-8")
    if executable:
        path.chmod(0o755)
    return path


def test_scan_depth_helpers_and_launch_policy(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "launch_mapping", _fake_mapping)
    root = tmp_path / "games"
    run = _touch(root / "GameA" / "run.sh", executable=True)
    _touch(root / "GameA" / "Setup.exe")
    nowine = _touch(root / "GameA" / "NoWine.exe")
    noexec = _touch(root / "GameB" / "missing.sh")
    badjar = _touch(root / "GameB" / "Bad.jar")
    okhtml = _touch(root / "GameB" / "index.html")
    nobrowser = _touch(root / "GameB" / "NoBrowser.html")
    _touch(root / "GameC" / "notes.txt")
    _touch(root / ".hidden" / "secret.sh", executable=True)
    _touch(root / "GameC" / "__MACOSX" / "x.exe")
    level1 = _touch(root / "Level1" / "one.sh", executable=True)
    deep = _touch(root / "Level1" / "Level2" / "deep.sh", executable=True)
    existing = C.GameConfig()
    existing.general.appid = "local-added"
    existing.general.custom_executable = str(run)
    C.save(existing)

    rows = {str(row["path"]): row for row in F.scan_folder(str(root), 2)}
    assert str(run) in rows
    assert rows[str(run)]["name"] == "GameA"
    assert rows[str(run)]["already_added"] is True and rows[str(run)]["enabled"] is False
    assert not any("Setup.exe" in path for path in rows)
    assert not any(".hidden" in path or "notes.txt" in path or "__MACOSX" in path for path in rows)
    assert rows[str(nowine)]["kind"] == "windows"
    assert rows[str(nowine)]["problem"] != "" and rows[str(nowine)]["enabled"] is True
    assert (
        rows[str(noexec)]["problem"] == "Not executable." and rows[str(noexec)]["enabled"] is False
    )
    assert rows[str(badjar)]["enabled"] is False
    assert rows[str(okhtml)]["enabled"] is True
    assert rows[str(nobrowser)]["enabled"] is False
    assert str(level1) in rows and str(deep) not in rows

    deeper = {str(row["path"]) for row in F.scan_folder(str(root), 3)}
    assert str(deep) in deeper
    assert not F.scan_folder(str(tmp_path / "missing"), 2)


def test_scan_filters_native_and_windows_kinds(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "launch_mapping", _fake_mapping)
    root = tmp_path / "games"
    script = _touch(root / "Native" / "run.sh", executable=True)
    jar = _touch(root / "Native" / "game.jar")
    page = _touch(root / "Native" / "index.html")
    exe = _touch(root / "Windows" / "game.exe")

    native = {str(row["path"]) for row in F.scan_folder(str(root), 2, kinds=["native"])}
    assert native == {str(script), str(jar), str(page)}
    windows = {str(row["path"]) for row in F.scan_folder(str(root), 2, kinds=["windows"])}
    assert windows == {str(exe)}
    assert F.scan_folder(str(root), 2, kinds=[]) == []
    assert F.normalize_kinds(None) == {"native", "windows"}
    assert F.normalize_kinds(["bogus"]) == set()


def test_scan_marks_cross_type_folder_duplicates(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "launch_mapping", _fake_mapping)
    root = tmp_path / "games"
    script = _touch(root / "Renpy" / "game.sh", executable=True)
    exe = _touch(root / "Renpy" / "game.exe")
    only_sh = _touch(root / "Native" / "run.sh", executable=True)
    only_exe = _touch(root / "Windows" / "game.exe")

    rows = {str(row["path"]): row for row in F.scan_folder(str(root), 2)}
    assert rows[str(script)]["folder_duplicate"] is False
    assert rows[str(exe)]["folder_duplicate"] is True
    assert rows[str(only_sh)]["folder_duplicate"] is False
    assert rows[str(only_exe)]["folder_duplicate"] is False

    native_only = F.scan_folder(str(root), 2, kinds=["native"])
    assert all(row["folder_duplicate"] is False for row in native_only)


def test_scan_marks_already_added_by_real_path(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "launch_mapping", _fake_mapping)
    root = tmp_path / "games"
    target = _touch(root / "Game" / "Game.sh", executable=True)
    link = root / "Game" / "link.sh"
    link.symlink_to(target)
    cfg = C.GameConfig()
    cfg.general.appid = "local-game"
    cfg.general.name = "Existing Game"
    cfg.general.custom_executable = str(target)
    C.save(cfg)
    rows = {str(row["path"]): row for row in F.scan_folder(str(root), 2)}
    assert rows[str(link)]["already_added"] is True
    assert rows[str(link)]["already_as"] == "Existing Game"
    assert rows[str(target)]["already_added"] is True
    assert rows[str(target)]["already_as"] == "Existing Game"
