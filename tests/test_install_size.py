"""Install folder size: resolution, cache validity and forget."""

from tkarcade import config as C
from tkarcade import install_size as I


def test_resolve_install_dir_priorities(tmp_path, xdg_env):
    store = tmp_path / "store"
    store.mkdir()
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    exe_dir = tmp_path / "game"
    exe_dir.mkdir()
    exe = exe_dir / "run.sh"
    exe.write_text("#!/bin/sh\n", encoding="utf-8")
    cfg = C.GameConfig()
    cfg.store.path = str(store)
    cfg.general.launch_cwd = str(cwd)
    cfg.general.custom_executable = str(exe)

    assert I.resolve_install_dir("local-size", cfg) == store.resolve()
    cfg.store.path = ""
    assert I.resolve_install_dir("local-size", cfg) == cwd.resolve()
    cfg.general.launch_cwd = ""
    assert I.resolve_install_dir("local-size", cfg) == exe_dir.resolve()
    # Wrapper commands are not an installation folder.
    cfg.general.custom_executable = "/bin/true"
    assert I.resolve_install_dir("local-size", cfg) is None
    cfg.general.custom_executable = "java"
    assert I.resolve_install_dir("local-size", cfg) is None


def test_install_size_cache_invalidates_on_version_and_folder(tmp_path, xdg_env):
    folder = tmp_path / "Game"
    folder.mkdir()
    exe = folder / "run.sh"
    exe.write_bytes(b"x" * 1024)
    version = "1.0"
    assert I.cached_size("local-size", folder.resolve(), version) == ""

    assert I.measure("local-size", folder.resolve(), version) == "1.0 KB"
    assert I.cached_size("local-size", folder.resolve(), version) == "1.0 KB"
    assert I.cached_size("local-size", folder.resolve(), "2.0") == ""
    other = tmp_path / "Other"
    other.mkdir()
    assert I.cached_size("local-size", other.resolve(), version) == ""

    exe.write_bytes(b"x" * 2048)
    assert I.cached_size("local-size", folder.resolve(), version) == "1.0 KB"
    assert I.measure("local-size", folder.resolve(), version) == "2.0 KB"
    assert I.cached_size("local-size", folder.resolve(), version) == "2.0 KB"

    assert I.forget("local-size") is True
    assert not I.cache_file("local-size").exists()
    assert I.forget("local-size") is False
