"""Global profiles: storage trim, group application and rename markers."""

import pytest

from tkarcade import config as C


def _sample_profile() -> C.GameConfig:
    cfg = C.GameConfig()
    cfg.general.appid = "local-source"
    cfg.general.name = "Source"
    cfg.general.custom_executable = "/games/source"
    cfg.general.launch_cwd = "/games"
    cfg.general.categories = ["RPG"]
    cfg.general.active_profile = "old"
    cfg.general.profile = "Old"
    cfg.metadata.developer = "Someone"
    cfg.metadata.description = "Hidden"
    cfg.metadata.age_ratings = ["PEGI 18"]
    cfg.metadata.region = "eu"
    cfg.metadata.tags = ["Action"]
    cfg.store.kind = "lutris"
    cfg.store.id = "source"
    cfg.notes.text = "note"
    cfg.runtime.type = "wine"
    cfg.runtime.tool = "/usr/bin/wine"
    cfg.runtime.prefix = "/prefix"
    cfg.runtime.prefix_exact = True
    cfg.runtime.prefix_name = "name"
    cfg.runtime.fresh_prefix = True
    cfg.runtime.winetricks_verbs = ["vcrun2022"]
    cfg.graphics.dxvk = True
    cfg.graphics.dxvk_version = "2.4"
    cfg.audio.sink = "hdmi"
    cfg.env.vars = {"PROFILE_VAR": "1"}
    cfg.gamemode.feral_gamemode = True
    return cfg


def test_global_profile_roundtrip_drops_identity_and_prefix(xdg_env):
    C.save_global_profile("RPG", _sample_profile())
    assert C.global_profile_file("RPG").is_file()
    assert C.list_global_profiles() == ["RPG"]

    loaded = C.load_global_profile("RPG")
    assert loaded.general.appid == ""
    assert loaded.general.name == ""
    assert loaded.general.custom_executable == ""
    assert loaded.general.categories == ["RPG"]
    assert loaded.general.profile == ""
    assert loaded.metadata.developer == ""
    assert loaded.metadata.description == ""
    assert loaded.metadata.age_ratings == ["PEGI 18"]
    assert loaded.metadata.region == "eu"
    assert loaded.metadata.tags == []
    assert loaded.store.kind == ""
    assert loaded.notes.text == ""
    assert loaded.runtime.type == "wine"
    assert loaded.runtime.tool == "/usr/bin/wine"
    assert loaded.runtime.prefix == ""
    assert loaded.runtime.prefix_exact is False
    assert loaded.runtime.prefix_name == ""
    assert loaded.runtime.fresh_prefix is False
    assert loaded.runtime.winetricks_verbs == []
    assert loaded.graphics.dxvk is True
    assert loaded.graphics.dxvk_version == "2.4"
    assert loaded.audio.sink == "hdmi"
    assert loaded.env.vars == {"PROFILE_VAR": "1"}
    assert loaded.gamemode.feral_gamemode is True


def test_global_profile_names_keep_spaces(xdg_env):
    C.save_global_profile("My Profile", _sample_profile())
    assert C.global_profile_file("My Profile").name == "My Profile.toml"
    assert C.list_global_profiles() == ["My Profile"]
    assert C.load_global_profile("My Profile").runtime.type == "wine"
    assert C.rename_global_profile("My Profile", "My Other Profile") == ""
    assert C.list_global_profiles() == ["My Other Profile"]
    with pytest.raises(ValueError):
        C.save_global_profile("../escape", _sample_profile())


def test_global_profile_reserved_names(xdg_env):
    with pytest.raises(ValueError):
        C.save_global_profile("Default", _sample_profile())
    with pytest.raises(ValueError):
        C.save_global_profile("  ", _sample_profile())
    with pytest.raises(ValueError):
        C.save_global_profile("A" * 121, _sample_profile())
    with pytest.raises(ValueError):
        C.save_global_profile("Trailing.", _sample_profile())


def test_global_profile_delete_clears_markers(xdg_env):
    C.save_global_profile("Gone", _sample_profile())
    live = C.GameConfig()
    live.general.appid = "local-game"
    live.general.profile = "Gone"
    C.save(live)
    C.delete_global_profile("Gone")
    assert C.load("local-game").general.profile == ""


def test_global_profile_list_skips_reserved_file(xdg_env):
    path = C.global_profiles_dir() / "Default.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[general]\n", encoding="utf-8")
    assert C.list_global_profiles() == []


def test_apply_profile_groups_merge_env_and_keep_game_fields(xdg_env):
    live = C.GameConfig()
    live.general.appid = "local-game"
    live.general.name = "Game"
    live.env.vars = {"KEEP": "1", "SHARED": "game"}
    live.runtime.type = "native"
    live.runtime.prefix = "/game/prefix"
    live.runtime.prefix_exact = True
    live.ludusavi.name_override = "Game saves"
    live.graphics.dxvk = False

    profile = _sample_profile()
    profile.env.vars = {"SHARED": "profile", "NEW": "2"}
    profile.pre_post.pre_command = "echo pre"
    profile.ludusavi.enable = True
    profile.ludusavi.name_override = "Wrong"

    C.apply_profile(live, profile, ["commands", "system", "runtime", "graphics"], name="Wine")
    assert live.env.vars == {"KEEP": "1", "SHARED": "profile", "NEW": "2"}
    assert live.pre_post.pre_command == "echo pre"
    assert live.runtime.type == "wine"
    assert live.runtime.tool == "/usr/bin/wine"
    assert live.runtime.prefix == "/game/prefix"
    assert live.runtime.prefix_exact is True
    assert live.runtime.winetricks_verbs == []
    assert live.graphics.dxvk is True
    assert live.ludusavi.enable is True
    assert live.ludusavi.name_override == "Game saves"
    assert live.general.profile == "Wine"


def test_profile_details_group_and_default_exclusion(xdg_env):
    assert C.profile_group_fields(["details"]) == [
        "general.categories",
        "metadata.age_ratings",
        "metadata.region",
    ]
    profile = _sample_profile()
    profile.general.categories = ["Puzzle"]
    live = C.GameConfig()
    live.general.appid = "local-game"
    live.general.categories = ["Retro"]
    live.metadata.age_ratings = ["ESRB AO"]
    live.metadata.region = "us"
    C.apply_profile(live, profile, ["details"], name="Wine")
    assert live.general.categories == ["Puzzle"]
    assert live.metadata.age_ratings == ["PEGI 18"]
    assert live.metadata.region == "eu"
    assert live.general.profile == "Wine"
    # Default carries launch behaviour only: applying it never clears details.
    C.apply_profile(live, profile, ["details"], name="Default")
    assert live.general.categories == ["Puzzle"]
    assert live.metadata.age_ratings == ["PEGI 18"]
    assert live.metadata.region == "eu"
    assert C.profile_keys_for(
        "Default", ["metadata.region", "general.categories", "audio.sink"]
    ) == ["audio.sink"]


def test_hand_edited_profile_drops_other_metadata(xdg_env):
    from tkarcade import xdg as xdgmod

    path = xdgmod.app_config_dir() / "profiles" / "Hand.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        '[metadata]\ndeveloper = "X"\nregion = "jp"\nage_ratings = ["CERO Z"]\n',
        encoding="utf-8",
    )
    loaded = C.load_global_profile("Hand")
    assert loaded.metadata.developer == ""
    assert loaded.metadata.region == "jp"
    assert loaded.metadata.age_ratings == ["CERO Z"]


def test_apply_profile_rejects_unknown_group(xdg_env):
    live = C.GameConfig()
    live.general.appid = "local-game"
    with pytest.raises(ValueError):
        C.apply_profile(live, _sample_profile(), ["bogus"])


def test_global_profile_rename_updates_markers(xdg_env):
    C.save_global_profile("Old", _sample_profile())
    live = C.GameConfig()
    live.general.appid = "local-game"
    live.general.name = "Game"
    live.general.profile = "Old"
    C.save(live)

    assert C.rename_global_profile("Old", "New") == ""
    assert not C.global_profile_file("Old").exists()
    assert C.global_profile_file("New").is_file()
    assert C.load("local-game").general.profile == "New"

    C.delete_global_profile("New")
    assert C.list_global_profiles() == []
    assert C.load("local-game").general.profile == ""
