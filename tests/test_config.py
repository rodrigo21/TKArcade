"""Config load/save: snapshots, defaults fallback, enums, forward-compat."""

from pathlib import Path

import pytest

from tkarcade import config as C


def test_categories_normalised(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-tags"
    cfg.general.categories = [" Action ", "action", "", "Retro"]
    C.save(cfg)
    assert C.load("local-tags").general.categories == ["Action", "Retro"]


def test_categories_store_roundtrip(xdg_env):
    assert C.load_categories() == []
    C.save_categories(
        [
            C.Category(" Retro "),
            C.Category("Action", "applications-games"),
            C.Category("action"),
        ]
    )
    assert [(c.name, c.icon) for c in C.load_categories()] == [
        ("Action", "applications-games"),
        ("Retro", "folder"),
    ]
    assert C.categories_file().is_file()
    C.save_categories([])
    assert C.load_categories() == []


def test_tags_store_roundtrip(xdg_env):
    assert C.load_tags() == []
    C.save_tags([" Retro ", "Co-op", "retro", ""])
    assert C.load_tags() == ["Co-op", "Retro"]
    assert C.tags_file().is_file()
    C.save_tags([])
    assert C.load_tags() == []


def test_saved_views_store_roundtrip(xdg_env, tmp_path):
    view = C.SavedView(
        name="  Backlog  ",
        origin="steam",
        category="RPG",
        collection="steam:rpg",
        tags=[" retro ", "Retro", "Co-op"],
        tag_match_any=True,
        issues=True,
        status="playing",
        runtime="wine",
        history=True,
        favorites=True,
    )
    C.save_saved_views([view, C.SavedView(name="backlog", origin="local")])
    loaded = C.load_saved_views()
    assert [
        (v.name, v.origin, v.category, v.collection, v.tags, v.status, v.runtime) for v in loaded
    ] == [("Backlog", "steam", "RPG", "steam:rpg", ["Co-op", "Retro"], "playing", "wine")]
    assert (
        loaded[0].tag_match_any is True
        and loaded[0].issues is True
        and loaded[0].history is True
        and loaded[0].favorites is True
    )
    with pytest.raises(ValueError):
        C.save_saved_views([C.SavedView(name="  ")])
    C.save_imported_collections([C.ImportedCollection("steam:rpg", "RPG", "steam", ["570", "570"])])
    assert C.load_imported_collections() == [
        C.ImportedCollection("steam:rpg", "RPG", "steam", ["570"])
    ]
    archive = tmp_path / "views.tar.gz"
    C.export_configs(archive)
    import tarfile

    with tarfile.open(archive, "r:gz") as tar:
        assert "views.toml" in tar.getnames() and "collections.toml" in tar.getnames()
    C.save_saved_views([])
    C.save_imported_collections([])
    C.import_configs(archive)
    assert [v.name for v in C.load_saved_views()] == ["Backlog"]
    assert [item.key for item in C.load_imported_collections()] == ["steam:rpg"]


def test_tags_and_genre_are_canonical(xdg_env):
    assert C.normalize_tags([" RPG ", "rpg", "female protagonist", "co-op", "Co-op", ""]) == [
        "Co-op",
        "Female Protagonist",
        "RPG",
    ]
    assert C.normalize_genre("action, Adventure, ACTION") == "Action; Adventure"
    assert C.normalize_genre("Action; adventure; ACTION") == "Action; Adventure"
    assert C.normalize_genre("") == ""

    cfg = C.GameConfig()
    cfg.general.appid = "local-canonical"
    cfg.metadata.tags = ["RPG", "rpg", "co-op", "Co-op"]
    cfg.metadata.genre = "action, Adventure"
    C.save(cfg)
    back = C.load("local-canonical")
    assert back.metadata.tags == ["Co-op", "RPG"]
    assert back.metadata.genre == "Action; Adventure"


def test_tag_colors_follow_the_canonical_name(xdg_env):
    C.save_tags(["RPG"], {"rpg": "#DA4453"})
    assert C.load_tag_colors() == {"RPG": "#da4453"}


def test_save_is_full_snapshot(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "8"
    text = C.save(cfg).read_text()
    assert 'gameid = "8"' in text
    assert 'type = ""' in text and "custom_prefix" in text


def test_save_requires_game_id(xdg_env):
    import pytest

    cfg = C.GameConfig()
    with pytest.raises(ValueError):
        C.save(cfg)
    cfg.general.appid = "   "
    with pytest.raises(ValueError):
        C.save(cfg)
    assert not C.game_file("unknown").exists()


def test_missing_file_falls_back_to_defaults(xdg_env):
    d = C.load_defaults()
    d.env.vars = {"D": "9"}
    C.save_defaults(d)
    assert C.load("nope").env.vars == {"D": "9"}


def test_save_defaults_drops_per_game_keys(xdg_env):
    cfg = C.GameConfig()
    cfg.general.name = "Template Name"
    cfg.general.categories = ["Retro"]
    cfg.general.custom_executable = "/tmp/game.exe"
    cfg.general.launch_cwd = "/tmp"
    cfg.general.show_menu = True
    cfg.metadata.version = "1.0"
    cfg.store.kind = "gog"
    cfg.store.id = "123"
    cfg.runtime.type = "proton"
    cfg.runtime.tool = "GE-Proton9-20"
    cfg.graphics.dxvk = True
    cfg.audio.sink = "alsa_output.hdmi"
    cfg.debug.proton_log = True
    cfg.artwork.cover = "cover.png"
    cfg.notes.text = "hello"
    cfg.ludusavi.name_override = "Doom"
    cfg.gamemode.feral_gamemode = True
    C.save_defaults(cfg)
    text = C.xdg.defaults_file().read_text()
    for section in (
        "store",
        "metadata",
        "runtime",
        "graphics",
        "audio",
        "debug",
        "artwork",
        "notes",
    ):
        assert f"[{section}]" not in text
    for line in (
        'name = "Template Name"',
        "categories =",
        "custom_executable =",
        "launch_cwd =",
        "active_profile =",
        "name_override =",
    ):
        assert line not in text
    assert "show_menu = true" in text
    assert "feral_gamemode = true" in text
    back = C.load_defaults()
    assert back.runtime.type == ""
    assert back.general.categories == []
    assert back.notes.text == ""
    assert back.ludusavi.name_override == ""
    assert back.gamemode.feral_gamemode is True


def test_hand_edited_defaults_drops_per_game_keys(xdg_env):
    """A pre-split or hand-edited template cannot pre-fill a new game."""
    path = C.xdg.defaults_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "[general]\n"
        'gameid = "local-x"\n'
        'name = "Template"\n'
        'custom_executable = "/tmp/game.exe"\n'
        'launch_cwd = "/tmp"\n'
        'categories = ["Retro"]\n'
        'active_profile = "main"\n'
        'installed_at = "2026-01-01T00:00:00Z"\n'
        "show_menu = true\n"
        "[metadata]\n"
        'version = "1.0"\n'
        'developer = "Dev"\n'
        "[runtime]\n"
        'type = "proton"\n'
        'tool = "GE-Proton9-20"\n'
        "[graphics]\n"
        "dxvk = true\n"
        'dxvk_version = "2.7.1"\n'
        "[audio]\n"
        'sink = "alsa_output.hdmi"\n'
        "[debug]\n"
        "proton_log = true\n"
        "[artwork]\n"
        'cover = "cover.png"\n'
        'artwork_appid = "480"\n'
        "[notes]\n"
        'text = "hello"\n'
        "[ludusavi]\n"
        "enable = true\n"
        'name_override = "Doom"\n',
        encoding="utf-8",
    )
    template = C.load_defaults()
    assert template.general.show_menu is True  # launch behaviour stays
    assert template.ludusavi.enable is True
    for name in (
        "appid",
        "name",
        "custom_executable",
        "launch_cwd",
        "installed_at",
    ):
        assert getattr(template.general, name) == "", name
    assert template.general.categories == []
    assert template.ludusavi.name_override == ""
    assert template.metadata.version == "" and template.metadata.developer == ""
    assert template.runtime.type == "" and template.runtime.tool == ""
    assert template.graphics.dxvk is False and template.graphics.dxvk_version == ""
    assert template.audio.sink == ""
    assert template.debug.proton_log is False
    assert template.artwork.cover == "" and template.artwork.artwork_appid == ""
    assert template.notes.text == ""
    # A game without a file takes the same trimmed template.
    game = C.load("nope")
    assert game.general.name == ""
    assert game.notes.text == ""
    assert game.runtime.type == ""
    assert game.graphics.dxvk is False
    assert game.audio.sink == ""
    assert game.debug.proton_log is False
    assert game.artwork.artwork_appid == ""
    assert game.metadata.version == ""
    assert game.ludusavi.name_override == ""


def test_legacy_ludusavi_keys_ignored(xdg_env):
    C.game_file("1").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("1").write_text(
        "[ludusavi]\nenable_restore = true\nenable_backup = true\n",
        encoding="utf-8",
    )
    loaded = C.load("1")
    assert loaded.ludusavi.enable is False


def test_unknown_keys_roundtrip(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "9"
    cfg.extra = {"future": {"thing": "kept"}}
    C.save(cfg)
    assert C.load("9").extra == {"future": {"thing": "kept"}}


def test_enums_match_wire_values():
    assert C.NightlightProvider.PLASMA == "plasma"
    assert C.RuntimeType.NATIVE == "native"
    assert str(C.NightlightProvider.OFF) == "off"


def test_appid_sanitized_to_games_dir(xdg_env):
    path = C.game_file("../../evil")
    assert path.parent == C.xdg.games_dir()
    assert ".." not in path.name
    assert C.game_file("").name == "unknown.toml"


def test_invalid_toml_loads_fresh(xdg_env):
    C.game_file("1").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("1").write_text("[general\nappid = oops", encoding="utf-8")
    loaded = C.load("1")
    assert loaded.general.appid == "1"
    assert loaded.env.vars == {}


def test_wrong_shaped_sections_load_fresh(xdg_env):
    C.game_file("2").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("2").write_text(
        'general = "nope"\n[env]\nvars = [1, 2]\n[pre_post]\ntimeout = "soon"\npre_args = "x"\n',
        encoding="utf-8",
    )
    loaded = C.load("2")
    assert loaded.general.custom_executable == ""
    assert loaded.env.vars == {}
    assert loaded.pre_post.timeout == 60
    assert loaded.pre_post.pre_args == []


def test_prepare_fresh_prefix(monkeypatch, tmp_path):
    from tkarcade import proton as pm

    pfx = tmp_path / "compatdata" / "70" / "pfx"
    pfx.mkdir(parents=True)
    (pfx / "save.dat").write_text("x")
    monkeypatch.setenv("STEAM_COMPAT_DATA_PATH", str(tmp_path / "compatdata" / "70"))
    assert pm.prepare_fresh_prefix("70") == (True, [])
    assert not (tmp_path / "compatdata" / "70").exists()
    assert pm.prepare_fresh_prefix("70")[0] is True
    assert "nothing to delete" in pm.prepare_fresh_prefix("70")[1][0]
    monkeypatch.delenv("STEAM_COMPAT_DATA_PATH")
    ok, warnings = pm.prepare_fresh_prefix("70")
    assert ok is False and "missing" in warnings[0]


def test_prepare_fresh_prefix_refuses_non_prefix(monkeypatch, tmp_path):
    from tkarcade import proton as pm

    victim = tmp_path / "precious"
    victim.mkdir()
    (victim / "save.dat").write_text("x")
    monkeypatch.setenv("STEAM_COMPAT_DATA_PATH", str(victim))
    ok, warnings = pm.prepare_fresh_prefix("70")
    assert ok is False and "refused" in warnings[0]
    assert (victim / "save.dat").exists()  # untouched
    nested = tmp_path / "steamapps" / "common" / "70"
    nested.mkdir(parents=True)
    monkeypatch.setenv("STEAM_COMPAT_DATA_PATH", str(nested))
    ok, warnings = pm.prepare_fresh_prefix("70")
    assert ok is False and "refused" in warnings[0]
    assert nested.exists()


def test_prepare_fresh_prefix_refuses_another_game(monkeypatch, tmp_path):
    from tkarcade import proton as pm

    other = tmp_path / "compatdata" / "71"
    (other / "pfx").mkdir(parents=True)
    monkeypatch.setenv("STEAM_COMPAT_DATA_PATH", str(other))
    ok, warnings = pm.prepare_fresh_prefix("70")
    assert ok is False and "refused" in warnings[0]
    assert (other / "pfx").exists()
    assert pm.prepare_fresh_prefix("local-70")[0] is False
    assert (other / "pfx").exists()


def test_prepare_fresh_prefix_uses_the_configured_prefix(monkeypatch, tmp_path):
    from tkarcade import proton as pm

    env_prefix = tmp_path / "compatdata" / "70"
    (env_prefix / "pfx").mkdir(parents=True)
    configured = tmp_path / "custom" / "compatdata" / "70"
    (configured / "pfx").mkdir(parents=True)
    monkeypatch.setenv("STEAM_COMPAT_DATA_PATH", str(env_prefix))
    assert pm.prepare_fresh_prefix("70", str(configured)) == (True, [])
    assert not configured.exists()
    assert (env_prefix / "pfx").exists()


def test_prepare_fresh_prefix_refuses_a_symlink(monkeypatch, tmp_path):
    from tkarcade import proton as pm

    real = tmp_path / "real"
    (real / "pfx").mkdir(parents=True)
    link = tmp_path / "compatdata" / "70"
    link.parent.mkdir()
    link.symlink_to(real, target_is_directory=True)
    monkeypatch.setenv("STEAM_COMPAT_DATA_PATH", str(link))
    ok, warnings = pm.prepare_fresh_prefix("70")
    assert ok is False and "symlink" in warnings[0]
    assert link.is_symlink() and (real / "pfx").exists()


def test_sections_covered_by_key_map():
    assert set(C.to_toml_dict(C.GameConfig())) == set(C.SECTION_KEYS)


def test_save_stamps_installed_at(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "424242"
    path = C.save(cfg)
    stamp = C.load("424242").general.installed_at
    assert stamp and C.installed_stamp(path)
    cfg = C.load("424242")
    cfg.general.installed_at = "2026-01-02T03:04:05-03:00"
    C.save(cfg)
    assert C.load("424242").general.installed_at == "2026-01-02T03:04:05-03:00"


def test_save_backfills_installed_at_from_birth_time(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-old"
    path = C.save(cfg)
    text = "\n".join(
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.startswith("installed_at")
    )
    path.write_text(text + "\n", encoding="utf-8")
    expected = C.installed_stamp(path)
    C.save(C.load("local-old"))
    assert C.load("local-old").general.installed_at == expected


def test_defaults_and_diff_skip_installed_at(xdg_env):
    defaults = C.load_defaults()
    defaults.general.installed_at = "2020-01-01T00:00:00+00:00"
    C.save_defaults(defaults)
    assert C.load_defaults().general.installed_at == ""
    cfg = C.GameConfig()
    cfg.general.appid = "70"
    C.save(cfg)
    assert "installed_at" not in C.diff_vs_defaults(C.load("70"))


def test_export_import_roundtrip(xdg_env, tmp_path):
    cfg = C.GameConfig()
    cfg.general.appid = "21"
    cfg.env.vars = {"A": "1"}
    C.save(cfg)
    C.save_defaults(C.GameConfig())
    C.save_categories([C.Category("Action", "applications-games")])
    C.save_tags(["Co-op", "Retro"])
    dest = tmp_path / "backup.tar.gz"
    saved = C.export_configs(dest)
    assert saved.exists()
    (C.game_file("21")).unlink()
    C.xdg.defaults_file().unlink()
    C.categories_file().unlink()
    C.tags_file().unlink()
    imported = C.import_configs(dest)
    assert imported == ["21"]
    assert C.load("21").env.vars == {"A": "1"}
    assert [(c.name, c.icon) for c in C.load_categories()] == [("Action", "applications-games")]
    assert C.load_tags() == ["Co-op", "Retro"]


def test_imported_hook_games_are_named(xdg_env, tmp_path):
    """An imported config with a pre/post command is flagged by name."""
    hooked = C.GameConfig()
    hooked.general.appid = "local-hook"
    hooked.pre_post.pre_command = "/bin/true"
    C.save(hooked)
    plain = C.GameConfig()
    plain.general.appid = "local-plain"
    C.save(plain)
    dest = tmp_path / "backup.tar.gz"
    C.export_configs(dest)
    C.game_file("local-hook").unlink()
    C.game_file("local-plain").unlink()
    imported = C.import_configs(dest)
    assert C.games_with_hooks(imported) == ["local-hook"]


def test_update_lock_keeps_simultaneous_writers(xdg_env):
    """Two threaded updates to one game keep both changes."""
    import threading
    import time

    cfg = C.GameConfig()
    cfg.general.appid = "local-race"
    C.save(cfg)

    def writer(key):
        def mutate(current):
            time.sleep(0.05)  # widen the load-save window
            current.env.vars[key] = "1"
            return True

        C.update("local-race", mutate)

    threads = [threading.Thread(target=writer, args=(key,)) for key in ("A", "B")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert C.load("local-race").env.vars == {"A": "1", "B": "1"}


def test_export_import_includes_artwork(xdg_env, tmp_path):
    """Include Artwork adds grids, the manifest and manual slots; import restores them."""
    import tarfile

    cfg = C.GameConfig()
    cfg.general.appid = "local-art"
    cfg.general.name = "Art"
    C.save(cfg)
    cache = C.xdg.app_cache_dir()
    grid = cache / "grids" / "local-art.png"
    manifest = cache / "grids" / "local-art.json"
    manual = cache / "artwork" / "local-art" / "icon.png"
    for path, data in (
        (grid, b"cover"),
        (manifest, b'{"cover": "steam"}'),
        (manual, b"icon"),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    dest = tmp_path / "backup.tar.gz"
    C.export_configs(dest)
    with tarfile.open(dest) as tar:
        assert not any(name.startswith("cache/") for name in tar.getnames())

    C.export_configs(dest, include_artwork=True)
    with tarfile.open(dest) as tar:
        names = set(tar.getnames())
    assert {
        "cache/grids/local-art.png",
        "cache/grids/local-art.json",
        "cache/artwork/local-art/icon.png",
    } <= names

    for path in (grid, manifest, manual):
        path.unlink()
    manual.parent.rmdir()
    imported = C.import_configs(dest)
    assert imported == ["local-art"]
    assert grid.read_bytes() == b"cover"
    assert manifest.read_bytes() == b'{"cover": "steam"}'
    assert manual.read_bytes() == b"icon"


def test_export_selected_appids_limits_games_and_art(xdg_env, tmp_path):
    """A selected export carries only those configs, profiles and art."""
    import tarfile

    for appid in ("local-a", "local-b"):
        cfg = C.GameConfig()
        cfg.general.appid = appid
        cfg.general.name = appid
        C.save(cfg)
        grid = C.xdg.app_cache_dir() / "grids" / f"{appid}.png"
        grid.parent.mkdir(parents=True, exist_ok=True)
        grid.write_bytes(b"x")
    C.save_preferences(C.load_preferences())
    dest = tmp_path / "selected.tar.gz"
    C.export_configs(dest, include_artwork=True, appids=["local-a"])
    with tarfile.open(dest) as tar:
        names = set(tar.getnames())
    assert "games/local-a.toml" in names
    assert "games/local-b.toml" not in names
    assert "cache/grids/local-a.png" in names
    assert "cache/grids/local-b.png" not in names
    assert "preferences.toml" in names or "defaults.toml" in names
    try:
        C.export_configs(dest, appids=[])
    except ValueError:
        pass
    else:
        raise AssertionError("empty selection accepted")


def test_import_ignores_cache_paths_outside_the_roots(xdg_env, tmp_path):
    """A cache member may only land in grids/ or artwork/<game>/."""
    import io
    import tarfile

    evil = tmp_path / "evil.tar.gz"
    with tarfile.open(evil, "w:gz") as tar:
        for name, data in (
            ("games/local-evil.toml", b"x"),
            ("cache/grids/ok.png", b"ok"),
            ("cache/grids/../../escape.png", b"bad"),
            ("cache/artwork/a/b/c.png", b"bad"),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    C.import_configs(evil)
    cache = C.xdg.app_cache_dir()
    assert (cache / "grids" / "ok.png").read_bytes() == b"ok"
    assert not (C.xdg.app_config_dir() / "escape.png").exists()
    assert not (cache / "escape.png").exists()
    assert not (cache / "artwork" / "a").exists()


def test_save_drops_legacy_general_keys(xdg_env):
    """Stale game_type/platform/environment/appid leave the file; extras stay."""
    import tomllib

    games = C.xdg.games_dir()
    games.mkdir(parents=True, exist_ok=True)
    path = games / "local-legacy.toml"
    path.write_text(
        '[general]\nname = "Legacy"\ngame_type = "native"\nplatform = "PC"\n'
        'environment = "proton"\nappid = "123"\nfuture_key = "keep"\n\n'
        '[runtime]\ntype = "native"\n',
        encoding="utf-8",
    )
    C.save(C.load("local-legacy"))
    general = tomllib.loads(path.read_text(encoding="utf-8"))["general"]
    assert not {"game_type", "platform", "environment", "appid"} & general.keys()
    assert general["future_key"] == "keep"
    assert tomllib.loads(path.read_text(encoding="utf-8"))["runtime"]["type"] == "native"


def test_import_rejects_junk(xdg_env, tmp_path):
    import io
    import tarfile

    evil = tmp_path / "evil.tar.gz"
    with tarfile.open(evil, "w:gz") as tar:
        for name in ("../escape.toml", "/abs.toml", "notes.txt"):
            info = tarfile.TarInfo(name)
            data = b"x"
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    try:
        C.import_configs(evil)
    except ValueError:
        pass
    else:
        raise AssertionError("junk archive accepted")
    assert C.list_appids() == []


def test_import_rejects_unsafe_game_stem(xdg_env, tmp_path):
    """A stem safe_stem rewrites would load through another game's file."""
    import io
    import tarfile

    evil = tmp_path / "evil.tar.gz"
    with tarfile.open(evil, "w:gz") as tar:
        for name in ("games/a b.toml", "games/a_b.toml"):
            info = tarfile.TarInfo(name)
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(ValueError):
        C.import_configs(evil)
    assert C.list_appids() == []


def test_import_member_caps():
    import tarfile

    def member(name, size):
        info = tarfile.TarInfo(name)
        info.size = size
        return info

    with pytest.raises(ValueError):
        C._check_import_members([member("games/x.toml", C._IMPORT_MAX_MEMBER_BYTES + 1)])
    with pytest.raises(ValueError):
        C._check_import_members(
            [member(f"games/g{i}.toml", C._IMPORT_MAX_MEMBER_BYTES) for i in range(60)]
        )
    with pytest.raises(ValueError):
        C._check_import_members([member("games/x.toml", 1), member("games/x.toml", 1)])


def test_import_missing_file(xdg_env, tmp_path):
    try:
        C.import_configs(tmp_path / "nope.tar.gz")
    except ValueError:
        pass
    else:
        raise AssertionError("missing file accepted")


def test_as_bool_strings(xdg_env):
    assert C._as_bool("false", True) is False
    assert C._as_bool("0", True) is False
    assert C._as_bool("off", True) is False
    assert C._as_bool("true", False) is True
    assert C._as_bool("YES", False) is True
    assert C._as_bool("maybe", True) is True
    assert C._as_bool("maybe", False) is False
    assert C._as_bool(1, False) is True


def test_string_bools_in_toml(xdg_env):
    from tkarcade import xdg as xdgmod

    xdgmod.games_dir().mkdir(parents=True, exist_ok=True)
    (xdgmod.games_dir() / "72.toml").write_text(
        '[general]\nappid = "72"\n[gamemode]\nferal_gamemode = "false"\n', encoding="utf-8"
    )
    assert C.load("72").gamemode.feral_gamemode is False


def test_metadata_region_and_status_are_normalized(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.metadata.region = "asia"
    cfg.metadata.status = "finished"
    C.save(cfg)
    assert C.load("local-doom").metadata.region == ""
    assert C.load("local-doom").metadata.status == ""

    back = C.load("local-doom")
    back.metadata.region = "eu"
    back.metadata.status = "playing"
    C.save(back)
    back = C.load("local-doom")
    assert back.metadata.region == "eu"
    assert back.metadata.status == "playing"


def test_metadata_locks_are_normalized(xdg_env):
    assert C.normalize_locked_fields("Developer, description ,bogus,developer") == (
        "description,developer"
    )
    assert C.normalize_locked_fields(["version", "date"]) == "version,date"
    assert C.normalize_locked_fields("Tags, developer") == "developer,tags"
    assert C.normalize_locked_fields("") == ""
    assert C.normalize_locked_fields(None) == ""

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.metadata.locked = "status,unknown,genre"
    C.save(cfg)
    assert C.load("local-doom").metadata.locked == "genre,status"


def test_metadata_steam_appid_is_digits_only(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.metadata.steam_appid = "steam-620"
    C.save(cfg)
    assert C.load("local-doom").metadata.steam_appid == ""

    cfg = C.load("local-doom")
    cfg.metadata.steam_appid = " 620 "
    C.save(cfg)
    assert C.load("local-doom").metadata.steam_appid == "620"


def test_metadata_vndb_id_is_normalized(xdg_env):
    assert C.normalize_vndb_id("v2002") == "v2002"
    assert C.normalize_vndb_id("V2002") == "v2002"
    assert C.normalize_vndb_id("2002") == "v2002"
    assert C.normalize_vndb_id("https://vndb.org/v2002") == "v2002"
    assert C.normalize_vndb_id("https://vndb.org/v2002/") == "v2002"
    assert C.normalize_vndb_id("Steins;Gate") == ""
    assert C.normalize_vndb_id(None) == ""

    cfg = C.GameConfig()
    cfg.general.appid = "local-sg"
    cfg.metadata.vndb_id = "V2002"
    C.save(cfg)
    assert C.load("local-sg").metadata.vndb_id == "v2002"


def test_metadata_vndb_release_is_normalized(xdg_env):
    assert C.normalize_vndb_release("r1234") == "r1234"
    assert C.normalize_vndb_release("R1234") == "r1234"
    assert C.normalize_vndb_release("1234") == "r1234"
    assert C.normalize_vndb_release("https://vndb.org/r1234") == "r1234"
    assert C.normalize_vndb_release("https://vndb.org/r1234/") == "r1234"
    assert C.normalize_vndb_release("v2002") == ""
    assert C.normalize_vndb_release(None) == ""

    cfg = C.GameConfig()
    cfg.general.appid = "local-sg"
    cfg.metadata.vndb_id = "v2002"
    cfg.metadata.vndb_release = "R1234"
    C.save(cfg)
    assert C.load("local-sg").metadata.vndb_release == "r1234"
    # A release without its visual novel is not identity: load drops it.
    cfg.metadata.vndb_id = ""
    C.save(cfg)
    assert C.load("local-sg").metadata.vndb_release == ""


def test_metadata_igdb_id_is_normalized(xdg_env):
    assert C.normalize_igdb_id("1145360") == "1145360"
    assert C.normalize_igdb_id(" 1145360 ") == "1145360"
    assert C.normalize_igdb_id("hades") == ""
    assert C.normalize_igdb_id("-1") == ""
    assert C.normalize_igdb_id(None) == ""

    cfg = C.GameConfig()
    cfg.general.appid = "local-hades"
    cfg.metadata.igdb_id = " 1145360 "
    C.save(cfg)
    assert C.load("local-hades").metadata.igdb_id == "1145360"


def test_metadata_tags_are_normalized(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.metadata.tags = ["Action", " action ", "", "Indie"]
    C.save(cfg)
    assert C.load("local-doom").metadata.tags == ["Action", "Indie"]


def test_metadata_links_are_cleaned_and_roundtrip(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.metadata.links = [
        {"name": "Steam", "url": " https://store.steampowered.com/app/570/ "},
        {"name": "Duplicate", "url": "https://store.steampowered.com/app/570/"},
        {"name": "No URL", "url": ""},
        {"url": "https://vndb.org/v2002"},
        "junk",
    ]
    C.save(cfg)
    assert C.load("local-doom").metadata.links == [
        {"name": "Steam", "url": "https://store.steampowered.com/app/570/"},
        {"name": "vndb.org", "url": "https://vndb.org/v2002"},
    ]
    assert C.clean_links("junk") == []


def test_preferences_igdb_credentials_round_trip(xdg_env):
    prefs = C.Preferences()
    prefs.igdb_client_id = "cid"
    prefs.igdb_client_secret = "sec"
    C.save_preferences(prefs)
    back = C.load_preferences()
    assert back.igdb_client_id == "cid"
    assert back.igdb_client_secret == "sec"


def test_artwork_provider_accepts_igdb(xdg_env):
    assert C.normalize_artwork_provider("igdb") == "igdb"
    assert C.normalize_artwork_provider(" IGDB ") == "igdb"
    assert C.normalize_artwork_provider("vndb") == "vndb"
    assert C.normalize_artwork_provider("gog") == ""

    prefs = C.Preferences()
    prefs.artwork_source = "igdb"
    C.save_preferences(prefs)
    assert C.load_preferences().artwork_source == "igdb"

    prefs.artwork_source = "vndb"
    C.save_preferences(prefs)
    assert C.load_preferences().artwork_source == "vndb"


def test_hide_explicit_artwork_roundtrips_and_defaults_off(xdg_env):
    assert C.load_preferences().hide_explicit_artwork is False
    prefs = C.load_preferences()
    prefs.hide_explicit_artwork = True
    C.save_preferences(prefs)
    assert C.load_preferences().hide_explicit_artwork is True


def test_backdrop_visibility_limits(xdg_env):
    """Visibility is a 10-60 percent int; garbage falls back to 30."""
    assert C.clean_backdrop_visibility(5) == 10
    assert C.clean_backdrop_visibility(99) == 60
    assert C.clean_backdrop_visibility("x") == 30
    assert C.Preferences().backdrop_visibility == 30
    prefs = C.Preferences()
    prefs.backdrop_visibility = 0
    C.save_preferences(prefs)
    assert C.load_preferences().backdrop_visibility == 10
    prefs.backdrop_visibility = 200
    C.save_preferences(prefs)
    assert C.load_preferences().backdrop_visibility == 60


def test_preferences_invalid_values(xdg_env):
    from tkarcade import xdg as xdgmod

    xdgmod.app_config_dir().mkdir(parents=True, exist_ok=True)
    xdgmod.preferences_file().write_text(
        '[ui]\nshow_preview = "no"\ntray_icon = "rainbow"\ntray_enable = true\n'
        'minimize_to_tray = true\ncolumn_layout_version = "x"\n',
        encoding="utf-8",
    )
    back = C.load_preferences()
    assert back.show_preview is False
    assert back.tray_icon == "normal"
    assert back.minimize_to_tray is True
    assert back.column_layout_version == 0


def test_tray_actions_clear_when_tray_disabled(xdg_env):
    from tkarcade import xdg as xdgmod

    xdgmod.app_config_dir().mkdir(parents=True, exist_ok=True)
    xdgmod.preferences_file().write_text(
        "[ui]\ntray_enable = false\nminimize_to_tray = true\n"
        "close_to_tray = true\nclose_to_tray_on_game_start = true\n",
        encoding="utf-8",
    )
    back = C.load_preferences()
    assert back.minimize_to_tray is False
    assert back.close_to_tray is False
    assert back.close_to_tray_on_game_start is False


#: Every persisted leaf field, set to a distinctive value that sits inside
#: the documented range. A load that silently drops or re-clamps one of
#: them (a bound narrower than what the writers produce: the column-width
#: map was capped at 5 logicals while the table writes 13) fails
#: test_every_field_roundtrips below.
_GAME_FIELDS = {
    "general.name": "Test Name",
    "general.custom_executable": "/tmp/opencode/exe",
    "runtime.type": "proton",
    "general.show_menu": True,
    "general.menu_timeout": 42,
    "general.custom_prefix": "zink-run",
    "general.categories": ["Action", "Retro"],
    "general.launch_args": "--foo --bar",
    "general.launch_cwd": "/tmp/opencode/cwd",
    "general.installed_at": "2026-01-02T03:04:05-03:00",
    "metadata.version": "v0.3.5",
    "metadata.date": "2026-10-29",
    "metadata.tag": "Beta",
    "metadata.description": "A synopsis.",
    "metadata.developer": "id Software",
    "metadata.publisher": "Bethesda",
    "metadata.genre": "Action; Shooter",
    "metadata.series": "Doom",
    "metadata.age_ratings": ["PEGI 12", "ESRB T"],
    "metadata.region": "world",
    "metadata.status": "completed",
    "metadata.locked": "description,developer",
    "metadata.steam_appid": "620",
    "metadata.tags": ["Co-op", "RPG"],
    "env.vars": {"A": "1", "B": "two words"},
    "pre_post.pre_command": "prescript",
    "pre_post.pre_args": ["a", "b"],
    "pre_post.post_command": "postscript",
    "pre_post.post_args": ["c"],
    "pre_post.timeout": 90,
    "pre_post.run_in_shell": True,
    "gamemode.feral_gamemode": True,
    "gamemode.cachyos_game_performance": True,
    "gamescope.enable": True,
    "gamescope.args": "-f -H 1080",
    "mangohud.enable": True,
    "mangohud.args": "-x",
    "mangohud.config_file": "custom.conf",
    "mangohud.fps_limit": 120,
    "ludusavi.enable": True,
    "ludusavi.restore": False,
    "ludusavi.backup": False,
    "ludusavi.name_override": "Alt Name",
    "ludusavi.use_gui": False,
    "nightlight.disable_during_game": True,
    "nightlight.provider": "plasma",
    "display.provider": "x11",
    "display.output": "HDMI-A-1",
    "display.mode": "1920x1080@144",
    "display.dip_seconds": 12,
    "notifications.notify_on_launch": False,
    "notes.text": "line1\nline2",
    "debug.proton_log": True,
    "debug.winedebug": "+all",
    "session.inhibit_idle": True,
    "network.block_internet": True,
    "runtime.fresh_prefix": True,
    "runtime.winetricks_verbs": ["corefonts"],
    "runtime.prefix": "/tmp/opencode/prefix",
    "runtime.prefix_exact": True,
    "runtime.tool": "GE-Proton9-1",
    "runtime.prefix_name": "Doom Eternal",
    "runtime.steam_runtime": "sniper",
    "store.kind": "gog",
    "store.id": "1207658691",
    "graphics.dxvk": True,
    "graphics.dxvk_version": "v2.6.2",
    "graphics.vkd3d": "proton",
    "graphics.vkd3d_version": "v2.13",
    "audio.sink": "alsa_output.pci-0000_00_1f.3.analog-stereo",
    "rtupscale.enable": True,
    "rtupscale.args": "--scale",
    "artwork.icon": "/tmp/opencode/i.png",
    "artwork.cover": "/tmp/opencode/c.png",
    "artwork.banner": "/tmp/opencode/b.png",
    "artwork.provider": "sgdb",
    "artwork.artwork_appid": "123",
}

_PREF_FIELDS = {
    "show_preview": False,
    "library_backdrop": True,
    "background_preview": True,
    "backdrop_visibility": 45,
    "backdrop_bold": True,
    "library_view": "cards",
    "list_art": "banner",
    "card_columns": 5,
    "show_dependency_status": False,
    "tray_enable": True,
    "tray_icon": "mono",
    "minimize_to_tray": True,
    "close_to_tray": True,
    "close_to_tray_on_game_start": True,
    "sgdb_api_key": "secret-key",
    "artwork_source": "sgdb",
    "hide_explicit_artwork": True,
    "column_order": "1,2,3,4,5,6,7,8,9,10,11",
    "hidden_columns": "4,5",
    "column_widths": "1=210,2=90,11=150",
    "column_layout_version": 1,
    "tag_filter": ["Co-op", "RPG"],
    "tag_match_any": True,
    "tray_quick_launch": False,
    "tray_quick_count": 7,
    "language": "pt_BR",
    "main_window_size": "1600x900",
    "main_window_maximized": True,
    "drawer_mode": "overlay",
    "drawer_collapsed": False,
    "prefix_base": "/tmp/opencode/prefixes",
    "wine_versions": "wine-a=/tmp/opencode/wine:wine-b=/tmp/opencode/wine-b",
    "wine_default": "wine-a",
    "proton_default": "GE-Proton9-1",
    "dxvk_default": "dxvk-2.7.1",
    "vkd3d_default": "",
    "dxvk_source": "sarek",
    "vkd3d_source": "custom:Someone/vkd3d-fork",
}


def _walk(obj, path):
    for part in path.split("."):
        obj = getattr(obj, part)
    return obj


def test_every_field_roundtrips(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "424242"
    for path, value in _GAME_FIELDS.items():
        target = _walk(cfg, path.rpartition(".")[0]) if "." in path else cfg
        setattr(target, path.rpartition(".")[2], value)
    cfg.extra = {"future": {"k": "v"}}
    C.save(cfg)
    back = C.load("424242")
    for path, value in _GAME_FIELDS.items():
        assert _walk(back, path) == value, f"{path} did not survive save/load"
    assert back.extra == {"future": {"k": "v"}}

    prefs = C.Preferences()
    for name, value in _PREF_FIELDS.items():
        setattr(prefs, name, value)
    C.save_preferences(prefs)
    loaded = C.load_preferences()
    for name, value in _PREF_FIELDS.items():
        assert getattr(loaded, name) == value, f"{name} did not survive save/load"


def test_prefix_dir_resolution(xdg_env, monkeypatch):
    from tkarcade import xdg as xdgmod

    monkeypatch.setenv("XDG_DATA_HOME", "/tmp/opencode/data")
    assert C.prefix_dir("local-doom") == Path(
        "/tmp/opencode/data/tkarcade/prefixes/local/local-doom"
    )
    assert C.prefix_dir("itch-fjords") == Path(
        "/tmp/opencode/data/tkarcade/prefixes/itch/itch-fjords"
    )
    assert C.prefix_dir("../evil") == Path("/tmp/opencode/data/tkarcade/prefixes/local/evil")
    assert C.prefix_dir("local-doom", base="/tmp/opencode/base") == Path(
        "/tmp/opencode/base/local/local-doom"
    )
    # The per-game dir is the base: the prefix is always a subfolder.
    assert C.prefix_dir("local-doom", per_game="/tmp/opencode/custom") == Path(
        "/tmp/opencode/custom/local/local-doom"
    )
    assert C.prefix_dir("local-doom", base="/tmp/opencode/base", name="Doom Eternal") == Path(
        "/tmp/opencode/base/local/DoomEternal"
    )
    # The explicit name wins over the game name, which wins over the AppID.
    assert C.prefix_dir(
        "local-doom", per_game="/tmp/opencode/custom", name="Friendly Doom"
    ) == Path("/tmp/opencode/custom/local/FriendlyDoom")
    assert C.prefix_dir("local-doom", game_name="TK's good-game_1") == Path(
        "/tmp/opencode/data/tkarcade/prefixes/local/TKsGoodGame1"
    )
    assert C.prefix_dir("local-doom", name="Doom Eternal", game_name="Other") == Path(
        "/tmp/opencode/data/tkarcade/prefixes/local/DoomEternal"
    )
    assert C.prefix_dir("local-doom", game_name="!!!") == Path(
        "/tmp/opencode/data/tkarcade/prefixes/local/local-doom"
    )
    # Blank or dot-only names fall back to the safe AppID.
    assert C.prefix_dir("local-doom", name="   ") == Path(
        "/tmp/opencode/data/tkarcade/prefixes/local/local-doom"
    )
    assert C.prefix_dir("local-doom", name="../") == Path(
        "/tmp/opencode/data/tkarcade/prefixes/local/local-doom"
    )
    assert C.legacy_prefix_dir("local-doom", name="Doom") == Path(
        "/tmp/opencode/data/tkarcade/prefixes/Doom"
    )
    assert xdgmod.default_prefix_base() == Path("/tmp/opencode/data/tkarcade/prefixes")


def test_prefix_target_resolution(xdg_env, monkeypatch, tmp_path):
    compatdata = tmp_path / "steamapps" / "compatdata" / "77"
    compatdata.mkdir(parents=True)
    monkeypatch.setenv("STEAM_ROOT", str(tmp_path))

    steam = C.GameConfig()
    steam.general.appid = "steam-77"
    assert C.prefix_target("steam-77", steam) == C.PrefixTarget(
        compatdata, compatdata / "pfx", False
    )
    assert C.prefix_target("steam-78", steam) is None  # never launched

    steam.runtime.prefix = "~/custom-prefix"
    custom = Path.home() / "custom-prefix"
    assert C.prefix_target("steam-77", steam) == C.PrefixTarget(custom, custom / "pfx", True)

    local = C.GameConfig()
    local.general.appid = "local-doom"
    local.general.name = "Doom"
    local.runtime.prefix = str(tmp_path / "base")
    prefix = tmp_path / "base" / "local" / "Doom"
    assert C.prefix_target("local-doom", local) == C.PrefixTarget(prefix, prefix, True)

    itch = C.GameConfig()
    itch.general.appid = "itch-fjords"
    itch.general.name = "FJORDS"
    itch.runtime.prefix = str(tmp_path / "base")
    itch_prefix = tmp_path / "base" / "itch" / "FJORDS"
    assert C.prefix_target("itch-fjords", itch) == C.PrefixTarget(itch_prefix, itch_prefix, True)

    # An imported prefix is the WINEPREFIX itself and stays unmanaged.
    external = tmp_path / "lutris" / "doom-prefix"
    local.runtime.prefix = str(external)
    local.runtime.prefix_exact = True
    assert C.prefix_target("local-doom", local) == C.PrefixTarget(external, external, False)

    prefs = C.load_preferences()
    prefs.prefix_base = str(tmp_path / "prefs")
    fallback = tmp_path / "prefs" / "local" / "local-gone"
    assert C.prefix_target("local-gone", None, prefs) == C.PrefixTarget(fallback, fallback, True)


def test_prefix_target_migrates_legacy_layout(xdg_env, tmp_path, monkeypatch):
    base = tmp_path / "base"
    old = base / "Doom"
    (old / "drive_c").mkdir(parents=True)
    (old / "system.reg").write_text("")
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.type = "wine"
    cfg.runtime.prefix = str(base)

    target = C.prefix_target("local-doom", cfg)
    new = base / "local" / "Doom"
    assert target == C.PrefixTarget(new, new, True)
    assert new.is_dir()
    assert not old.exists()


def test_prefix_target_migration_keeps_an_exact_prefix(xdg_env, tmp_path):
    base = tmp_path / "base"
    old = base / "Doom"
    (old / "drive_c").mkdir(parents=True)
    (old / "system.reg").write_text("")

    exact = C.GameConfig()
    exact.general.appid = "local-imported"
    exact.general.name = "Imported"
    exact.runtime.prefix = str(old)
    exact.runtime.prefix_exact = True
    C.save(exact)

    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    cfg.general.name = "Doom"
    cfg.runtime.type = "wine"
    cfg.runtime.prefix = str(base)

    target = C.prefix_target("local-doom", cfg)
    assert target == C.PrefixTarget(old, old, False)
    assert old.is_dir()
    assert not (base / "local" / "Doom").exists()


def test_folder_stem_normalises_readable_names():
    from tkarcade import xdg as xdgmod

    assert xdgmod.folder_stem("TK's good-game_1") == "TKsGoodGame1"
    assert xdgmod.folder_stem("Friendly Doom") == "FriendlyDoom"
    assert xdgmod.folder_stem("TK3DTests") == "TK3DTests"
    assert xdgmod.folder_stem("don\u2019t stop") == "DontStop"
    assert xdgmod.folder_stem("  ") == ""
    assert xdgmod.folder_stem("../") == ""
    assert xdgmod.folder_stem("") == ""


def test_iter_prefixes_only_complete_windows_prefixes(xdg_env, tmp_path):
    from tkarcade import xdg as xdgmod

    base = tmp_path / "prefixes"
    (base / "good" / "drive_c").mkdir(parents=True)
    (base / "good" / "system.reg").write_text("")
    (base / "incomplete" / "drive_c").mkdir(parents=True)
    (base / "plain").mkdir()
    (base / "file").write_text("")
    (base / "local" / "itchy" / "drive_c").mkdir(parents=True)
    (base / "local" / "itchy" / "system.reg").write_text("")
    (base / "local" / "broken").mkdir()
    (base / "itch" / "nogame").mkdir(parents=True)
    assert [p.name for p in xdgmod.iter_prefixes(str(base))] == ["good", "itchy"]
    assert xdgmod.iter_prefixes(str(tmp_path / "missing")) == []


def test_winetricks_runs_and_skips_repeat(xdg_env, fake_bin, monkeypatch, tmp_path):
    from tkarcade import proton as pm

    calls = tmp_path / "calls.log"
    fake_bin(
        "protontricks",
        f'#!/bin/sh\necho "$@" >> "{calls}"\nexit 0\n',
    )
    assert pm.run_winetricks("75", ["dotnet48", "vcrun2022"]) == []
    assert "75 -q dotnet48 vcrun2022" in calls.read_text()
    calls.unlink()
    assert pm.run_winetricks("75", ["vcrun2022", "dotnet48"]) == []
    assert not calls.exists()  # fingerprint skips reinstall
    assert "non-Steam" in pm.run_winetricks("abc", ["dotnet48"])[0]


def test_winetricks_missing_binary(xdg_env, monkeypatch, tmp_path):
    from tkarcade import proton as pm

    monkeypatch.setenv("PATH", str(tmp_path))
    assert "not found" in pm.run_winetricks("76", ["dotnet48"])[0]
    assert pm.run_winetricks("76", []) == []


def test_winetricks_gui_command(xdg_env, fake_bin, monkeypatch, tmp_path):
    from tkarcade import proton as pm

    exe = fake_bin("protontricks")
    assert pm.gui_command("620") == ([str(exe), "--gui", "620"], "")
    assert "Steam AppID" in pm.gui_command("local-doom")[1]
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    assert "Protontricks Was Not Found" in pm.gui_command("620")[1]


def test_diff_vs_defaults(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "90"
    assert C.diff_vs_defaults(cfg) == ""
    cfg.env.vars = {"A": "1"}
    diff = C.diff_vs_defaults(cfg)
    assert '"A" = "1"' in diff and diff.startswith("---")


def test_diff_hides_identity_fields(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "91"
    cfg.general.name = "My Game"
    cfg.general.profile = "Wine"
    assert C.diff_vs_defaults(cfg) == ""


def test_flavor_prefix_boundaries():
    from tkarcade import proton as pm

    assert pm.flavor("proton-cachyos-slr") == "cachyos"
    assert pm.flavor("GE-Proton9-15") == "ge"
    assert pm.flavor("DW-Proton Latest") == "dw"
    assert pm.flavor("dwproton-10") == "dw"
    assert pm.flavor("proton_9") == "valve"
    assert pm.flavor("generic-tool") == "valve"
    assert pm.flavor("") == "valve"


def test_menu_timeout_roundtrip_and_clamp(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "74"
    cfg.general.menu_timeout = 15
    C.save(cfg)
    assert C.load("74").general.menu_timeout == 15
    from tkarcade import xdg as xdgmod

    xdgmod.games_dir().mkdir(parents=True, exist_ok=True)
    (xdgmod.games_dir() / "75.toml").write_text(
        '[general]\nappid = "75"\nmenu_timeout = -5\n', encoding="utf-8"
    )
    assert C.load("75").general.menu_timeout == 0


def test_control_chars_roundtrip(xdg_env):
    import tomllib

    cfg = C.GameConfig()
    cfg.general.appid = "90"
    cfg.notes.text = "linha1\r\nlinha2\ttab\x1besc\x00nul"
    cfg.env.vars = {"K": "v\r2"}
    path = C.save(cfg)
    tomllib.loads(path.read_text(encoding="utf-8"))  # file stays parseable
    loaded = C.load("90")
    assert loaded.notes.text == cfg.notes.text
    assert loaded.env.vars == {"K": "v\r2"}


def test_quoted_keys_roundtrip(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "91"
    cfg.extra = {"future section": {'weird "key"': "kept"}}
    C.save(cfg)
    assert C.load("91").extra == {"future section": {'weird "key"': "kept"}}


def test_save_is_atomic_and_leaves_no_tmp(xdg_env, monkeypatch):
    cfg = C.GameConfig()
    cfg.general.appid = "92"
    cfg.notes.text = "first"
    C.save(cfg)
    path = C.game_file("92")
    before = path.read_text(encoding="utf-8")

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(C.os, "replace", boom)
    cfg.notes.text = "second"
    try:
        C.save(cfg)
    except OSError:
        pass
    else:
        raise AssertionError("save should propagate the failed rename")
    monkeypatch.undo()
    assert path.read_text(encoding="utf-8") == before  # original intact
    assert not list(path.parent.glob(".*.tmp"))  # no temp litter


def test_write_atomic_keeps_a_symlink(xdg_env, tmp_path):
    """A dotfiles symlink keeps pointing at its target after a write."""
    target = tmp_path / "real.toml"
    target.write_text("old", encoding="utf-8")
    link = tmp_path / "link.toml"
    link.symlink_to(target)
    C.write_atomic(link, "new")
    assert link.is_symlink()
    assert target.read_text(encoding="utf-8") == "new"


def test_save_leaves_a_concurrent_writer_temp_alone(xdg_env):
    """A live temp belongs to another process: deleting it loses its save."""
    cfg = C.GameConfig()
    cfg.general.appid = "93"
    C.save(cfg)
    path = C.game_file("93")
    live = path.parent / f".{path.name}.cafe.tmp"
    live.write_text("in flight", encoding="utf-8")
    cfg.notes.text = "second"
    C.save(cfg)
    assert live.read_text(encoding="utf-8") == "in flight"
    assert C.load("93").notes.text == "second"


def test_toml_error_reports_and_stays_quiet(xdg_env):
    assert C.toml_error(C.game_file("999")) is None  # missing file
    cfg = C.GameConfig()
    cfg.general.appid = "93"
    C.save(cfg)
    assert C.toml_error(C.game_file("93")) is None  # valid file
    C.game_file("94").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("94").write_text("[general\noops", encoding="utf-8")
    assert "table" in (C.toml_error(C.game_file("94")) or "")


def test_load_with_warning_missing_file(xdg_env):
    cfg, warning = C.load_with_warning("100")
    assert warning is None
    assert cfg.general.appid == "100"


def test_load_with_warning_valid_file(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "101"
    cfg.pre_post.pre_command = "/ok.sh"
    C.save(cfg)
    loaded, warning = C.load_with_warning("101")
    assert warning is None
    assert loaded.pre_post.pre_command == "/ok.sh"


def test_load_with_warning_invalid_toml(xdg_env):
    C.game_file("102").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("102").write_text("[general\nappid = oops", encoding="utf-8")
    loaded, warning = C.load_with_warning("102")
    assert loaded.general.appid == "102"  # falls back, keeps appid
    assert warning and "invalid TOML" in warning and "overwrite" in warning


def test_load_with_warning_unreadable_file(xdg_env, monkeypatch):
    cfg = C.GameConfig()
    cfg.general.appid = "103"
    C.save(cfg)

    def _denied(*a, **k):
        raise PermissionError("denied")

    monkeypatch.setattr(C.tomllib, "load", _denied)
    assert "unreadable" in (C.toml_error(C.game_file("103")) or "")
    loaded, warning = C.load_with_warning("103")
    assert loaded.general.appid == "103"
    assert warning and "could not be read" in warning


def test_preferences_unreadable_falls_back_to_defaults(xdg_env, monkeypatch):
    from tkarcade import xdg as xdgmod

    xdgmod.preferences_file().parent.mkdir(parents=True, exist_ok=True)
    xdgmod.preferences_file().write_text("[ui]\nshow_preview = false\n", encoding="utf-8")

    def _denied(*a, **k):
        raise PermissionError("denied")

    monkeypatch.setattr(C.tomllib, "load", _denied)
    prefs = C.load_preferences()  # must not raise: dialogs stay open
    assert prefs.show_preview is False


def test_save_keeps_a_copy_of_an_unparseable_config(xdg_env):
    path = C.game_file("130")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not toml [[[", encoding="utf-8")
    cfg = C.load("130")  # defaults, as the GUI would show
    C.save(cfg)
    backup = path.with_name(path.name + ".bak")
    assert backup.read_text(encoding="utf-8") == "not toml [[["
    assert C.toml_error(path) is None


def test_preferences_save_keeps_a_copy_of_an_unparseable_file(xdg_env):
    from tkarcade import xdg as xdgmod

    path = xdgmod.preferences_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[ui\nshow_preview = false\n", encoding="utf-8")
    C.save_preferences(C.load_preferences())
    backup = path.with_name(path.name + ".bak")
    assert backup.read_text(encoding="utf-8") == "[ui\nshow_preview = false\n"
    assert C.toml_error(path) is None


def test_non_utf8_config_warns_instead_of_raising(xdg_env):
    path = C.game_file("131")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'[general]\nname = "caf\xe9"\n')
    assert C.toml_error(path)
    cfg, warning = C.load_with_warning("131")
    assert cfg.general.appid == "131"
    assert warning
    assert C.load("131").general.appid == "131"  # must not raise


def test_empty_config_is_reported_and_backed_up(xdg_env):
    path = C.game_file("140")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    assert C.toml_error(path)
    cfg, warning = C.load_with_warning("140")
    assert warning
    C.save(cfg)
    assert path.with_name(path.name + ".bak").exists()
    assert C.toml_error(path) is None


def test_export_closes_the_file_when_fchmod_fails(xdg_env, tmp_path, monkeypatch):
    import os

    opened = []
    real_open = os.open

    def tracking_open(path, flags, mode=0o777):
        fd = real_open(path, flags, mode)
        opened.append(fd)
        return fd

    def fail_fchmod(fd, mode):
        raise OSError("fchmod failed")

    monkeypatch.setattr(C.os, "open", tracking_open)
    monkeypatch.setattr(C.os, "fchmod", fail_fchmod)
    with pytest.raises(OSError, match="fchmod failed"):
        C.export_configs(tmp_path / "x.tar.gz")
    with pytest.raises(OSError):
        os.fstat(opened[-1])


def test_import_ignores_a_symlinked_game_config(xdg_env, tmp_path):
    import io
    import tarfile

    archive = tmp_path / "evil.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        link = tarfile.TarInfo("games/local-x.toml")
        link.type = tarfile.SYMTYPE
        link.linkname = "../tags.toml"
        tar.addfile(link)
        data = b'[general]\nname = "Defaults"\n'
        entry = tarfile.TarInfo("defaults.toml")
        entry.size = len(data)
        tar.addfile(entry, io.BytesIO(data))

    assert C.import_configs(archive) == []
    assert not C.game_file("local-x").exists()


def test_needs_newer_app(xdg_env):
    assert C.needs_newer_app(C.game_file("120")) is False  # missing
    C.game_file("120").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("120").write_text("not toml [[[", encoding="utf-8")
    assert C.needs_newer_app(C.game_file("120")) is False  # unparsable
    cfg = C.GameConfig()
    cfg.general.appid = "121"
    C.save(cfg)
    assert C.needs_newer_app(C.game_file("121")) is False  # current stamp
    C.game_file("122").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("122").write_text(
        '[general]\nappid = "122"\nconfig_version = 999\n', encoding="utf-8"
    )
    assert C.needs_newer_app(C.game_file("122")) is True


def test_load_effective_no_selection_uses_live(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "111"
    cfg.pre_post.pre_command = "/live.sh"
    C.save(cfg)
    assert C.load_effective("111").pre_post.pre_command == "/live.sh"


def test_column_layout_prefs_roundtrip(xdg_env):
    prefs = C.load_preferences()
    prefs.column_order = "0,2,1,3"
    prefs.hidden_columns = "2"
    C.save_preferences(prefs)
    back = C.load_preferences()
    assert back.column_order == "0,2,1,3"
    assert back.hidden_columns == "2"
    prefs.hidden_columns = "x,1,,2"
    C.save_preferences(prefs)
    assert C.load_preferences().hidden_columns == "1,2"


def test_column_width_prefs_roundtrip(xdg_env):
    prefs = C.load_preferences()
    prefs.column_widths = "1=210,2=90"
    C.save_preferences(prefs)
    assert C.load_preferences().column_widths == "1=210,2=90"
    # Every logical column of the 14-column table survives (0-13); only
    # out-of-range widths and unknown logics are dropped.
    prefs.column_widths = "x,1=5,2=99,9=50,3=3000,12=100,13=100,14=100"
    C.save_preferences(prefs)
    assert C.load_preferences().column_widths == "2=99,9=50,12=100,13=100"
    prefs.column_widths = "6=140,7=120,11=95"
    C.save_preferences(prefs)
    assert C.load_preferences().column_widths == "6=140,7=120,11=95"


def test_drawer_collapsed_prefs_roundtrip(xdg_env):
    prefs = C.load_preferences()
    assert prefs.drawer_collapsed is True
    prefs.drawer_collapsed = False
    C.save_preferences(prefs)
    assert C.load_preferences().drawer_collapsed is False


def test_tray_quick_prefs_roundtrip(xdg_env):
    prefs = C.load_preferences()
    assert prefs.tray_quick_launch is True and prefs.tray_quick_count == 5
    prefs.tray_quick_launch = False
    prefs.tray_quick_count = 99
    C.save_preferences(prefs)
    back = C.load_preferences()
    assert back.tray_quick_launch is False and back.tray_quick_count == 10
    prefs.tray_quick_count = 0
    C.save_preferences(prefs)
    assert C.load_preferences().tray_quick_count == 1


def test_config_version_stamped_and_legacy_loads(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "190"
    C.save(cfg)
    assert "config_version = 1" in C.game_file("190").read_text()
    C.game_file("191").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("191").write_text('[general]\nappid = "191"\n', encoding="utf-8")
    assert C.load("191").general.appid == "191"  # pre-versioning loads as-is


def test_config_version_newer_raises(xdg_env):
    C.game_file("192").parent.mkdir(parents=True, exist_ok=True)
    C.game_file("192").write_text(
        '[general]\nappid = "192"\nconfig_version = 99\n', encoding="utf-8"
    )
    try:
        C.load("192")
    except C.ConfigVersionError as e:
        assert "99" in str(e)
    else:
        raise AssertionError("newer config must raise")
    cfg, warning = C.load_with_warning("192")
    assert cfg.general.appid == "192" and warning and "newer" in warning


def test_load_effective_newer_falls_back(xdg_env):
    live = C.GameConfig()
    live.general.appid = "193"
    live.pre_post.pre_command = "/live.sh"
    C.save(live)
    C.game_file("193").write_text(
        C.game_file("193").read_text().replace("config_version = 1", "config_version = 99"),
        encoding="utf-8",
    )
    assert C.load_effective("193").pre_post.pre_command == ""


def test_import_rejects_nested_profiles(xdg_env, tmp_path):
    import io
    import tarfile

    evil = tmp_path / "evil.tar.gz"
    with tarfile.open(evil, "w:gz") as tar:
        for name in ("profiles/a/b/c.toml", "profiles/../escape.toml"):
            info = tarfile.TarInfo(name)
            data = b"x"
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    try:
        C.import_configs(evil)
    except ValueError:
        pass
    else:
        raise AssertionError("nested profile paths accepted")
    assert C.list_appids() == []


def test_clone_game(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "201"
    cfg.env.vars = {"A": "1"}
    C.save(cfg)
    C.clone_game("201", "202")
    assert C.load("202").env.vars == {"A": "1"}
    try:
        C.clone_game("201", "201")
    except ValueError:
        pass
    else:
        raise AssertionError("self-clone accepted")
    try:
        C.clone_game("999", "203")
    except ValueError:
        pass
    else:
        raise AssertionError("missing source accepted")


def test_appid_paths_cannot_escape(xdg_env):
    from tkarcade import artwork, winetricks
    from tkarcade import xdg as xdgmod
    from tkarcade.launcher import proton_log_dir

    for bad in ("../../evil", "/abs", "a/b", ""):
        assert xdgmod.game_log_file(bad).parent == xdgmod.games_log_dir()
        assert ".." not in proton_log_dir(bad).parts[-3:]
        assert C.game_file(bad).parent == C.xdg.games_dir()
        assert winetricks.state_path(bad).parent == xdgmod.app_state_dir() / "winetricks"
        assert artwork.grid_path(bad, "cover").parent == xdgmod.app_cache_dir() / "grids"


def test_language_prefs_roundtrip_and_clamp(xdg_env):
    prefs = C.load_preferences()
    assert prefs.language == "system"
    prefs.language = "pt_BR"
    C.save_preferences(prefs)
    assert C.load_preferences().language == "pt_BR"
    prefs.language = "!!!junk!!!"
    C.save_preferences(prefs)
    assert C.load_preferences().language == "system"


def test_window_size_prefs_roundtrip_and_clamp(xdg_env):
    prefs = C.load_preferences()
    assert prefs.main_window_size == ""
    prefs.main_window_size = "1024x768"
    C.save_preferences(prefs)
    assert C.load_preferences().main_window_size == "1024x768"
    prefs.main_window_size = "100x100"
    C.save_preferences(prefs)
    assert C.load_preferences().main_window_size == "640x480"
    prefs.main_window_size = "junk"
    C.save_preferences(prefs)
    assert C.load_preferences().main_window_size == ""


def test_export_import_includes_preferences(xdg_env, tmp_path):
    prefs = C.load_preferences()
    prefs.tray_quick_count = 8
    prefs.language = "pt_BR"
    C.save_preferences(prefs)
    dest = tmp_path / "backup.tar.gz"
    C.export_configs(dest)
    prefs2 = C.load_preferences()
    prefs2.tray_quick_count = 5
    prefs2.language = "system"
    C.save_preferences(prefs2)
    C.import_configs(dest)
    back = C.load_preferences()
    assert (back.tray_quick_count, back.language) == (8, "pt_BR")


def test_import_keeps_a_copy_of_the_local_global_stores(xdg_env, tmp_path):
    from tkarcade import xdg as xdgmod

    prefs = C.load_preferences()
    prefs.language = "pt_BR"
    C.save_preferences(prefs)
    dest = tmp_path / "backup.tar.gz"
    C.export_configs(dest)
    prefs2 = C.load_preferences()
    prefs2.language = "system"
    C.save_preferences(prefs2)

    C.import_configs(dest)

    backup = xdgmod.preferences_file().with_name("preferences.toml.bak")
    assert '"system"' in backup.read_text(encoding="utf-8")
    assert C.load_preferences().language == "pt_BR"


def test_trash_keeps_and_restores_removed_config(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-gone"
    cfg.general.name = "Gone Game"
    C.save(cfg)
    C.trash_game("local-gone")
    assert not C.game_file("local-gone").exists()
    rows = C.trashed_games()
    assert len(rows) == 1
    assert rows[0]["appid"] == "local-gone" and rows[0]["name"] == "Gone Game"
    assert rows[0]["days_left"] == 30
    assert C.restore_trashed_game(str(rows[0]["file"])) == ""
    assert C.load("local-gone").general.name == "Gone Game"
    assert C.trashed_games() == []


def test_restore_waits_for_the_game_lock(xdg_env):
    """Restore blocks while a prefix delete holds the per-game lock."""
    import threading

    cfg = C.GameConfig()
    cfg.general.appid = "local-gone"
    cfg.general.name = "Gone Game"
    C.save(cfg)
    C.trash_game("local-gone")
    entry = C.trashed_games()[0]
    result = []

    def restore():
        result.append(C.restore_trashed_game(str(entry["file"])))

    with C._game_lock("local-gone"):
        thread = threading.Thread(target=restore)
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
        assert not C.game_file("local-gone").exists()
    thread.join(5)
    assert result == [""]
    assert C.game_file("local-gone").exists()


def test_trash_collision_zero_days_and_expiry(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-keep"
    cfg.general.name = "Keep"
    C.save(cfg)
    C.trash_game("local-keep")
    entry = C.trashed_games()[0]
    C.save(cfg)
    assert C.restore_trashed_game(str(entry["file"])).startswith("A Game With This ID")
    C.save(cfg)
    C.trash_game("local-keep", 0)
    assert not C.game_file("local-keep").exists()
    assert C.empty_trash() == 1
    assert C.trashed_games() == []
    # An old timestamp expires on purge.
    cfg2 = C.GameConfig()
    cfg2.general.appid = "local-old"
    cfg2.general.name = "Old"
    C.save(cfg2)
    C.trash_game("local-old")
    files = list(C.trash_dir().glob("*-local-old.toml"))
    assert len(files) == 1
    files[0].rename(C.trash_dir() / f"1-{files[0].name.split('-', 1)[1]}")
    assert C.purge_expired_trash(30) == 1
    assert C.trashed_games() == []


def test_cache_budget_preference_clamps_and_roundtrips(xdg_env):
    assert C.clamp_cache_budget_mb(-5) == 0
    assert C.clamp_cache_budget_mb(10**9) == 65536
    assert C.clamp_cache_budget_mb("junk") == 0
    prefs = C.load_preferences()
    assert prefs.cache_budget_mb == 0
    prefs.cache_budget_mb = 2048
    C.save_preferences(prefs)
    assert C.load_preferences().cache_budget_mb == 2048


def test_trash_days_preference_clamps(xdg_env):
    prefs = C.load_preferences()
    prefs.trash_days = 7
    C.save_preferences(prefs)
    assert C.load_preferences().trash_days == 7
    assert C.clamp_trash_days(-5) == 0
    assert C.clamp_trash_days(99999) == 3650
    assert C.clamp_trash_days("junk") == 30


def test_import_writes_rotating_backup_and_can_clear(xdg_env, tmp_path):
    import tarfile

    cfg = C.GameConfig()
    cfg.general.appid = "local-src"
    cfg.general.name = "Source"
    C.save(cfg)
    archive = tmp_path / "export.tar.gz"
    C.export_configs(archive)
    prefs = C.load_preferences()
    prefs.language = "pt_BR"
    C.save_preferences(prefs)
    C.import_configs(archive)
    count, total = C.import_backup_info()
    assert count == 1 and total > 0
    backup = C.import_backups()[0]
    with tarfile.open(backup, "r:gz") as tar:
        names = tar.getnames()
    assert "preferences.toml" in names and "games/local-src.toml" in names
    # Rotation keeps the newest 10.
    for _ in range(12):
        C.import_configs(archive)
    assert len(C.import_backups()) == C.IMPORT_BACKUPS_KEEP
    # An invalid archive creates no backup.
    bad = tmp_path / "bad.tar.gz"
    bad.write_bytes(b"not a tar")
    with pytest.raises(ValueError):
        C.import_configs(bad)
    assert len(C.import_backups()) == C.IMPORT_BACKUPS_KEEP
    assert C.clear_import_backups() == C.IMPORT_BACKUPS_KEEP
    assert C.import_backup_info() == (0, 0)


def test_update_mutates_a_fresh_read(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-x"
    cfg.general.name = "Before"
    C.save(cfg)

    def rename(c: C.GameConfig) -> bool:
        c.general.name = "After"
        return True

    assert C.update("local-x", rename) is True
    assert C.load("local-x").general.name == "After"
    assert C.update("local-x", lambda c: False) is False


def test_new_local_id_unique_slug(xdg_env):
    assert C.new_local_id("Doom") == "local-doom"
    cfg = C.GameConfig()
    cfg.general.appid = "local-doom"
    C.save(cfg)
    assert C.new_local_id("Doom") == "local-doom-2"
    assert C.new_local_id("213") == "local-213"


def test_new_itch_id_unique_slug(xdg_env):
    assert C.new_itch_id("FJORDS") == "itch-fjords"
    cfg = C.GameConfig()
    cfg.general.appid = "itch-fjords"
    C.save(cfg)
    assert C.new_itch_id("FJORDS") == "itch-fjords-2"


def test_local_slug_collapses_separators():
    assert C.local_slug("Bad Hero - Episode 1") == "bad-hero-episode-1"
    assert C.local_slug("Hero's Rhapsody -_- Jianghu Dream") == "heros-rhapsody-jianghu-dream"
    assert C.local_slug("Pokémon Café") == "pokemon-cafe"
    assert C.local_slug("  Straße  ") == "strasse"
    assert C.local_slug("Game v1.2") == "game-v1-2"
    assert C.local_slug("!!!") == ""
    assert C.local_slug("英雄伝説") == ""


def test_local_slug_truncates_long_names():
    slug = C.local_slug("A Very Long " + "Word " * 40 + "End")
    assert len(slug) <= C.SLUG_MAX
    assert not slug.endswith("-")


def test_new_local_id_hash_fallback(xdg_env):
    import hashlib

    jp = C.new_local_id("英雄伝説")
    digest = hashlib.sha1("英雄伝説".encode()).hexdigest()[:8]
    assert jp == f"local-{digest}"
    assert C.new_local_id("   ") == f"local-{hashlib.sha1(b'').hexdigest()[:8]}"


def test_rename_appid_in_history(tmp_path):
    from tkarcade import history

    log = tmp_path / "launcher.log"
    log.write_text(
        "2026-10-01T10:00:00 appid=8 exit=0 cmd=x\n"
        "2026-10-01T11:00:00 appid=80 exit=0 cmd=x\n"
        "2026-10-01T12:00:00 appid=local-x---y exit=0 cmd=x\n"
    )
    assert history.rename_appid(log, "local-x---y", "local-x-y") == 1
    assert history.rename_appid(log, "8", "9") == 1  # never catches "80"
    texts = log.read_text().splitlines()
    assert "appid=local-x-y" in texts[2]
    assert "appid=9 exit=0" in texts[0]
    assert "appid=80 exit=0" in texts[1]
    assert history.rename_appid(log, "missing", "x") == 0


def test_import_tksteamlaunch_copies_missing_only(xdg_env, tmp_path, monkeypatch):
    import os
    from pathlib import Path

    legacy = Path(os.environ["XDG_CONFIG_HOME"]) / "tksteamlaunch"
    (legacy / "games").mkdir(parents=True)
    (legacy / "games" / "213.toml").write_text('[general]\nappid = "213"\n')
    (legacy / "defaults.toml").write_text("[general]\n")
    imported, skipped = C.import_tksteamlaunch()
    assert skipped == []
    assert sorted(imported) == [
        "defaults.toml",
        "games/213.toml",
    ]
    assert C.game_file("213").is_file()
    imported2, skipped2 = C.import_tksteamlaunch()
    assert imported2 == []
    assert sorted(skipped2) == sorted(imported)
    assert C.load("213").general.appid == "213"


def test_import_tksteamlaunch_empty_legacy(xdg_env):
    import pytest

    with pytest.raises(ValueError):
        C.import_tksteamlaunch()


def test_prefs_cleaners_drop_nondecimal_digits(xdg_env):
    prefs = C.load_preferences()
    prefs.column_order = "0,1²,2"
    prefs.column_widths = "1=2²,2=99"
    C.save_preferences(prefs)  # must not raise on the ² pair
    back = C.load_preferences()
    assert back.column_order == "0,2"
    assert back.column_widths == "2=99"


def test_prefs_repo_cleaner_keeps_only_owner_name(xdg_env):
    prefs = C.load_preferences()
    prefs.dxvk_source = "not a source"
    prefs.vkd3d_source = "custom:Someone/vkd3d-fork"
    C.save_preferences(prefs)
    back = C.load_preferences()
    assert back.dxvk_source == "official"
    assert back.vkd3d_source == "custom:Someone/vkd3d-fork"


def test_pre_post_timeout_clamped(xdg_env):
    from tkarcade import xdg as xdgmod

    xdgmod.games_dir().mkdir(parents=True, exist_ok=True)
    C.game_file("214").write_text(
        '[general]\nappid = "214"\n[pre_post]\ntimeout = -5\n', encoding="utf-8"
    )
    assert C.load("214").pre_post.timeout == 1
    C.game_file("215").write_text(
        '[general]\nappid = "215"\n[pre_post]\ntimeout = 99999\n', encoding="utf-8"
    )
    assert C.load("215").pre_post.timeout == 3600


def test_runtime_axes_are_derived():
    """One stored axis: origin and platform come from the id and runtime."""
    assert C.platform_for("") == ""
    assert C.platform_for("bogus") == ""
    assert C.platform_for("native") == "Linux"
    assert C.platform_for("proton") == "Windows"
    assert C.platform_for("wine") == "Windows"
    assert C.platform_for("umu") == "Windows"

    assert C.runtime_label("", True) == ""
    assert C.runtime_label("proton", True) == "Steam Proton"
    assert C.runtime_label("native", True) == "Steam Runtime"
    assert C.runtime_label("native", False) == "Native"
    assert C.runtime_label("wine", False) == "Wine"
    assert C.runtime_label("umu", False) == "UMU"

    # A local native game names its Steam Linux Runtime; the column stays
    # short, because the full label only fits the dialog's combo.
    assert C.runtime_label("native", False, "sniper") == "Steam Runtime (sniper)"
    assert C.runtime_label("native", False, "bogus") == "Native"
    # Steam picks the runtime itself, so its label never carries one.
    assert C.runtime_label("native", True, "sniper") == "Steam Runtime"
    # Proton is Steam-exclusive and Wine/UMU are local-only, so an invalid
    # pairing labels nothing (the launcher refuses it at launch).
    assert C.runtime_label("proton", False, "sniper") == ""
    assert C.runtime_label("wine", True, "sniper") == ""
    assert C.runtime_label("umu", True, "sniper") == ""

    # The library column shortens the SLR names; the dialog keeps the full.
    assert C.runtime_short_label("native", True) == "SLR"
    assert C.runtime_short_label("native", False) == "Native"
    assert C.runtime_short_label("native", False, "scout") == "SLR 1.0"
    assert C.runtime_short_label("native", False, "steamrt4") == "SLR 4.0"
    assert C.runtime_short_label("native", False, "bogus") == "Native"
    assert C.runtime_short_label("proton", True) == "Steam Proton"


def test_steam_runtime_names():
    assert C.normalize_steam_runtime("  SNIPER ") == "sniper"
    assert C.normalize_steam_runtime("") == ""
    assert C.normalize_steam_runtime("steamrt5") == ""
    assert C.steam_runtime_label("soldier") == "Steam Linux Runtime 2.0 (soldier)"
    assert C.steam_runtime_label("steamrt4") == "Steam Linux Runtime 4.0 (steamrt4)"
    assert C.steam_runtime_label("bogus") == ""


def test_legacy_keys_load_as_unset(xdg_env, tmp_path, monkeypatch):
    """The dropped runtime key and platform label are ignored, not migrated."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    path = tmp_path / "config" / "tkarcade" / "games" / "9.toml"
    path.parent.mkdir(parents=True)
    path.write_text(
        '[general]\nappid = "9"\nenvironment = "proton"\ngame_type = "native"\nplatform = "PC"\n'
    )
    cfg = C.load("9")
    assert cfg.runtime.type == ""
    assert not hasattr(cfg.general, "platform")
    C.save(cfg)
    # Full snapshots carry gameid now; the renamed and dropped keys are
    # known-but-ignored, while unknown future keys ride along (forward
    # compat), never rewritten into the new one.
    text = path.read_text()
    assert 'type = ""' in text
    assert 'gameid = "9"' in text
    assert "\nappid = " not in text  # the key, not artwork_appid
    assert "environment" not in text
    assert "game_type" not in text
    assert "platform" not in text


def test_artwork_source_defaults_to_steam_and_rejects_junk(xdg_env):
    from tkarcade import xdg as xdgmod

    assert C.load_preferences().artwork_source == "steam"
    prefs = C.load_preferences()
    prefs.artwork_source = "sgdb"
    C.save_preferences(prefs)
    assert C.load_preferences().artwork_source == "sgdb"
    text = (
        xdgmod.preferences_file()
        .read_text()
        .replace('artwork_source = "sgdb"', 'artwork_source = "bogus"')
    )
    xdgmod.preferences_file().write_text(text)
    assert C.load_preferences().artwork_source == "steam"


def test_artwork_format_and_quality_roundtrip_and_reject_junk(xdg_env):
    from tkarcade import xdg as xdgmod

    prefs = C.load_preferences()
    assert prefs.artwork_format == "auto"
    assert prefs.artwork_quality == 85
    prefs.artwork_format = "avif"
    prefs.artwork_quality = 70
    C.save_preferences(prefs)
    saved = C.load_preferences()
    assert saved.artwork_format == "avif"
    assert saved.artwork_quality == 70
    path = xdgmod.preferences_file()
    text = path.read_text()
    text = text.replace('artwork_format = "avif"', 'artwork_format = "bogus"')
    text = text.replace("artwork_quality = 70", "artwork_quality = 500")
    path.write_text(text)
    loaded = C.load_preferences()
    assert loaded.artwork_format == "auto"
    assert loaded.artwork_quality == 100
    assert C.clean_artwork_quality("nope") == 85


def test_name_version_split():
    assert C.split_name_version("Jogo Bom [v0.3.5]") == ("Jogo Bom", "v0.3.5")
    assert C.split_name_version("Jogo Bom  [0.3] ") == ("Jogo Bom", "0.3")
    assert C.split_name_version("Jogo Bom") == ("Jogo Bom", "")
    assert C.split_name_version("[v1]") == ("[v1]", "")
    assert C.split_name_version("Jogo [Bom] [v1]") == ("Jogo [Bom]", "v1")


def test_name_suffixes_split_the_state_tag():
    """The display suffixes read back: (state tag) then [version]."""
    assert C.split_name_suffixes("V.I.R.T.U.E.S. [v17] (Completed)") == (
        "V.I.R.T.U.E.S.",
        "v17",
        "Completed",
    )
    # The bracket is the version whatever its shape; the labels after it
    # are the state tags, all of them.
    assert C.split_name_suffixes("Come Home [v1.05 Premium] (Completed)") == (
        "Come Home",
        "v1.05 Premium",
        "Completed",
    )
    assert C.split_name_suffixes("Milky Touch [Final] (Completed)") == (
        "Milky Touch",
        "Final",
        "Completed",
    )
    assert C.split_name_suffixes("Apartment #69 [v0.11] (FVA)") == (
        "Apartment #69",
        "v0.11",
        "FVA",
    )
    assert C.split_name_suffixes("Lineage or Legacy [Ch.4 Act II] (Abandoned) (FVA)") == (
        "Lineage or Legacy",
        "Ch.4 Act II",
        "Abandoned, FVA",
    )
    assert C.split_name_suffixes("Game [v1] (Director's Cut)") == (
        "Game",
        "v1",
        "Director's Cut",
    )
    assert C.split_name_suffixes("Jogo (On Hold)") == ("Jogo", "", "On Hold")
    assert C.split_name_suffixes("Jogo (on hold)") == ("Jogo", "", "on hold")
    # Without a version bracket, ordinary parentheses are part of the title.
    assert C.split_name_suffixes("DOOM (1993)") == ("DOOM (1993)", "", "")
    assert C.split_name_suffixes("Game (Director's Cut)") == (
        "Game (Director's Cut)",
        "",
        "",
    )
    assert C.split_name_suffixes("Game [ENG] (Completed)") == (
        "Game",
        "ENG",
        "Completed",
    )
    assert C.split_name_suffixes("Game [ENG]") == ("Game", "ENG", "")
    assert C.split_name_suffixes("[v1]") == ("[v1]", "", "")


def test_display_name_suffixes():
    cfg = C.GameConfig()
    assert C.game_display_name("Doom", cfg) == "Doom"
    cfg.metadata.version = "v1"
    assert C.game_display_name("Doom", cfg) == "Doom [v1]"
    cfg.metadata.tag = "Beta"
    assert C.game_display_name("Doom", cfg) == "Doom [v1] (Beta)"
    cfg.metadata.version = ""
    assert C.game_display_name("Doom", cfg) == "Doom (Beta)"
    assert C.game_display_name("Doom", None) == "Doom"


def test_metadata_date_shapes():
    for text in ("", "2026", "2026-10", "2024-02-29", "2026-02-28"):
        assert C.metadata_date_valid(text), text
    for text in ("26", "2026-13", "2026-00", "2026-02-29", "2026-1", "2026-01-1", "soon"):
        assert not C.metadata_date_valid(text), text


def test_local_id_for_executable(xdg_env, tmp_path):
    exe = tmp_path / "game.sh"
    exe.write_text("#!/bin/sh\n")
    one = C.GameConfig()
    one.general.appid = "local-one"
    one.general.custom_executable = str(exe)
    C.save(one)
    steam = C.GameConfig()
    steam.general.appid = "steam-9"
    steam.general.custom_executable = str(exe)
    C.save(steam)
    assert C.local_id_for_executable(str(exe)) == "local-one"
    assert C.local_id_for_executable(f'"{exe}"') == "local-one"
    assert C.local_id_for_executable(str(tmp_path / "missing")) == ""
    other = tmp_path / "other.sh"
    other.write_text("")
    assert C.local_id_for_executable(str(other)) == ""
    two = C.GameConfig()
    two.general.appid = "local-two"
    two.general.custom_executable = str(exe)
    C.save(two)
    assert C.local_id_for_executable(str(exe)) == ""


def test_wine_versions_parse_and_format():
    text = C.format_wine_versions([("wine", "/opt/wine/bin/wine"), ("dev", "/srv/dev/bin/wine")])
    assert C.parse_wine_versions(text) == [
        ("wine", "/opt/wine/bin/wine"),
        ("dev", "/srv/dev/bin/wine"),
    ]
    assert C.clean_wine_versions("  ") == ""
    assert C.parse_wine_versions("bare:/x=y") == []
    # Duplicate names are dropped case-insensitively, the first one wins.
    assert C.parse_wine_versions("A=/x:a=/y") == [("A", "/x")]


def test_wine_entry_name():
    assert C.wine_entry_name("/opt/wine-cachyos/bin/wine") == "wine-cachyos"
    assert C.wine_entry_name("/usr/bin/wine") == "wine"
    assert C.wine_entry_name("wine-staging") == "wine-staging"
    assert C.wine_entry_name("/opt/custom/bin/wine", taken=["custom"]) == "custom-2"
    assert C.wine_entry_name("") == "wine"


def test_wine_binary_pref_migrates_to_the_list(xdg_env):
    path = xdg_env["config"] / "tkarcade" / "preferences.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('[ui]\nwine_binary = "/opt/wine-cachyos/bin/wine"\n')
    prefs = C.load_preferences()
    assert C.parse_wine_versions(prefs.wine_versions) == [
        ("wine-cachyos", "/opt/wine-cachyos/bin/wine")
    ]
    assert prefs.wine_default == ""
    C.save_preferences(prefs)
    assert "wine_binary" not in path.read_text()


def test_wine_default_resets_when_the_entry_is_gone(xdg_env):
    prefs = C.Preferences()
    prefs.wine_versions = "dev=/opt/dev/bin/wine"
    prefs.wine_default = "gone"
    C.save_preferences(prefs)
    assert C.load_preferences().wine_default == ""


def test_external_dirs_roundtrip(xdg_env, tmp_path):
    base = tmp_path / "dxvk"
    base.mkdir()
    assert C.add_external_dir("dxvk", str(base)) == ""
    assert C.external_dirs("dxvk") == [str(base)]
    assert "Already" in C.add_external_dir("dxvk", str(base))
    assert C.add_external_dir("dxvk", "/does/not/exist") == "Not a Directory."
    assert C.add_external_dir("nope", str(base)) == "Unknown Runtime Layer."
    assert C.external_dirs("vkd3d") == []
    assert C.remove_external_dir("dxvk", str(base)) == ""
    assert C.external_dirs("dxvk") == []
    assert C.remove_external_dir("dxvk", str(base)) == "Not in the List."


def test_legacy_graphics_dirs_become_external_roots(xdg_env, tmp_path):
    dxvk = tmp_path / "old-dxvk"
    vkd3d = tmp_path / "old-vkd3d"
    dxvk.mkdir()
    vkd3d.mkdir()
    path = xdg_env["config"] / "tkarcade" / "preferences.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'[ui]\ndxvk_dirs = "{dxvk}"\nvkd3d_dirs = "{vkd3d}"\n')
    prefs = C.load_preferences()
    assert C.external_dirs("dxvk") == [str(dxvk)]
    assert C.external_dirs("vkd3d") == [str(vkd3d)]
    C.save_preferences(prefs)
    text = path.read_text()
    assert "dxvk_dirs" not in text
    assert "vkd3d_dirs" not in text


def test_graphics_source_values():
    assert C.graphics_source_value("dxvk", "sarek") == "sarek"
    assert C.graphics_source_value("dxvk", "custom", "Someone/DXVK") == "custom:Someone/DXVK"
    assert C.graphics_source_value("dxvk", "custom", "not a repo") == "official"
    assert C.graphics_source_value("vkd3d", "sarek") == "official"
    assert C.clean_graphics_source("dxvk", "custom:/Someone/x/") == "custom:Someone/x"
    assert C.clean_graphics_source("vkd3d", "gplasync") == "official"


def test_download_mirror_requires_https(xdg_env):
    assert C.clean_download_mirror("https://mirror.test/") == "https://mirror.test/"
    assert C.clean_download_mirror(" http://mirror.test ") == ""
    assert C.clean_download_mirror("") == ""
    prefs = C.load_preferences()
    prefs.download_mirror = "http://insecure"
    C.save_preferences(prefs)
    assert C.load_preferences().download_mirror == ""


def test_web_browser_preference_round_trip(xdg_env):
    prefs = C.load_preferences()
    assert prefs.web_browser == ""
    prefs.web_browser = "  firefox  "
    C.save_preferences(prefs)
    assert C.load_preferences().web_browser == "firefox"


def test_unparseable_defaults_profiles_and_stores_keep_a_backup(xdg_env):
    defaults = C.xdg.defaults_file()
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text("[general]\nbroken = [\n", encoding="utf-8")
    C.save_defaults(C.GameConfig())
    assert (
        defaults.with_name("defaults.toml.bak")
        .read_text(encoding="utf-8")
        .startswith("[general]\nbroken")
    )

    profile = C.global_profile_file("Broken")
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text("[general]\nbroken = [\n", encoding="utf-8")
    C.save_global_profile("Broken", C.GameConfig())
    assert (
        profile.with_name(profile.name + ".bak")
        .read_text(encoding="utf-8")
        .startswith("[general]\nbroken")
    )

    categories = C.categories_file()
    categories.write_text("[categories\n", encoding="utf-8")
    C.save_categories([])
    assert (
        categories.with_name("categories.toml.bak").read_text(encoding="utf-8") == "[categories\n"
    )

    tags = C.tags_file()
    tags.write_text("[tags\n", encoding="utf-8")
    C.save_tags([])
    assert tags.with_name("tags.toml.bak").read_text(encoding="utf-8") == "[tags\n"


def test_export_and_global_backups_keep_secrets_private(xdg_env, tmp_path):
    prefs = C.Preferences()
    prefs.sgdb_api_key = "secret"
    C.save_preferences(prefs)
    dest = tmp_path / "backup.tar.gz"
    dest.write_bytes(b"x")
    dest.chmod(0o644)
    C.export_configs(dest)
    assert dest.stat().st_mode & 0o777 == 0o600

    path = C.xdg.preferences_file()
    path.write_text("[ui]\nbroken = [\n", encoding="utf-8")
    path.chmod(0o600)
    C.save_preferences(C.Preferences())
    backup = path.with_name("preferences.toml.bak")
    assert backup.stat().st_mode & 0o777 == 0o600

    cfg = C.GameConfig()
    cfg.general.appid = "local-x"
    C.save(cfg)
    archive = tmp_path / "in.tar.gz"
    C.export_configs(archive)
    path.chmod(0o600)
    C.import_configs(archive)
    assert backup.stat().st_mode & 0o777 == 0o600


def test_hidden_game_flag_roundtrips_but_stays_out_of_profiles_and_templates(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-hidden"
    cfg.general.name = "Hidden"
    cfg.general.hidden = True
    C.save(cfg)
    assert C.load("local-hidden").general.hidden is True
    assert "[general]" in C.game_file("local-hidden").read_text(encoding="utf-8")
    assert "hidden = true" in C.game_file("local-hidden").read_text(encoding="utf-8")

    profile = C.GameConfig()
    profile.general.hidden = True
    C.save_global_profile("With Hidden", profile)
    assert "hidden" not in C.global_profile_file("With Hidden").read_text(encoding="utf-8")
    assert C.load_global_profile("With Hidden").general.hidden is False

    template = C.load_defaults()
    template.general.hidden = True
    C.save_defaults(template)
    assert "hidden" not in C.xdg.defaults_file().read_text(encoding="utf-8")
    assert C.load_defaults().general.hidden is False

    plain = C.GameConfig()
    plain.general.appid = "local-visible"
    plain.general.name = "Visible"
    C.save(plain)
    assert C.diff_vs_defaults(C.load("local-hidden")) == C.diff_vs_defaults(C.load("local-visible"))

    clone = C.GameConfig()
    clone.general.appid = "local-clone"
    clone.general.name = "Clone"
    C.save(clone)
    C.clone_game("local-hidden", "local-clone")
    assert C.load("local-clone").general.hidden is False


def test_favorite_flag_roundtrips_but_stays_out_of_profiles_and_templates(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-fav"
    cfg.general.name = "Favorite"
    cfg.general.favorite = True
    C.save(cfg)
    assert C.load("local-fav").general.favorite is True
    assert "favorite = true" in C.game_file("local-fav").read_text(encoding="utf-8")

    profile = C.GameConfig()
    profile.general.favorite = True
    C.save_global_profile("With Favorite", profile)
    assert "favorite" not in C.global_profile_file("With Favorite").read_text(encoding="utf-8")
    assert C.load_global_profile("With Favorite").general.favorite is False

    template = C.load_defaults()
    template.general.favorite = True
    C.save_defaults(template)
    assert "favorite" not in C.xdg.defaults_file().read_text(encoding="utf-8")
    assert C.load_defaults().general.favorite is False

    plain = C.GameConfig()
    plain.general.appid = "local-plain"
    plain.general.name = "Plain"
    C.save(plain)
    assert C.diff_vs_defaults(C.load("local-fav")) == C.diff_vs_defaults(C.load("local-plain"))

    clone = C.GameConfig()
    clone.general.appid = "local-clone"
    clone.general.name = "Clone"
    C.save(clone)
    C.clone_game("local-fav", "local-clone")
    assert C.load("local-clone").general.favorite is False


def test_hidden_games_mode_preference_roundtrips_and_validates(xdg_env):
    assert C.load_preferences().hidden_games_mode == "hide"
    prefs = C.Preferences()
    prefs.hidden_games_mode = "separate"
    C.save_preferences(prefs)
    assert C.load_preferences().hidden_games_mode == "separate"
    raw = C.xdg.preferences_file()
    raw.write_text(
        raw.read_text(encoding="utf-8").replace('"separate"', '"bogus"'), encoding="utf-8"
    )
    assert C.load_preferences().hidden_games_mode == "hide"
