def test_is_steam_id(xdg_env):
    from tkarcade import steam as S

    assert S.is_steam_id("213") is True
    assert S.is_steam_id("  213  ") is True
    assert S.is_steam_id("steam-213") is True
    assert S.is_steam_id("local-doom") is False
    assert S.is_steam_id("itch-fjords") is False
    assert S.is_steam_id("steam-doom") is False
    assert S.is_steam_id("") is False
    assert S.is_itch_id("itch-fjords") is True
    assert S.is_itch_id("ITCH-Fjords") is True
    assert S.is_itch_id("local-doom") is False
    assert S.is_local_family("local-doom") is True
    assert S.is_local_family("itch-fjords") is True
    assert S.is_local_family("steam-213") is False
    assert S.origin_label("itch") == "itch.io"
    assert S.origin_label("itch-fjords") == "itch.io"
    assert S.origin_label("steam-213") == "Steam"
    assert S.origin_label("local-doom") == "Local"


def test_origin_and_steam_appid():
    from tkarcade import steam as S

    assert S.origin("steam-213") == "steam"
    assert S.origin("STEAM-213") == "steam"  # hand-typed prefix is Steam too
    assert S.origin("213") == "steam"  # legacy bare digits
    assert S.origin("local-doom") == "local"
    assert S.origin("itch-fjords") == "itch"
    assert S.origin("ITCH-Fjords") == "itch"
    assert S.origin("") == "local"
    assert S.steam_appid("steam-213") == "213"
    assert S.steam_appid("STEAM-213") == "213"
    assert S.steam_appid("213") == "213"
    assert S.steam_appid("local-doom") == ""
    assert S.steam_appid("itch-fjords") == ""
    assert S.steam_appid("steam-doom") == ""


def test_canonical_ids(xdg_env):
    from tkarcade import steam as S

    assert S.canonical_id("213") == "steam-213"
    assert S.canonical_id("steam-213") == "steam-213"
    assert S.canonical_id("STEAM-213") == "steam-213"
    assert S.canonical_id("local-doom") == "local-doom"
    assert S.canonical_new_id("213") == "steam-213"
    assert S.canonical_new_id("steam-213") == "steam-213"
    assert S.canonical_new_id("STEAM-213") == "steam-213"
    assert S.canonical_new_id("local-doom") == "local-doom"
    assert S.canonical_new_id("itch-fjords") == "itch-fjords"
    assert S.canonical_new_id("steam-foo") == "steam-foo"
    assert S.canonical_new_id("Doom - Ep. 1") == "local-doom-ep-1"


def test_local_names(xdg_env):
    from tkarcade import config as C
    from tkarcade import steam as S

    named = C.GameConfig()
    named.general.appid = "local-doom"
    named.general.name = "Doom"
    C.save(named)
    anon = C.GameConfig()
    anon.general.appid = "local-x"
    C.save(anon)
    steam_cfg = C.GameConfig()
    steam_cfg.general.appid = "213"
    C.save(steam_cfg)
    assert S.local_names() == {"local-doom": "Doom", "local-x": "local-x"}


def _write_lib(root, rel, legacy=False):
    lib = root / rel
    (lib / "steamapps").mkdir(parents=True)
    return lib


def test_libraryfolders_unparseable_returns_empty(xdg_env, tmp_path, monkeypatch):
    from tkarcade import steam as S

    monkeypatch.setattr(S, "loads_kv1", lambda text: None)
    lib = _write_lib(tmp_path, "mnt/second")
    lf = tmp_path / "libraryfolders.vdf"
    lf.write_text(
        '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path" "' + str(lib) + '"\n\t}\n}\n',
        encoding="utf-8",
    )
    assert S._parse_libraryfolders_vdf(lf) == []


def test_prefix_dir_prefers_the_install_library(xdg_env, tmp_path, monkeypatch):
    from tkarcade import steam as S

    first = tmp_path / "a"
    second = tmp_path / "b"
    for lib in (first, second):
        (lib / "compatdata" / "10").mkdir(parents=True)
    (second / "appmanifest_10.acf").write_text('"AppState"\n{\n"appid" "10"\n}\n')
    monkeypatch.setattr(S, "library_paths", lambda: [first, second])
    assert S.prefix_dir("10") == second / "compatdata" / "10"


def test_libraryfolders_legacy_layout(xdg_env, tmp_path):
    from tkarcade import steam as S

    lib = _write_lib(tmp_path, "mnt/legacy")
    lf = tmp_path / "libraryfolders.vdf"
    lf.write_text(
        '"LibraryFolders"\n{\n\t"1"\t\t"' + str(lib) + '"\n}\n',
        encoding="utf-8",
    )
    assert S._parse_libraryfolders_vdf(lf) == [lib]


def _write_shortcuts(root, uid, appid, exe):
    import vdf

    confdir = root / "userdata" / uid / "config"
    confdir.mkdir(parents=True)
    signed = appid - 2**32 if appid >= 2**31 else appid
    entry = {"appid": signed, "AppName": "Shortcut", "Exe": f'"{exe}"'}
    with (confdir / "shortcuts.vdf").open("wb") as handle:
        vdf.binary_dump({"shortcuts": {"0": entry}}, handle)


def test_shortcut_exe_maps_unsigned_id(xdg_env, monkeypatch, tmp_path):
    from tkarcade import steam as S

    root = tmp_path / "steam"
    _write_shortcuts(root, "u1", 3_000_000_000, "/games/My Game/run.sh")
    monkeypatch.setenv("STEAM_ROOT", str(root))
    assert S.shortcut_exe("3000000000") == "/games/My Game/run.sh"
    assert S.shortcut_exe("steam-3000000000") == "/games/My Game/run.sh"
    assert S.shortcut_exe("3000000001") == ""
    assert S.shortcut_exe("local-doom") == ""


def test_shortcut_exe_without_userdata(xdg_env, monkeypatch, tmp_path):
    from tkarcade import steam as S

    monkeypatch.setenv("STEAM_ROOT", str(tmp_path / "empty"))
    assert S.shortcut_exe("42") == ""


def _write_localconfig(root, uid, appid, options):
    confdir = root / "userdata" / uid / "config"
    confdir.mkdir(parents=True)
    (confdir / "localconfig.vdf").write_text(
        '"UserLocalConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n'
        '{\n"Apps"\n{\n"' + appid + '"\n{\n"LaunchOptions" "' + options + '"\n}\n}\n}\n}\n}\n}\n',
        encoding="utf-8",
    )


def test_set_launch_options_deduplicates_roots_and_backs_up_originals(
    xdg_env, monkeypatch, tmp_path
):
    from tkarcade import steam as S
    from tkarcade import xdg

    root = tmp_path / "steam"
    _write_localconfig(root, "u1", "570", "old-a")
    _write_localconfig(root, "u2", "570", "old-b")
    link = tmp_path / "steam-link"
    link.symlink_to(root, target_is_directory=True)
    monkeypatch.setattr(S, "steam_roots", lambda: [root, link])
    ok, backup_dir = S.set_launch_options("steam-570", S.TKARCADE_LAUNCH_OPTIONS)
    assert ok
    assert (
        S._all_launch_options_from_text(
            (root / "userdata/u1/config/localconfig.vdf").read_text()
        ).get("570")
        == S.TKARCADE_LAUNCH_OPTIONS
    )
    backups = list((xdg.app_state_dir() / "backups" / "steam").rglob("*localconfig.vdf"))
    assert len(backups) == 2
    assert {p.read_text(encoding="utf-8").count('"old-') for p in backups} == {1}
    assert {p.stat().st_mode & 0o777 for p in backups} == {0o600}
    assert backup_dir


def test_set_launch_options_prepares_all_profiles_before_writing(xdg_env, monkeypatch, tmp_path):
    from tkarcade import steam as S

    root = tmp_path / "steam"
    _write_localconfig(root, "u1", "570", "old-a")
    good = root / "userdata/u1/config/localconfig.vdf"
    bad = tmp_path / "bad.vdf"
    bad.write_bytes(b"\xff\xfe")
    monkeypatch.setattr(S, "_localconfig_files", lambda: [(good, "u1"), (bad, "bad")])
    ok, detail = S.set_launch_options("steam-570", S.TKARCADE_LAUNCH_OPTIONS)
    assert not ok and "Could Not Update" in detail
    assert S._all_launch_options_from_text(good.read_text(encoding="utf-8")).get("570") == "old-a"


def test_set_launch_options_aborts_when_steam_changed_the_file(xdg_env, monkeypatch, tmp_path):
    """A write landing after Steam rewrote localconfig must not clobber it."""
    from tkarcade import steam as S

    root = tmp_path / "steam"
    _write_localconfig(root, "u1", "570", "old-a")
    good = root / "userdata/u1/config/localconfig.vdf"
    monkeypatch.setattr(S, "steam_roots", lambda: [root])
    real_prepare = S._prepare_launch_options_file

    def tampering_prepare(path, numeric, value, only_value=None):
        result = real_prepare(path, numeric, value, only_value=only_value)
        path.write_text(
            path.read_text(encoding="utf-8").replace("old-a", "steam-new"), encoding="utf-8"
        )
        return result

    monkeypatch.setattr(S, "_prepare_launch_options_file", tampering_prepare)
    ok, detail = S.set_launch_options("steam-570", S.TKARCADE_LAUNCH_OPTIONS)
    assert not ok and "Meanwhile" in detail
    assert (
        S._all_launch_options_from_text(good.read_text(encoding="utf-8")).get("570") == "steam-new"
    )


def test_set_launch_options_rechecks_each_file_before_writing(xdg_env, monkeypatch, tmp_path):
    """A Steam rewrite landing after profile 1 spares profile 2."""
    from tkarcade import config as C
    from tkarcade import steam as S

    root = tmp_path / "steam"
    _write_localconfig(root, "u1", "570", "old-a")
    _write_localconfig(root, "u2", "570", "old-b")
    monkeypatch.setattr(S, "steam_roots", lambda: [root])
    files = [
        root / "userdata/u1/config/localconfig.vdf",
        root / "userdata/u2/config/localconfig.vdf",
    ]
    real_write = C.write_atomic

    def tampering_write(path, text):
        real_write(path, text)
        for other in files:
            if other != path:
                other.write_text(
                    other.read_text(encoding="utf-8")
                    .replace("old-a", "steam-new")
                    .replace("old-b", "steam-new"),
                    encoding="utf-8",
                )

    monkeypatch.setattr(C, "write_atomic", tampering_write)
    ok, detail = S.set_launch_options("steam-570", S.TKARCADE_LAUNCH_OPTIONS)
    assert not ok and "Updated 1" in detail
    options = {
        p: S._all_launch_options_from_text(p.read_text(encoding="utf-8")).get("570") for p in files
    }
    assert sorted(options.values()) == ["steam-new", S.TKARCADE_LAUNCH_OPTIONS]


def test_launch_options_status_parses_each_file_once(xdg_env, monkeypatch, tmp_path):
    """Two games in one profile share a single localconfig parse."""
    from tkarcade import steam as S

    root = tmp_path / "steam"
    _write_localconfig(root, "u1", "570", S.TKARCADE_LAUNCH_OPTIONS)
    monkeypatch.setattr(S, "steam_roots", lambda: [root])
    S._LAUNCH_OPTIONS_CACHE.clear()
    calls = 0
    real_loads = S.loads_kv1

    def counting_loads(text):
        nonlocal calls
        calls += 1
        return real_loads(text)

    monkeypatch.setattr(S, "loads_kv1", counting_loads)
    assert S.launch_options_status("steam-570") == ("ok", S.TKARCADE_LAUNCH_OPTIONS)
    assert S.launch_options_status("steam-620") == ("missing", "")
    assert calls == 1


def test_launch_options_cache_drops_old_signatures(xdg_env, tmp_path):
    """A rewritten localconfig replaces its cache entry, not accumulates."""
    import os

    from tkarcade import steam as S

    root = tmp_path / "steam"
    _write_localconfig(root, "u1", "570", "old-a")
    path = root / "userdata/u1/config/localconfig.vdf"
    S._LAUNCH_OPTIONS_CACHE.clear()
    assert S._launch_options_map(path) == {"570": "old-a"}
    path.write_text(path.read_text(encoding="utf-8").replace("old-a", "new-b"), encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
    assert S._launch_options_map(path) == {"570": "new-b"}
    assert len([k for k in S._LAUNCH_OPTIONS_CACHE if k[0] == str(path)]) == 1


def test_steam_collections_read_legacy_tags_and_records(xdg_env, monkeypatch, tmp_path):
    import vdf

    from tkarcade import steam as S

    root = tmp_path / "steam"
    path = root / "userdata" / "u1" / "7" / "remote" / "sharedconfig.vdf"
    path.parent.mkdir(parents=True)
    path.write_text(
        vdf.dumps(
            {
                "UserRoamingConfigStore": {
                    "Software": {
                        "Valve": {
                            "Steam": {
                                "apps": {
                                    "570": {"tags": {"0": "Favorite", "1": "RPG"}},
                                    "620": {"tags": {"0": "rpg"}},
                                },
                                "collections": {"uc-1": {"name": "Backlog", "apps": {"730": "1"}}},
                            }
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(S, "steam_roots", lambda: [root])
    cols, hint = S.list_collections()
    assert hint == ""
    by_name = {col.name: col.appids for col in cols}
    assert by_name["Favorite"] == ["570"]
    assert by_name["RPG"] == ["570", "620"]
    assert by_name["Backlog"] == ["730"]
    monkeypatch.setattr(S, "steam_roots", lambda: [tmp_path / "empty"])
    assert S.list_collections() == ([], "Steam's sharedconfig.vdf was not found.")


def test_remove_launch_options_only_clears_the_exact_tkarcade_value(xdg_env, monkeypatch, tmp_path):
    from tkarcade import steam as S

    root = tmp_path / "steam"
    _write_localconfig(root, "u1", "570", S.TKARCADE_LAUNCH_OPTIONS)
    _write_localconfig(root, "u2", "570", "gamemoderun %command%")
    monkeypatch.setattr(S, "steam_roots", lambda: [root])
    ok, _detail = S.set_launch_options("steam-570", "", only_value=S.TKARCADE_LAUNCH_OPTIONS)
    assert ok
    a = (root / "userdata/u1/config/localconfig.vdf").read_text(encoding="utf-8")
    b = (root / "userdata/u2/config/localconfig.vdf").read_text(encoding="utf-8")
    assert S._all_launch_options_from_text(a).get("570") is None
    assert S._all_launch_options_from_text(b).get("570") == "gamemoderun %command%"


def test_launch_option_backups_prune_to_newest_ten(xdg_env):
    from tkarcade import steam as S
    from tkarcade import xdg

    base = xdg.app_state_dir() / "backups" / "steam"
    for day in range(1, 13):
        folder = base / f"202601{day:02d}-000000"
        folder.mkdir(parents=True)
        (folder / "localconfig.vdf").write_text("x", encoding="utf-8")
    S._prune_launch_option_backups()
    remaining = sorted(p.name for p in base.iterdir())
    assert remaining == [f"202601{day:02d}-000000" for day in range(3, 13)]
