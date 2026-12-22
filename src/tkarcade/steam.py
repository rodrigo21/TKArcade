# pyright: strict
# pyright: strict
"""Steam helpers: resolve AppID, list installed games, read Steam VDF files."""

from __future__ import annotations

import os
import re
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

_ICON_HASH_RE = re.compile(r"^[0-9a-f]{40}\.jpg$")
_STEAM_PREFIX = "steam-"
_ITCH_PREFIX = "itch-"


def _steam_body(value: object) -> str:
    """Numeric body of a Steam ID, prefix case-insensitive ("" otherwise)."""
    text = str(value or "").strip()
    if text.lower().startswith(_STEAM_PREFIX):
        text = text[len(_STEAM_PREFIX) :]
    return text if text.isdigit() else ""


def origin(appid: str) -> str:
    """Game origin from the ID prefix: ``steam``, ``local`` or ``itch``.

    Bare digits are the legacy Steam form; new IDs are always
    ``steam-<appid>``, ``local-<slug>`` or ``itch-<slug>``. The prefix is
    matched case-insensitively, so a hand-typed ``STEAM-570`` stays a
    Steam game.
    """
    if _steam_body(appid):
        return "steam"
    return "itch" if is_itch_id(appid) else "local"


def is_itch_id(appid: str) -> bool:
    """True for an itch.io-origin ID."""
    return str(appid or "").strip().lower().startswith(_ITCH_PREFIX)


def is_local_family(appid: str) -> bool:
    """True for origins that run native/Wine/UMU; never Steam Proton."""
    return origin(appid) in ("local", "itch")


_ORIGIN_LABELS = {"steam": "Steam", "local": "Local", "itch": "itch.io"}


def origin_label(value: str) -> str:
    """Human label for an origin key or a game ID."""
    key = str(value or "").strip().lower()
    if key not in _ORIGIN_LABELS:
        key = origin(value)
    return _ORIGIN_LABELS.get(key, key.title())


def steam_appid(appid: str) -> str:
    """Numeric Steam AppID behind a game ID ('' when not a Steam game)."""
    return _steam_body(appid)


def is_steam_id(appid: str) -> bool:
    """True for Steam-origin IDs (canonical or legacy bare digits)."""
    return origin(appid) == "steam"


def canonical_id(appid: str) -> str:
    """Canonicalize an input ID: bare digits become ``steam-<n>``."""
    value = str(appid or "").strip()
    body = _steam_body(value)
    return f"{_STEAM_PREFIX}{body}" if body else value


def canonical_new_id(raw: str) -> str:
    """Canonical ID for a new target: a bare name is a local game."""
    from . import config as cfgmod

    value = str(raw or "").strip()
    if value.isdigit() or value.lower().startswith(_STEAM_PREFIX):
        return canonical_id(value)
    if value.startswith("local-") or is_itch_id(value):
        return value
    return f"local-{cfgmod.local_slug(value) or cfgmod.local_name_hash(value)}"


def resolve_appid(explicit: str = "") -> str:
    if explicit:
        return canonical_id(explicit)
    for key in ("STEAMAPPID", "SteamAppId", "STEAM_APP_ID"):
        v = os.environ.get(key, "").strip()
        if v:
            return canonical_id(v)
    # STEAM_COMPAT_DATA_PATH ends with <appid>
    compat = os.environ.get("STEAM_COMPAT_DATA_PATH", "").strip()
    if compat:
        cand = Path(compat).name
        if cand.isdigit():
            return canonical_id(cand)
    return ""


def steam_roots() -> list[Path]:
    roots = [
        cand
        for cand in (
            Path.home() / ".steam/steam",
            Path.home() / ".local/share/Steam",
            Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        )
        if cand.exists()
    ]
    env = os.environ.get("STEAM_ROOT", "").strip()
    if env and Path(env).exists():
        roots.append(Path(env))
    return roots


def loads_kv1(text: str) -> dict[str, object] | None:
    """Parse Valve KV1 text (None when it cannot be parsed)."""
    try:
        import vdf  # type: ignore

        loads: Callable[..., object] = cast("Callable[..., object]", vdf.loads)  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]
        data = loads(text)
        return cast("dict[str, object]", data) if isinstance(data, dict) else None
    except Exception:
        return None


@dataclass
class SteamCollection:
    """One Steam collection (a legacy tag list or a collection record)."""

    name: str
    appids: list[str]


def _child(node: object, name: str) -> dict[str, object] | None:
    if not isinstance(node, dict):
        return None
    wanted = name.casefold()
    for key, value in cast("dict[str, object]", node).items():
        if str(key).casefold() == wanted and isinstance(value, dict):
            return cast("dict[str, object]", value)
    return None


def _sharedconfig_files() -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    for root in steam_roots():
        userdir = root / "userdata"
        try:
            profiles = [p for p in userdir.iterdir() if p.is_dir()]
        except OSError:
            continue
        for profile in profiles:
            for cand in (
                profile / "7" / "remote" / "sharedconfig.vdf",
                profile / "config" / "sharedconfig.vdf",
            ):
                if not cand.is_file():
                    continue
                try:
                    key = cand.resolve()
                except OSError:
                    key = cand
                if key not in seen:
                    seen.add(key)
                    files.append(cand)
    return files


def _collection_appids(node: dict[str, object]) -> list[str]:
    out: set[str] = set()
    for key in ("apps", "added"):
        value = node.get(key)
        if isinstance(value, dict):
            for appid in cast("dict[str, object]", value):
                text = str(appid).strip()
                if text.isdigit():
                    out.add(text)
        elif isinstance(value, list):
            for item in cast("list[object]", value):
                text = str(item).strip()
                if text.isdigit():
                    out.add(text)
    return sorted(out, key=int)


def _merge_collection(
    merged: dict[str, tuple[str, set[str]]], name: object, appids: Iterable[str]
) -> None:
    title = str(name or "").strip()
    values = list(appids)
    if not title or not values:
        return
    current = merged.setdefault(title.casefold(), (title, set()))
    current[1].update(values)


def _merge_legacy_tags(apps: dict[str, object], merged: dict[str, tuple[str, set[str]]]) -> None:
    for appid, raw_entry in apps.items():
        text_id = str(appid).strip()
        if not text_id.isdigit() or not isinstance(raw_entry, dict):
            continue
        entry = cast("dict[str, object]", raw_entry)
        tags = _child(entry, "tags")
        if tags is None:
            continue
        for raw_tag in tags.values():
            _merge_collection(merged, raw_tag, [text_id])


def _collection_title(raw_key: object, value: dict[str, object]) -> str:
    for label_key in ("name", "title"):
        raw_title = value.get(label_key)
        if isinstance(raw_title, str) and raw_title.strip():
            return raw_title.strip()
    return str(raw_key).strip()


def _merge_recorded_collections(
    node: dict[str, object], merged: dict[str, tuple[str, set[str]]]
) -> None:
    for group_name in ("collection", "collections"):
        group = _child(node, group_name)
        if group is None:
            continue
        for raw_key, raw_value in group.items():
            if not isinstance(raw_value, dict):
                continue
            value = cast("dict[str, object]", raw_value)
            title = _collection_title(raw_key, value)
            _merge_collection(merged, title, _collection_appids(value))


def _steam_roaming_node(data: dict[str, object]) -> dict[str, object] | None:
    node: dict[str, object] | None = data
    for key in ("UserRoamingConfigStore", "Software", "Valve", "Steam"):
        node = _child(node, key)
        if node is None:
            return None
    return node


def _read_sharedconfig(path: Path) -> dict[str, object] | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return loads_kv1(text)


def list_collections() -> tuple[list[SteamCollection], str]:
    """Steam collections read-only from every profile's sharedconfig.vdf."""
    files = _sharedconfig_files()
    if not files:
        return [], "Steam's sharedconfig.vdf was not found."
    merged: dict[str, tuple[str, set[str]]] = {}
    for path in files:
        data = _read_sharedconfig(path)
        if data is None:
            continue
        node = _steam_roaming_node(data)
        if node is None:
            continue
        apps = _child(node, "apps")
        if apps is not None:
            _merge_legacy_tags(apps, merged)
        _merge_recorded_collections(node, merged)
    out = [
        SteamCollection(name=name, appids=sorted(appids, key=int))
        for name, appids in merged.values()
        if appids
    ]
    out.sort(key=lambda collection: collection.name.casefold())
    return out, ""


def _vdf_library_section(data: dict[str, object]) -> dict[str, object]:
    """The libraries dict, whichever root key the file uses."""
    for root_key in ("libraryfolders", "LibraryFolders"):
        section = data.get(root_key)
        if isinstance(section, dict):
            return cast("dict[str, object]", section)
    return {}


def _section_paths(libs: dict[str, object]) -> list[Path]:
    """Existing paths in a parsed section (dicts, or legacy bare strings)."""
    out: list[Path] = []
    for v in libs.values():
        if isinstance(v, dict) and "path" in v:
            out.append(Path(str(cast("dict[str, object]", v)["path"])))
        elif isinstance(v, str) and v.strip():
            # Legacy layout stores libraries as bare strings
            # ("1" "/mnt/steam") instead of {"path": ...} dicts.
            out.append(Path(v.strip()))
    return [p for p in out if p.exists()]


def _parse_libraryfolders_vdf(path: Path) -> list[Path]:
    """Parse libraryfolders.vdf (KV1). Returns library paths."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []
    data = loads_kv1(text)
    if data is None:
        return []
    return _section_paths(_vdf_library_section(data))


def library_paths() -> list[Path]:
    key = _roots_key()
    hit = _LIBRARY_PATHS_CACHE.get(key)
    if hit is not None:
        return hit
    paths: list[Path] = []
    for root in steam_roots():
        paths.append(root / "steamapps")
        lf = root / "steamapps/libraryfolders.vdf"
        if lf.exists():
            for lib in _parse_libraryfolders_vdf(lf):
                sap = lib / "steamapps"
                if sap.exists():
                    paths.append(sap)
    # dedupe
    seen: list[Path] = []
    for p in paths:
        if p not in seen:
            seen.append(p)
    _LIBRARY_PATHS_CACHE[key] = seen
    return seen


def _parse_acf(path: Path) -> tuple[str, str, str]:
    """(appid, name, installdir) from an appmanifest; empties when unreadable."""
    try:
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size)
    except OSError:
        return "", "", ""
    cached = _ACF_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return "", "", ""
    data = loads_kv1(text)
    if data is None:
        return "", "", ""
    app_obj = data.get("AppState", {})
    if isinstance(app_obj, dict):
        app = cast("dict[str, object]", app_obj)
        result = (
            str(app.get("appid", "")),
            str(app.get("name", "")),
            str(app.get("installdir", "")),
        )
    else:
        result = ("", "", "")
    _ACF_CACHE[key] = result
    return result


#: Install dirs that belong to Steam's own runtimes, not to a game.
_TOOL_INSTALLDIRS = (
    "proton",
    "steamlinuxruntime",
    "steam linux runtime",
    "legacysteamruntime",
    "legacy steam runtime",
    "steamworks",
)


def _is_steam_tool(installdir: str) -> bool:
    """True for a Proton build, a Steam Linux Runtime or Steamworks."""
    low = str(installdir or "").strip().lower()
    return any(low.startswith(prefix) for prefix in _TOOL_INSTALLDIRS)


_GAMES_CACHE: dict[tuple[str, str], list[tuple[str, str]]] = {}
_LIBRARY_PATHS_CACHE: dict[tuple[str, str], list[Path]] = {}
# LaunchOptions per localconfig file signature: numeric AppID -> options.
_LAUNCH_OPTIONS_CACHE: dict[tuple[str, int, int], dict[str, str | None]] = {}
_LAUNCH_OPTIONS_LOCK = threading.Lock()
_ACF_CACHE: dict[tuple[str, int, int], tuple[str, str, str]] = {}


def local_names() -> dict[str, str]:
    """Display names of configured local (non-Steam) games (id -> name)."""
    from . import config as cfgmod

    names: dict[str, str] = {}
    for appid in cfgmod.list_appids():
        if is_steam_id(appid):
            continue
        try:
            name = cfgmod.load(appid).general.name.strip()
        except Exception:
            name = ""
        names[appid] = name or appid
    return names


def _safe_appid(appid: str) -> str:
    """Numeric AppID for Steam-owned files; '' for a non-Steam game."""
    return steam_appid(appid)


def install_dir(appid: str) -> Path | None:
    """Game install folder (steamapps/common/<installdir>), if present."""
    appid = _safe_appid(appid)
    if not appid:
        return None
    for lib in library_paths():
        parsed_appid, _name, installdir = _parse_acf(lib / f"appmanifest_{appid}.acf")
        if parsed_appid != appid or not installdir:
            continue
        cand = lib / "common" / installdir
        if cand.is_dir():
            return cand
    return None


def prefix_dir(appid: str) -> Path | None:
    """Proton prefix folder (steamapps/compatdata/<appid>), if ever created.

    The library that holds the installed game wins over a stale
    compatdata left behind by an earlier install.
    """
    appid = _safe_appid(appid)
    if not appid:
        return None
    libs = library_paths()
    for lib in libs:
        if (lib / f"appmanifest_{appid}.acf").is_file():
            cand = lib / "compatdata" / appid
            if cand.is_dir():
                return cand
    for lib in libs:
        cand = lib / "compatdata" / appid
        if cand.is_dir():
            return cand
    return None


def unconfigured_games(configured: set[str]) -> list[tuple[str, str]]:
    """Steam games without a saved config (sorted by name)."""
    have = set(configured)
    return [(a, n) for a, n in list_games() if a not in have]


def shader_dir(appid: str) -> Path | None:
    """Precompiled shader cache dir (steamapps/shadercache/<appid>), if any."""
    appid = _safe_appid(appid)
    if not appid:
        return None
    for lib in library_paths():
        cand = lib / "shadercache" / appid
        if cand.is_dir():
            return cand
    return None


def dir_size(path: Path) -> int:
    """Recursive byte size, best effort (unreadable entries skipped).

    Iterative walk: constant memory even for huge shader trees (rglob
    would materialize the whole listing first).
    """
    total = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                entries = list(it)
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    stack.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
            except OSError:
                continue
    return total


def format_size(num: float) -> str:
    """Format bytes compactly: 512 B, 1.2 MB, 3.0 GB."""
    size = max(0, float(num))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"  # unreachable, keeps types happy


def _roots_key() -> tuple[str, str]:
    return (os.environ.get("HOME", ""), os.environ.get("STEAM_ROOT", ""))


def list_games() -> list[tuple[str, str]]:
    """Return sorted [(game_id, name)] for installed Steam apps."""
    key = _roots_key()
    hit = _GAMES_CACHE.get(key)
    if hit is not None:
        return hit
    games: dict[str, str] = {}
    for lib in library_paths():
        try:
            for acf in lib.glob("appmanifest_*.acf"):
                appid, name, installdir = _parse_acf(acf)
                if appid and _is_steam_tool(installdir):
                    continue
                if not appid:
                    # derive from filename
                    stem = acf.stem.replace("appmanifest_", "")
                    if stem.isdigit():
                        appid = stem
                if appid:
                    games.setdefault(canonical_id(appid), name or appid)
        except Exception:
            continue
    result = sorted(games.items(), key=lambda kv: kv[1].lower())
    _GAMES_CACHE[key] = result
    return result


def clear_games_cache() -> None:
    """Drop the caches a Reload must refresh (games, libraries, options)."""
    _GAMES_CACHE.clear()
    _LIBRARY_PATHS_CACHE.clear()
    _LAUNCH_OPTIONS_CACHE.clear()
    _ACF_CACHE.clear()


def _preferred_names(landscape: bool, portrait: bool) -> tuple[str, ...]:
    """Steam cache file names to try first, by shape (empty = icon first)."""
    if landscape:
        return ("header.jpg", "logo.png", "library_600x900.jpg")
    if portrait:
        return ("library_600x900.jpg", "header.jpg", "logo.png")
    return ()


def find_game_icon(appid: str, landscape: bool = False, portrait: bool = False) -> Path | None:
    """Return Steam artwork for a game, to use as a list icon.

    Modern clients cache per-game art under
    appcache/librarycache/<appid>/ (client icon as <sha1>.jpg, logo.png,
    header.jpg, ...). Older clients used flat <appid>_icon.jpg files;
    both layouts are tried. With landscape=True, wide art wins (better
    for headers and menu icons); with portrait=True, the 600x900 cover
    wins instead.
    """
    ordered = _preferred_names(landscape, portrait)
    numeric = steam_appid(appid)
    if not numeric:
        return None
    for root in steam_roots():
        cache = root / "appcache" / "librarycache"
        try:
            d = cache / numeric
            if d.is_dir():
                hashed = sorted(
                    p for p in d.iterdir() if p.is_file() and _ICON_HASH_RE.match(p.name)
                )
                names = (
                    list(ordered)
                    + [p.name for p in hashed if p.name not in ordered]
                    + ["logo.png", "header.jpg", "library_600x900.jpg"]
                )
                for name in dict.fromkeys(names):
                    cand = d / name
                    if cand.is_file():
                        return cand
            for suffix in (f"{numeric}_icon.jpg", f"{numeric}_logo.png"):
                cand = cache / suffix
                if cand.is_file():
                    return cand
        except Exception:
            continue
    return None


def _all_launch_options_from_text(text: str) -> dict[str, str | None]:
    """Every AppID's LaunchOptions in one localconfig text ({} on failure)."""
    data = loads_kv1(text)
    if data is None:
        return {}
    try:
        store = cast("dict[str, object]", data["UserLocalConfigStore"])
        software = cast("dict[str, object]", store["Software"])
        valve = cast("dict[str, object]", software["Valve"])
        steam = cast("dict[str, object]", valve["Steam"])
        apps = cast("dict[str, object]", steam.get("Apps", steam.get("apps", {})))
    except (KeyError, TypeError, AttributeError):
        return {}
    out: dict[str, str | None] = {}
    for numeric, entry in apps.items():
        if isinstance(entry, dict) and "LaunchOptions" in entry:
            out[str(numeric)] = str(cast("dict[str, object]", entry)["LaunchOptions"])
    return out


def _launch_options_map(path: Path) -> dict[str, str | None] | None:
    """Cached LaunchOptions map for one localconfig file (None: unreadable).

    Keyed by file signature, so every game in the profile shares one
    parse; the lock makes cold-cache probes from several threads parse
    the file once instead of once per thread.
    """
    try:
        st = path.stat()
    except OSError:
        return None
    key = (str(path), st.st_mtime_ns, st.st_size)
    hit = _LAUNCH_OPTIONS_CACHE.get(key)
    if hit is not None:
        return hit
    with _LAUNCH_OPTIONS_LOCK:
        hit = _LAUNCH_OPTIONS_CACHE.get(key)
        if hit is not None:
            return hit
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return None
        options = _all_launch_options_from_text(text)
        for old in [k for k in _LAUNCH_OPTIONS_CACHE if k[0] == key[0]]:
            del _LAUNCH_OPTIONS_CACHE[old]
        _LAUNCH_OPTIONS_CACHE[key] = options
        return options


def launch_options_status(appid: str) -> tuple[str, str]:
    """Check Steam launch options for tkarcade. Read-only.

    Returns (status, options) with status 'ok' (options contain
    tkarcade), 'missing' (options found without it) or 'unknown'
    (no Steam userdata found). `options` is the raw LaunchOptions
    string for 'ok' and '' otherwise: the caller words the message.
    """
    found_any = False
    numeric = steam_appid(appid)
    for root in steam_roots():
        userdir = root / "userdata"
        try:
            profiles = [p for p in userdir.iterdir() if p.is_dir()]
        except Exception:
            continue
        for profile in profiles:
            options_map = _launch_options_map(profile / "config" / "localconfig.vdf")
            if options_map is None:
                continue
            found_any = True
            options = options_map.get(numeric)
            if options is not None and "tkarcade" in options.lower():
                return "ok", options
    if found_any:
        return "missing", ""
    return "unknown", ""


#: The property a launch options entry uses to run TKArcade.
TKARCADE_LAUNCH_OPTIONS = "tkarcade %command%"


def _steam_apps_node(data: object) -> dict[str, object] | None:
    """The Apps mapping of a loaded localconfig.vdf (created when absent)."""
    node: object = data
    for key in ("UserLocalConfigStore", "Software", "Valve", "Steam"):
        if not isinstance(node, dict):
            return None
        node = cast("dict[str, object]", node).setdefault(key, {})
    if not isinstance(node, dict):
        return None
    steam_node = cast("dict[str, object]", node)
    apps = steam_node.get("Apps")
    if not isinstance(apps, dict):
        apps = steam_node.get("apps")
    if not isinstance(apps, dict):
        apps = {}
        steam_node["Apps"] = apps
    return cast("dict[str, object]", apps)


def _localconfig_files() -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    seen: set[Path] = set()
    for root in steam_roots():
        userdir = root / "userdata"
        try:
            profiles = [p for p in userdir.iterdir() if p.is_dir()]
        except OSError:
            continue
        for profile in profiles:
            localconfig = profile / "config" / "localconfig.vdf"
            if not localconfig.is_file():
                continue
            try:
                key = localconfig.resolve()
            except OSError:
                key = localconfig
            if key in seen:
                continue
            seen.add(key)
            files.append((localconfig, profile.name))
    return files


def _unique_backup_path(backup_dir: Path, profile_name: str, filename: str) -> Path:
    """A free path inside backup_dir; two profiles or roots add a suffix."""
    base = backup_dir / f"{profile_name}-{filename}"
    n = 2
    while base.exists():
        base = backup_dir / f"{profile_name}-{n}-{filename}"
        n += 1
    return base


def _prepare_launch_options_file(
    path: Path,
    numeric: str,
    value: str,
    only_value: str | None = None,
) -> tuple[bytes, str] | None:
    """Read and dump one localconfig.vdf; None when it should stay untouched.

    With only_value, the entry is changed only when its current value is
    exactly that text (Remove from Steam clears only TKArcade's value).
    """
    import io

    import vdf  # pyright: ignore[reportMissingTypeStubs]

    original = path.read_bytes()
    # Parse the bytes just read: re-opening the path could hand back a
    # newer file than the backup below, and Steam writes this file often.
    loaded: object = cast(
        "object",
        vdf.load(io.StringIO(original.decode("utf-8"))),  # pyright: ignore[reportUnknownMemberType,reportUnknownVariableType]
    )
    data = loaded
    apps = _steam_apps_node(data)
    if apps is None:
        return None
    entry = apps.get(numeric)
    current = (
        str(cast("dict[str, object]", entry).get("LaunchOptions", "") or "")
        if isinstance(entry, dict)
        else ""
    )
    if only_value is not None and current != only_value:
        return None
    if not isinstance(entry, dict):
        entry = {}
        apps[numeric] = entry
    if value:
        cast("dict[str, object]", entry)["LaunchOptions"] = value
    else:
        cast("dict[str, object]", entry).pop("LaunchOptions", None)
    buffer = io.StringIO()
    dump: object = vdf.dump  # pyright: ignore[reportUnknownMemberType,reportUnknownVariableType]
    cast("Callable[..., object]", dump)(data, buffer, pretty=True)
    return original, buffer.getvalue()


def raw_launch_options(appid: str) -> str:
    """The raw LaunchOptions text for a Steam game ('' when absent)."""
    numeric = steam_appid(appid)
    if not numeric:
        return ""
    for path, _profile in _localconfig_files():
        options_map = _launch_options_map(path)
        if options_map is None:
            continue
        options = options_map.get(numeric)
        if options is not None:
            return options
    return ""


def _new_backup_dir() -> Path:
    """A fresh timestamped backup directory for one launch-option write."""
    import time

    from . import xdg

    base = (
        xdg.app_state_dir() / "backups" / "steam" / time.strftime("%Y%m%d-%H%M%S", time.localtime())
    )
    backup_dir = base
    n = 2
    while backup_dir.exists():
        backup_dir = base.with_name(f"{base.name}-{n}")
        n += 1
    return backup_dir


#: Launch-option backup dirs kept; older ones are pruned after a write.
LAUNCH_OPTION_BACKUPS_KEEP = 10


def _prune_launch_option_backups(keep: int = LAUNCH_OPTION_BACKUPS_KEEP) -> None:
    """Drop all but the newest launch-option backup dirs (best effort)."""
    from . import xdg

    base = xdg.app_state_dir() / "backups" / "steam"
    try:
        dirs = sorted((p for p in base.iterdir() if p.is_dir()), key=lambda p: p.name)
    except OSError:
        return
    for old in dirs[:-keep] if keep > 0 else dirs:
        shutil.rmtree(old, ignore_errors=True)


def _prepare_launch_options_files(
    paths: list[tuple[Path, str]],
    numeric: str,
    value: str,
    only_value: str | None,
) -> tuple[list[tuple[Path, str, bytes, str]], str]:
    prepared: list[tuple[Path, str, bytes, str]] = []
    for path, profile_name in paths:
        try:
            result = _prepare_launch_options_file(path, numeric, value, only_value=only_value)
        except Exception as e:
            return [], f"Could Not Update {path}: {e}"
        if result is not None:
            original, updated = result
            prepared.append((path, profile_name, original, updated))
    return prepared, ""


def _write_launch_options_files(
    prepared: list[tuple[Path, str, bytes, str]], backup_dir: Path
) -> tuple[int, str]:
    # Steam writes localconfig.vdf itself; a file changed since prepare
    # must abort the whole write instead of losing Steam's newer text.
    for path, _profile_name, original, _updated in prepared:
        try:
            current = path.read_bytes()
        except OSError as e:
            return 0, f"Could Not Update {path}: {e}"
        if current != original:
            return 0, f"Steam Changed {path} Meanwhile; Nothing Written."
    written = 0
    for path, profile_name, original, updated in prepared:
        try:
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup = _unique_backup_path(backup_dir, profile_name, path.name)
            fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(original)
            # Steam may have rewritten this file while earlier profiles
            # were written; never land the stale dump over its text.
            if path.read_bytes() != original:
                if written:
                    return written, (
                        f"Updated {written} Steam profile(s), then Steam Changed {path}; Skipped."
                    )
                return 0, f"Steam Changed {path} Meanwhile; Nothing Written."
            from . import config as cfgmod

            cfgmod.write_atomic(path, updated)
            written += 1
        except Exception as e:
            if written:
                return written, (
                    f"Updated {written} Steam profile(s), then Could Not Update {path}: {e}"
                )
            return 0, f"Could Not Update {path}: {e}"
    return written, ""


def set_launch_options(
    appid: str, value: str, *, only_value: str | None = None
) -> tuple[bool, str]:
    """Write LaunchOptions for a Steam game into every localconfig.vdf.

    An empty ``value`` removes the key. With ``only_value`` the change is
    applied only where the current value equals it. Every touched file is
    copied to ``$XDG_STATE_HOME/tkarcade/backups/steam/<timestamp>/``
    first; the new text is dumped to memory and written atomically, so a
    failing dump never truncates Steam's file. Returns (ok, backup dir or
    error).
    """
    numeric = steam_appid(appid)
    if not numeric:
        return False, "Launch Options Are for Steam Games Only."
    import importlib.util

    if importlib.util.find_spec("vdf") is None:
        return False, "The vdf Module Is Missing."
    paths = _localconfig_files()
    if not paths:
        return False, "Steam Userdata Not Found."
    prepared, error = _prepare_launch_options_files(paths, numeric, value, only_value)
    if error:
        return False, error
    if not prepared:
        if only_value is not None:
            return False, "Steam Launch Options Differ from tkarcade %command%; Nothing Removed."
        return False, "No Steam Profile Config Was Updated."
    backup_dir = _new_backup_dir()
    written, error = _write_launch_options_files(prepared, backup_dir)
    if written:
        _LAUNCH_OPTIONS_CACHE.clear()
        _prune_launch_option_backups()
    if error:
        return False, error
    return True, str(backup_dir)


def _shortcuts_entries(path: Path) -> list[dict[str, object]]:
    try:
        import vdf  # type: ignore

        with path.open("rb") as handle:
            binary_load: Callable[..., object] = cast("Callable[..., object]", vdf.binary_load)  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]
            data = binary_load(handle)
    except Exception:
        return []
    if not isinstance(data, dict):
        return []
    entries_obj = cast("dict[str, object]", data).get("shortcuts", {})
    if not isinstance(entries_obj, dict):
        return []
    entries = cast("dict[str, object]", entries_obj)
    return [cast("dict[str, object]", e) for e in entries.values() if isinstance(e, dict)]


def _clean_exe(value: object) -> str:
    exe = str(value or "").strip()
    if exe.startswith('"'):
        end = exe.find('"', 1)
        exe = exe[1:end] if end > 0 else exe[1:]
    return exe.strip()


def shortcut_exe(appid: str) -> str:
    """Executable behind a numeric Steam shortcut ID ('' when unknown).

    Reads Steam's ``shortcuts.vdf`` for every profile, read-only. The
    launcher uses it to map a non-Steam shortcut to its local config.
    """
    numeric = steam_appid(appid)
    if not numeric:
        return ""
    wanted = int(numeric)
    for root in steam_roots():
        userdir = root / "userdata"
        try:
            profiles = [p for p in userdir.iterdir() if p.is_dir()]
        except Exception:
            continue
        for profile in profiles:
            for entry in _shortcuts_entries(profile / "config" / "shortcuts.vdf"):
                value = entry.get("appid")
                # vdf reads the field as signed int32; Steam writes it unsigned.
                if isinstance(value, int) and (value & 0xFFFFFFFF) == wanted:
                    return _clean_exe(entry.get("Exe"))
    return ""
