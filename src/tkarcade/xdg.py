"""XDG Base Directory helpers (stdlib only)."""

# pyright: strict

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path


def safe_stem(name: str) -> str:
    """Filesystem-safe stem: crafted AppIDs cannot escape their dir."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", name).strip("._") or "unknown"


def write_atomic_bytes(path: Path, data: bytes) -> None:
    """Write via temp file, fsync and rename so a crash never truncates it.

    A symlinked target keeps pointing at its file (dotfiles setups);
    an existing file's mode is preserved, a new one keeps the temp
    file's owner-only mode. No sweep of old temp files: a concurrent
    writer's temp is live, and an orphan from a crash is small.
    """
    path = Path(path)
    if path.is_symlink():
        path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            os.chmod(tmp, path.stat().st_mode & 0o777)
        except OSError:
            pass  # new file: keep mkstemp's owner-only mode
        os.replace(tmp, path)
        try:
            dir_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass  # a filesystem without directory fsync still keeps the rename
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def folder_stem(name: str) -> str:
    """Readable folder name: ``TK's good-game_1`` -> ``TKsGoodGame1``.

    Apostrophes are dropped inside the word; every other non-alphanumeric
    separates words. A word keeps its inner capitals and takes an
    upper-case first letter, so an already-Pascal name round-trips.
    Empty when nothing alphanumeric survives (callers fall back).
    """
    text = re.sub(r"['\u2019]", "", str(name or ""))
    words = re.split(r"[^A-Za-z0-9]+", text)
    return "".join(w[:1].upper() + w[1:] for w in words if w)


def _env_home(name: str, default: str) -> Path:
    val = os.environ.get(name)
    if val:
        return Path(val)
    return Path.home() / default


def config_home() -> Path:
    return _env_home("XDG_CONFIG_HOME", ".config")


def cache_home() -> Path:
    return _env_home("XDG_CACHE_HOME", ".cache")


def state_home() -> Path:
    return _env_home("XDG_STATE_HOME", ".local/state")


def data_home() -> Path:
    return _env_home("XDG_DATA_HOME", ".local/share")


def app_config_dir() -> Path:
    return config_home() / "tkarcade"


def games_dir() -> Path:
    return app_config_dir() / "games"


def app_state_dir() -> Path:
    return state_home() / "tkarcade"


def app_cache_dir() -> Path:
    return cache_home() / "tkarcade"


def archives_cache_dir() -> Path:
    """Runtime archives waiting for extraction (downloads and user drops)."""
    return app_cache_dir() / "archives"


def log_file() -> Path:
    return app_state_dir() / "launcher.log"


def games_log_dir() -> Path:
    return app_state_dir() / "games"


def game_log_file(appid: str) -> Path:
    return games_log_dir() / f"{safe_stem(appid)}.log"


def defaults_file() -> Path:
    return app_config_dir() / "defaults.toml"


def default_prefix_base() -> Path:
    """Built-in base directory for game prefixes (preferences may override)."""
    return data_home() / "tkarcade" / "prefixes"


def runtimes_dir() -> Path:
    """Managed DXVK/vkd3d installs written by the GUI download helper."""
    return data_home() / "tkarcade" / "runtimes"


def is_wine_prefix(path: Path) -> bool:
    """True when the directory looks like a Windows prefix Wine can reuse."""
    return (path / "drive_c").is_dir() and (path / "system.reg").is_file()


#: Managed prefix origin folders; each holds one Wine prefix per game.
_PREFIX_ORIGINS = ("local", "itch", "epic", "gog")


def iter_prefixes(base: str = "") -> list[Path]:
    """Existing Wine prefixes under the base, sorted by name (never raises).

    Lists the legacy root layout and one level of origin directories
    (``local/``, ``itch/``) so the picker sees both during migration.
    """
    root = Path(base.strip()).expanduser() if base.strip() else default_prefix_base()
    try:
        entries = list(root.iterdir())
    except OSError:
        return []
    found: list[Path] = []
    for entry in entries:
        try:
            if not entry.is_dir():
                continue
            if is_wine_prefix(entry):
                found.append(entry)
            elif entry.name in _PREFIX_ORIGINS:
                found.extend(
                    child for child in entry.iterdir() if child.is_dir() and is_wine_prefix(child)
                )
        except OSError:
            continue
    return sorted(found, key=lambda p: p.name.lower())


def preferences_file() -> Path:
    return app_config_dir() / "preferences.toml"


def user_desktop_dir() -> Path | None:
    """The XDG desktop directory when it exists (no directory is created)."""
    home = Path.home()
    config = config_home() / "user-dirs.dirs"
    try:
        for line in config.read_text(encoding="utf-8").splitlines():
            if line.startswith("XDG_DESKTOP_DIR="):
                value = line.split("=", 1)[1].strip().strip('"').replace("$HOME", str(home))
                path = Path(value).expanduser()
                return path if path.is_dir() else None
    except OSError:
        pass
    fallback = home / "Desktop"
    return fallback if fallback.is_dir() else None
