# pyright: strict
"""Per-game TOML config model + XDG load/save (stdlib only).

Snapshot semantics: each games/<appid>.toml stores the game's complete
config. defaults.toml is only a template, copied when a new game is added
or when a game is reset — editing defaults never changes existing games.
Games without a file fall back to the defaults template at load time.
"""

from __future__ import annotations

import contextlib
import copy
import datetime
import fcntl
import functools
import hashlib
import json
import logging
import os
import re
import shutil
import time
import tomllib
import unicodedata
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    import tarfile
    from collections.abc import Callable, Iterable, Iterator, Mapping
from urllib.parse import urlparse

from . import xdg

log = logging.getLogger("tkarcade.config")


class NightlightProvider(StrEnum):
    AUTO = "auto"
    PLASMA = "plasma"
    GNOME = "gnome"
    OFF = "off"


class DisplayProvider(StrEnum):
    AUTO = "auto"
    PLASMA = "plasma"
    GNOME = "gnome"
    WLROOTS = "wlroots"
    X11 = "x11"
    OFF = "off"


class RuntimeType(StrEnum):
    """How the game runs, independent of its origin and platform.

    ``proton`` is Steam's own Proton integration, so it only exists for
    Steam games; ``native`` is a Linux build (under Steam's runtime for
    Steam games, on the host or inside a Steam Linux Runtime for local
    ones); ``wine`` is the host Wine and ``umu`` is umu-run executing a
    Proton build it manages. The last two only exist for local games.
    """

    PROTON = "proton"
    NATIVE = "native"
    WINE = "wine"
    UMU = "umu"


#: Runtime types this build understands. Empty means "not set": the GUI
#: blocks Save; the launcher infers it from the Steam %command% and only
#: refuses to guess for local games (exit 18).
RUNTIME_TYPES = frozenset(t.value for t in RuntimeType)


#: Steam Linux Runtimes a local native game can run inside, keyed by the
#: name umu knows (``PROTONPATH=umu-<name>``) with the label the dialog
#: shows. Steam picks the runtime for its own native games.
STEAM_RUNTIMES = {
    "scout": "Steam Linux Runtime 1.0 (scout)",
    "soldier": "Steam Linux Runtime 2.0 (soldier)",
    "sniper": "Steam Linux Runtime 3.0 (sniper)",
    "steamrt4": "Steam Linux Runtime 4.0 (steamrt4)",
}

#: Compact Runtime column names; the full labels above stay in the dialog.
STEAM_RUNTIME_SHORT = {
    "scout": "SLR 1.0",
    "soldier": "SLR 2.0",
    "sniper": "SLR 3.0",
    "steamrt4": "SLR 4.0",
}


def normalize_runtime(value: object) -> str:
    """Return a known runtime type, or "" (unset).

    Legacy configs carry the runtime in ``[general] environment`` (older
    still: ``game_type``, or "auto") and a free-form ``platform`` label;
    all of them load as unset and those keys are dropped on the next
    save (no migration shims before 1.0).
    """
    text = str(value or "").strip().lower()
    return text if text in RUNTIME_TYPES else ""


def platform_for(runtime: object) -> str:
    """Target system of a runtime ("" when unset)."""
    kind = normalize_runtime(runtime)
    if kind == RuntimeType.NATIVE:
        return "Linux"
    return "Windows" if kind else ""


def normalize_steam_runtime(value: object) -> str:
    """Return a known Steam Linux Runtime name, or "" (disabled)."""
    text = str(value or "").strip().lower()
    return text if text in STEAM_RUNTIMES else ""


def steam_runtime_label(value: object) -> str:
    """Full label of a Steam Linux Runtime ("" when unset or unknown)."""
    return STEAM_RUNTIMES.get(normalize_steam_runtime(value), "")


def runtime_label(runtime: object, is_steam: bool, steam_runtime: object = "") -> str:
    """Library label for how the game runs ("" when unset or invalid).

    A Steam game gets its runtime from Steam, so the label never carries a
    version; a local native game names the one it was configured with.
    Steam's Proton is Steam-exclusive and only Steam games run it, so an
    invalid pairing labels nothing (the launcher refuses it at launch).
    """
    kind = normalize_runtime(runtime)
    if kind == RuntimeType.PROTON:
        return "Steam Proton" if is_steam else ""
    if kind == RuntimeType.NATIVE:
        if is_steam:
            return "Steam Runtime"
        name = normalize_steam_runtime(steam_runtime)
        return f"Steam Runtime ({name})" if name else "Native"
    if kind == RuntimeType.WINE:
        return "" if is_steam else "Wine"
    if kind == RuntimeType.UMU:
        return "" if is_steam else "UMU"
    return ""


def runtime_short_label(runtime: object, is_steam: bool, steam_runtime: object = "") -> str:
    """Compact Runtime column label: ``SLR 4.0`` instead of the full name.

    Steam picks its native runtime, so its version stays unknown ("SLR");
    a local native game names the one it was configured with.
    """
    kind = normalize_runtime(runtime)
    if kind == RuntimeType.NATIVE and is_steam:
        return "SLR"
    if kind == RuntimeType.NATIVE:
        name = normalize_steam_runtime(steam_runtime)
        return STEAM_RUNTIME_SHORT[name] if name else "Native"
    return runtime_label(kind, is_steam, steam_runtime)


@dataclass
class GeneralConfig:
    appid: str = ""
    name: str = ""  # display name for local (non-Steam) games; Steam names come from Steam
    custom_executable: str = ""
    show_menu: bool = False  # pre-launch menu (also forced by --menu flag)
    menu_timeout: int = 0  # auto-launch countdown in seconds (0 = wait forever)
    custom_prefix: str = ""  # e.g. "zink-run", innermost command wrapper
    profile: str = ""  # global profile last applied (provenance only)
    categories: list[str] = field(default_factory=list[str])  # tags, multiple per game
    launch_args: str = ""  # extra args appended to the game command
    launch_cwd: str = ""  # working-directory override ("" = exe folder for local games)
    installed_at: str = ""  # ISO instant of the first save ("" = old config, use file birth)
    #: CSV of EDIT_UNLOCKABLE_FIELDS the user unlocked for editing. Empty
    #: means the id and the name are locked (the default).
    edit_unlocked: str = ""
    hidden: bool = False  # hidden from the library (visual state only)
    favorite: bool = False  # favorite mark (visual state only)


#: Manual game metadata: provider-filled values use the same keys later.
REGIONS = ("eu", "jp", "us", "world")
GAME_STATUSES = (
    "abandoned",
    "beaten",
    "completed",
    "not_played",
    "on_hold",
    "plan_to_play",
    "played",
    "playing",
)
#: Metadata fields a lock protects from every download, in the order the
#: config writes them. `steam_appid` is identity and categories are
#: taxonomy, so neither takes a lock.
LOCKABLE_FIELDS = (
    "description",
    "developer",
    "publisher",
    "genre",
    "series",
    "age_ratings",
    "region",
    "status",
    "tag",
    "tags",
    "version",
    "date",
)
#: Board -> ratings, in the picker order. Stored as the display strings.
AGE_RATING_GROUPS = (
    ("PEGI", ("PEGI 3", "PEGI 7", "PEGI 12", "PEGI 16", "PEGI 18")),
    ("ESRB", ("ESRB E", "ESRB E10+", "ESRB T", "ESRB M", "ESRB AO", "ESRB RP")),
    ("USK", ("USK 0", "USK 6", "USK 12", "USK 16", "USK 18")),
    ("CERO", ("CERO A", "CERO B", "CERO C", "CERO D", "CERO Z")),
    ("ACB", ("ACB G", "ACB PG", "ACB M", "ACB MA15+", "ACB R18+")),
    ("IARC", ("IARC 3", "IARC 7", "IARC 12", "IARC 16", "IARC 18")),
    ("GRAC", ("GRAC All", "GRAC 12", "GRAC 15", "GRAC 18")),
    (
        "ClassInd",
        (
            "ClassInd L",
            "ClassInd 10",
            "ClassInd 12",
            "ClassInd 14",
            "ClassInd 16",
            "ClassInd 18",
        ),
    ),
)
#: Boards shown without expanding the picker; the rest stay available in
#: the secondary section. Ordering is alphabetical at display time.
DEFAULT_AGE_RATING_BOARDS = ("PEGI", "ESRB", "CERO", "ClassInd")
AGE_RATINGS = tuple(rating for _board, ratings in AGE_RATING_GROUPS for rating in ratings)


@dataclass
class MetadataConfig:
    """Optional per-game identity extras, shown as name suffixes."""

    version: str = ""  # free-form, shown as "Name [version]"
    date: str = ""  # YYYY-MM-DD, YYYY-MM or YYYY ("" = unset)
    tag: str = ""  # free-form state label, shown as "Name (TAG)"
    description: str = ""  # synopsis; distinct from the personal notes
    developer: str = ""
    publisher: str = ""
    genre: str = ""  # free-form, comma-separated for several
    series: str = ""
    age_ratings: list[str] = field(default_factory=list[str])  # AGE_RATINGS values
    region: str = ""  # eu|jp|us|world ("" = unset)
    status: str = ""  # one of GAME_STATUSES ("" = unset)
    # CSV of LOCKABLE_FIELDS a download must never replace, in canonical
    # order ("" = none). Case-insensitive on load, unknown names dropped.
    locked: str = ""
    # A local game's own Steam store link: digits only, "" when it has
    # none. A Steam ID derives its AppID, so this field is ignored there.
    steam_appid: str = ""
    # VNDB visual-novel id ("v2002"): identity for the VNDB provider. The
    # provider menu decides the source; an empty id searches by title.
    vndb_id: str = ""
    # VNDB release id ("r1234") qualifying that visual novel: the pick
    # drives the date and publisher rows. Identity too, so no lock; it is
    # ignored and dropped when the visual-novel id is empty.
    vndb_release: str = ""
    # IGDB game id ("1145360"): identity like the two above, so it takes no
    # lock. The provider menu chooses the source; an empty id searches.
    igdb_id: str = ""
    # The game's tags: provider suggestions plus the user's edits, kept in
    # the global tags.toml store. Not the sidebar categories and not the
    # `tag` state label. Download Metadata fills an empty list or replaces
    # it when the switch is on; the tag picker edits it and Save persists.
    tags: list[str] = field(default_factory=list[str])
    # The game's links: provider pages plus the user's own rows, edited
    # in the dialog and opened in the browser. A provider download only
    # appends urls the game does not carry yet; manual rows stay put.
    links: list[dict[str, str]] = field(default_factory=list[dict[str, str]])


def clean_links(value: object) -> list[dict[str, str]]:
    """Link rows: dicts with a url, the name falling back to the host.

    Entries without a usable url are dropped and later duplicates of a
    url lose, so a provider page never lands twice.
    """
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    items: list[object] = cast("list[object]", value) if isinstance(value, (list, tuple)) else []
    for raw_item in items:
        if not isinstance(raw_item, dict):
            continue
        item = cast("dict[str, object]", raw_item)
        url = str(item.get("url", "") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        name = str(item.get("name", "") or "").strip() or urlparse(url).netloc or url
        rows.append({"name": name, "url": url})
    return rows


def normalize_locked_fields(value: object) -> str:
    """Known lockable field names as canonical CSV ("" when none)."""
    if isinstance(value, str):
        names = value.split(",")
    elif isinstance(value, (list, tuple)):
        names = [str(name) for name in cast("list[object]", value)]
    else:
        names = []
    wanted = {str(name).strip().lower() for name in names}
    return ",".join(name for name in LOCKABLE_FIELDS if name in wanted)


#: General fields whose edit lock lives in ``[general] edit_unlocked``.
#: The list stores the UNLOCKED ones: empty means every field is locked,
#: which is the default for new and existing configs.
EDIT_UNLOCKABLE_FIELDS = ("id", "name")


def normalize_edit_unlocked(value: object) -> str:
    """Unlocked edit fields as canonical CSV ("" when all are locked)."""
    if isinstance(value, str):
        names = value.split(",")
    elif isinstance(value, (list, tuple)):
        names = [str(name) for name in cast("list[object]", value)]
    else:
        names = []
    wanted = {str(name).strip().lower() for name in names}
    return ",".join(name for name in EDIT_UNLOCKABLE_FIELDS if name in wanted)


def normalize_steam_appid(value: object) -> str:
    """Digits-only Steam AppID ("" for anything else)."""
    text = str(value or "").strip()
    return text if text.isdigit() else ""


def normalize_vndb_id(value: object) -> str:
    """VNDB visual-novel id like ``v2002`` ("" for anything else)."""
    text = str(value or "").strip().lower().rstrip("/")
    if "vndb.org/" in text:
        text = text.rsplit("/", 1)[-1]
    if text.isdigit():
        text = f"v{text}"
    return text if re.fullmatch(r"v\d+", text) else ""


def normalize_vndb_release(value: object) -> str:
    """VNDB release id like ``r1234`` ("" for anything else)."""
    text = str(value or "").strip().lower().rstrip("/")
    if "vndb.org/" in text:
        text = text.rsplit("/", 1)[-1]
    if text.isdigit():
        text = f"r{text}"
    return text if re.fullmatch(r"r\d+", text) else ""


def normalize_igdb_id(value: object) -> str:
    """IGDB game id, digits only ("" for anything else)."""
    text = str(value or "").strip()
    return text if text.isdigit() else ""


@dataclass
class EnvConfig:
    vars: dict[str, str] = field(default_factory=dict[str, str])


@dataclass
class PrePostConfig:
    pre_command: str = ""
    pre_args: list[str] = field(default_factory=list[str])
    post_command: str = ""
    post_args: list[str] = field(default_factory=list[str])
    timeout: int = 60
    run_in_shell: bool = False


@dataclass
class GamemodeConfig:
    feral_gamemode: bool = False
    cachyos_game_performance: bool = False


@dataclass
class GamescopeConfig:
    enable: bool = False
    args: str = ""  # e.g. "-f -H 1080 -r 144"


@dataclass
class MangohudConfig:
    enable: bool = False
    args: str = ""
    config_file: str = ""  # filename inside MangoHud config dir, "" = default
    fps_limit: int = 0  # MangoHud fps_limit (0 = off)


@dataclass
class LudusaviConfig:
    enable: bool = False
    restore: bool = True
    backup: bool = True
    name_override: str = ""
    use_gui: bool = True


@dataclass
class NightlightConfig:
    disable_during_game: bool = False
    provider: str = "auto"  # auto|plasma|gnome|off


@dataclass
class DisplayConfig:
    provider: str = "auto"  # auto|plasma|gnome|wlroots|x11|off
    output: str = ""  # empty = current output
    mode: str = ""  # WIDTHxHEIGHT[@RATE]; empty = feature off
    dip_seconds: int = 8  # same-mode dip dwell (VRAM workaround), 3-15


@dataclass
class NotificationsConfig:
    notify_on_launch: bool = True


@dataclass
class NotesConfig:
    text: str = ""


@dataclass
class DebugConfig:
    proton_log: bool = False
    winedebug: str = ""


@dataclass
class SessionConfig:
    inhibit_idle: bool = False


@dataclass
class NetworkConfig:
    """Per-game network isolation (unprivileged network namespace)."""

    block_internet: bool = False


@dataclass
class RtUpscaleConfig:
    enable: bool = False
    args: str = ""


@dataclass
class RuntimeConfig:
    """Runtime choice and prefix overrides (empty = use the global setting).

    ``type`` is the one stored axis of how the game runs (see
    ``RuntimeType``); ``prefix`` and ``tool`` mean whatever it makes them
    mean, because only one runtime is active at a time:

    - ``prefix``: Steam compatdata dir (``STEAM_COMPAT_DATA_PATH``) for
      ``proton``; the prefix **base** for ``wine``/``umu``, whose
      ``WINEPREFIX`` is ``<base>/<folder>`` (see ``prefix_dir``).
    - ``tool``: preferred Steam compat tool for ``proton``; the Wine
      executable for ``wine``; the umu ``PROTONPATH`` for ``umu``.

    ``steam_runtime`` names a Steam Linux Runtime (see ``STEAM_RUNTIMES``)
    for a local native game; umu runs it inside that runtime. It is
    ignored for every other case: Steam picks the runtime itself and a
    Windows build runs under Wine/umu instead.
    """

    type: str = ""  # "" (not set)|proton|native|wine|umu
    # Proton only: wipe this game's own compatdata/<appid> prefix before launch.
    fresh_prefix: bool = False
    winetricks_verbs: list[str] = field(default_factory=list[str])
    prefix: str = ""  # Steam compatdata dir / local base ("" = Steam default / prefix_base)
    # Local wine/umu only: ``prefix`` is the WINEPREFIX itself, not a base.
    # Imported games point at a prefix another launcher owns, so the path
    # must survive verbatim; the prefix is never moved or deleted.
    prefix_exact: bool = False
    prefix_name: str = ""  # local only: friendly dir name under prefix_base ("" = appid)
    tool: str = ""  # runtime tool ("" = Steam default / global preference)
    steam_runtime: str = ""  # local native only: scout|soldier|sniper|steamrt4


#: Graphics translation layers offered for local Wine/UMU games. DXVK and
#: vkd3d-proton cover different Direct3D versions, so they combine; "wine"
#: is Wine's own builtin vkd3d for D3D12 (lower compatibility).
GRAPHICS_VKD3D_MODES = ("", "proton", "wine")


def normalize_graphics_vkd3d(value: object) -> str:
    """Configured D3D12 layer: "" (builtin), "proton" or "wine"."""
    text = str(value or "").strip().lower()
    if text in ("proton", "vkd3d-proton"):
        return "proton"
    if text in ("wine", "vkd3d-wine"):
        return "wine"
    return ""


@dataclass
class GraphicsConfig:
    """Graphics translation layers installed into a local game's prefix."""

    dxvk: bool = False  # D3D9/10/11 through DXVK
    dxvk_version: str = ""  # "" = newest installed DXVK
    vkd3d: str = ""  # ""|proton|wine for D3D12
    vkd3d_version: str = ""  # "" = newest installed vkd3d-proton


@dataclass
class ArtworkConfig:
    icon: str = ""  # explicit per-game icon override (file path)
    cover: str = ""  # explicit per-game cover/portrait image (file path)
    banner: str = ""  # explicit per-game banner/landscape image (file path)
    background: str = ""  # explicit per-game wide backdrop (falls back to banner)
    artwork_appid: str = ""  # Steam AppID whose art this game uses
    provider: str = ""  # "" = global preference, else steam|sgdb|igdb|vndb


#: Artwork providers a game or the global preference may name.
ARTWORK_PROVIDERS = ("steam", "sgdb", "igdb", "vndb")


def normalize_artwork_provider(value: object) -> str:
    """Per-game artwork provider: "" (global), "steam", "sgdb", "igdb" or "vndb"."""
    text = str(value or "").strip().lower()
    return text if text in ARTWORK_PROVIDERS else ""


#: Sidebar width bounds, in grid units: Kirigami's drawer minimum is 8
#: and its default maximum is 25. 0 keeps the built-in default (12); a
#: dragged width is clamped so a stray value cannot hide the library.
DRAWER_WIDTH_DEFAULT = 12
DRAWER_WIDTH_MIN = 10
DRAWER_WIDTH_MAX = 25


def clamp_drawer_width(value: object) -> int:
    """Sidebar width in grid units: 0 (default) or 10..25."""
    try:
        units = int(cast("int | float | str", value))
    except (TypeError, ValueError):
        return 0
    if units <= 0:
        return 0
    return max(DRAWER_WIDTH_MIN, min(DRAWER_WIDTH_MAX, units))


def normalize_artwork_format(value: object) -> str:
    """Stored-art format: "auto", "avif", "webp", "jpeg" or "png"."""
    text = str(value or "").strip().lower()
    return text if text in ("auto", "avif", "webp", "jpeg", "png") else "auto"


def clean_artwork_quality(value: object) -> int:
    """Quality for stored art: 1-100, 85 when the value is unusable."""
    try:
        number = int(cast("int | float | str", value))
    except (TypeError, ValueError):
        return 85
    return max(1, min(100, number))


@dataclass
class AudioConfig:
    sink: str = ""  # output sink for the session ("" = system default)


#: Bumped when the default library column layout changes. A saved layout
#: one version back gains the new columns (order and widths kept); an
#: older or invalid one resets once to the current defaults.
COLUMN_LAYOUT_VERSION = 2


@dataclass
class Preferences:
    """Program-level preferences (never per-game)."""

    # The settings footer blocks start collapsed: they are reference
    # material (dependency marks, the launch command), and expanded they
    # cost every tab a third of its height.
    show_preview: bool = False
    # Library display: the selected game's background art behind the
    # views, and its preview on hover. Both off so nothing changes until
    # asked for.
    library_backdrop: bool = False
    background_preview: bool = False
    # Game info panel (toolbar toggle): new-game info without opening
    # the settings dialog. Contains its own background art gate above.
    info_panel: bool = False
    # How strongly the backdrop art shows through its theme dim: percent
    # of the picture (10-60), not the dim.
    backdrop_visibility: int = 30
    # Extra weight for the text drawn over the backdrop art.
    backdrop_bold: bool = False
    # Library view state, persisted like the drawer and column layout.
    library_view: str = "list"  # list|cards
    list_art: str = "icon"  # icon|banner
    card_columns: int = 4  # 2..6
    hidden_games_mode: str = "hide"  # hide|separate|only
    show_dependency_status: bool = False
    # Removed game configs sit in the trash for this many days (0 = delete
    # at once); restoring is manual from the Removed Games dialog.
    trash_days: int = 30
    # Downloadable-cache budget in MiB (0 = off): eviction and write
    # refusal share this one limit; manual artwork is exempt.
    cache_budget_mb: int = 0
    tray_enable: bool = False
    tray_icon: str = "normal"  # normal|mono
    minimize_to_tray: bool = False
    close_to_tray: bool = False
    close_to_tray_on_game_start: bool = False
    sgdb_api_key: str = ""
    igdb_client_id: str = ""  # Twitch application, for the IGDB provider
    igdb_client_secret: str = ""
    artwork_source: str = "steam"  # steam|sgdb|igdb|vndb: which provider a fetch tries first
    artwork_format: str = "auto"  # auto|avif|webp|jpeg|png: how stored art is written
    artwork_quality: int = 85  # 1-100 for the lossy storage format
    # Skip provider-flagged explicit or violent art on downloads. Off by
    # default: only VNDB and SteamGridDB flag their images.
    hide_explicit_artwork: bool = False
    column_order: str = ""  # visual order of logical columns, e.g. "0,1,3,2"
    hidden_columns: str = ""  # hidden logical columns, e.g. "1,3"
    column_widths: str = ""  # fitted widths, e.g. "1=210,2=90"
    column_layout_version: int = 0  # 0 = layout saved before the defaults
    # Library tag filter: selected names and the AND (all) / OR (any) mode.
    tag_filter: list[str] = field(default_factory=list[str])
    tag_match_any: bool = False
    # Library sort: role name and direction, restored with the view.
    sort_role: str = "gameName"
    sort_descending: bool = False
    tray_quick_launch: bool = True  # recent games section in the tray menu
    tray_quick_count: int = 5  # recent games shown (1-10)
    language: str = "system"  # system locale, "en" for English, or a locale code
    # Runtime paths (empty = built-in default). Directory lists use the
    # platform path separator (":") so paths with commas survive.
    prefix_base: str = ""  # "" = $XDG_DATA_HOME/tkarcade/prefixes
    # Wine builds stay where they are: "name=path" entries joined by the
    # platform path separator. The default names one of them ("" = PATH).
    wine_versions: str = ""
    wine_default: str = ""
    proton_default: str = ""  # dialog preselection ("" = first found)
    # Graphics layers: extra version roots live in
    # <runtimes>/.external.json (see external_dirs), not in this file.
    dxvk_default: str = ""  # version name ("" = newest installed)
    vkd3d_default: str = ""
    dxvk_source: str = "official"  # official|sarek|gplasync|custom:owner/repo
    vkd3d_source: str = "official"
    download_mirror: str = ""  # https:// prefix for GitHub asset downloads
    web_browser: str = ""  # command or path for itch.io HTML games ("" = system opener)
    main_window_size: str = ""  # "WxH", "" means the 1280x720 default
    main_window_maximized: bool = False  # restore maximized on open
    drawer_mode: str = "collapsible"  # overlay|collapsible (Kirigami drawer)
    drawer_collapsed: bool = True  # collapsible drawer starts collapsed
    drawer_width: int = 0  # sidebar width in grid units (0 = built-in default)


@dataclass
class StoreConfig:
    """A store identity (itch.io now; future Epic/GOG).

    ``kind`` and ``id`` identify the store entry. ``path`` and ``target``
    locate the installed launch target for repair and Browse; both stay
    empty for a game that only records a store link.
    """

    kind: str = ""  # gog|epic|amazon|humble|itch|... ("" = no store)
    id: str = ""  # the store's own game ID
    path: str = ""  # install root (absolute, machine-local)
    target: str = ""  # launch target relative to path


@dataclass
class GameConfig:
    general: GeneralConfig = field(default_factory=GeneralConfig)
    store: StoreConfig = field(default_factory=StoreConfig)
    metadata: MetadataConfig = field(default_factory=MetadataConfig)
    env: EnvConfig = field(default_factory=EnvConfig)
    pre_post: PrePostConfig = field(default_factory=PrePostConfig)
    gamemode: GamemodeConfig = field(default_factory=GamemodeConfig)
    gamescope: GamescopeConfig = field(default_factory=GamescopeConfig)
    mangohud: MangohudConfig = field(default_factory=MangohudConfig)
    ludusavi: LudusaviConfig = field(default_factory=LudusaviConfig)
    nightlight: NightlightConfig = field(default_factory=NightlightConfig)
    display: DisplayConfig = field(default_factory=DisplayConfig)
    notifications: NotificationsConfig = field(default_factory=NotificationsConfig)
    notes: NotesConfig = field(default_factory=NotesConfig)
    debug: DebugConfig = field(default_factory=DebugConfig)
    session: SessionConfig = field(default_factory=SessionConfig)
    network: NetworkConfig = field(default_factory=NetworkConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)
    graphics: GraphicsConfig = field(default_factory=GraphicsConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    rtupscale: RtUpscaleConfig = field(default_factory=RtUpscaleConfig)
    artwork: ArtworkConfig = field(default_factory=ArtworkConfig)
    # Unknown keys preserved per section for forward-compat round-trip:
    # {section: {key: value}}. Written back verbatim on save.
    extra: dict[str, dict[str, object]] = field(default_factory=dict[str, dict[str, object]])

    @property
    def appid(self) -> str:
        return self.general.appid


_TRAILING_VERSION = re.compile(r"^(?P<name>.+?)\s*\[(?P<version>[^\[\]]+)\]\s*$")
_VERSION_TOKEN = re.compile(r"\[(?P<version>v\d[\w.\-]*)\]", re.IGNORECASE)
_TRAILING_TAG = re.compile(r"^(?P<name>.+?)\s*\((?P<tag>[^()]+)\)\s*$")
_METADATA_DATE = re.compile(r"^(?P<y>\d{4})(?:-(?P<m>\d{2})(?:-(?P<d>\d{2}))?)?$")

#: Parenthesized state labels the name rule lifts into `[metadata] tag`
#: (the display suffix `Name (TAG)`). Ordinary parentheses — a year, an
#: edition, a platform — stay in the name.
STATE_TAG_LABELS = (
    "abandoned",
    "beaten",
    "completed",
    "not played",
    "on hold",
    "plan to play",
    "played",
    "playing",
)


def _is_state_tag(text: str) -> bool:
    return " ".join(str(text or "").split()).casefold() in STATE_TAG_LABELS


def split_name_suffixes(name: str) -> tuple[str, str, str]:
    """Split the display suffixes off a game name: (name, version, tag).

    The display adds ``Name [version] (TAG)`` (`game_display_name`), so
    the save and import rules read that shape back. Every trailing
    parenthesized label becomes a state tag (``", "``-joined when there
    are several), and the version is whatever sits inside the bracket
    right before them: ``V.I.R.T.U.E.S. [v17] (Completed)`` becomes
    ``("V.I.R.T.U.E.S.", "v17", "Completed")`` and ``Game [v1.05 Premium]
    (Completed) (FVA)`` becomes ``("Game", "v1.05 Premium", "Completed,
    FVA")``. Without a version bracket only a known state label counts,
    so ordinary parentheses (``DOOM (1993)``) stay in the name; a name
    that is nothing but a bracket stays untouched.
    """
    text = str(name or "").strip()
    labels: list[str] = []
    head = text
    while True:
        match = _TRAILING_TAG.match(head)
        if match is None:
            break
        labels.insert(0, match["tag"].strip())
        head = match["name"].strip()
    version = ""
    match = _TRAILING_VERSION.match(head)
    if match is not None and match["name"].strip():
        text = match["name"].strip()
        version = match["version"].strip()
        tag = ", ".join(labels)
    else:
        tag = ""
        if labels and _is_state_tag(labels[-1]):
            tag = labels[-1]
            match = _TRAILING_TAG.match(text)
            if match is not None:
                text = match["name"].strip()
        found = list(_VERSION_TOKEN.finditer(text))
        if found:
            last = found[-1]
            rest = f"{text[: last.start()]} {text[last.end() :]}".strip()
            if rest:
                text = " ".join(rest.split())
                version = last.group("version").strip()
    return text, version, tag


def split_name_version(name: str) -> tuple[str, str]:
    """(name, version) for callers that do not carry the state tag."""
    name, version, _tag = split_name_suffixes(name)
    return name, version


def game_display_name(name: str, cfg: GameConfig | None) -> str:
    """Name with the optional ``[version]`` and ``(TAG)`` suffixes.

    Rendered, never stored: the config keeps the plain name.
    """
    label = name.strip()
    if cfg is None:
        return label
    if cfg.metadata.version:
        label = f"{label} [{cfg.metadata.version}]"
    if cfg.metadata.tag:
        label = f"{label} ({cfg.metadata.tag})"
    return label


def metadata_date_valid(value: str) -> bool:
    """Accept ``YYYY``, ``YYYY-MM`` and ``YYYY-MM-DD`` (empty is fine)."""
    text = value.strip()
    if not text:
        return True
    match = _METADATA_DATE.match(text)
    if match is None:
        return False
    month = int(match["m"] or 1)
    day = int(match["d"] or 1)
    try:
        datetime.date(int(match["y"]), month, day)
    except ValueError:
        return False
    return True


def _to_toml_value(obj: object) -> dict[str, object]:
    d: dict[str, object] = cast("dict[str, object]", asdict(cast("Any", obj)))
    d.pop("extra", None)
    return d


def to_toml_dict(cfg: GameConfig) -> dict[str, dict[str, object]]:
    general = _to_toml_value(cfg.general)
    general["gameid"] = general.pop("appid", "")
    metadata = _to_toml_value(cfg.metadata)
    metadata["genre"] = normalize_genre(metadata.get("genre", ""))
    metadata["tags"] = normalize_tags(metadata.get("tags", []))
    metadata["links"] = clean_links(metadata.get("links", []))
    data: dict[str, dict[str, object]] = {
        "general": {"config_version": CONFIG_VERSION, **general},
        "store": _to_toml_value(cfg.store),
        "metadata": metadata,
        "env": {"vars": cast("dict[str, object]", dict(cfg.env.vars))},
        "pre_post": _to_toml_value(cfg.pre_post),
        "gamemode": _to_toml_value(cfg.gamemode),
        "gamescope": _to_toml_value(cfg.gamescope),
        "mangohud": _to_toml_value(cfg.mangohud),
        "ludusavi": _to_toml_value(cfg.ludusavi),
        "nightlight": _to_toml_value(cfg.nightlight),
        "display": _to_toml_value(cfg.display),
        "notifications": _to_toml_value(cfg.notifications),
        "notes": _to_toml_value(cfg.notes),
        "debug": _to_toml_value(cfg.debug),
        "session": _to_toml_value(cfg.session),
        "network": _to_toml_value(cfg.network),
        "runtime": _to_toml_value(cfg.runtime),
        "graphics": _to_toml_value(cfg.graphics),
        "audio": _to_toml_value(cfg.audio),
        "rtupscale": _to_toml_value(cfg.rtupscale),
        "artwork": _to_toml_value(cfg.artwork),
    }
    for section, keys in cfg.extra.items():
        body = data.get(section)
        if body is not None:
            for k, v in keys.items():
                if k not in body:
                    body[k] = v
        else:
            data[section] = dict(keys)
    return data


_SIMPLE_ESCAPES = {"\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}
_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


def _escape_str(s: str) -> str:
    """Escape a Python string as a TOML basic string.

    TOML forbids every control character except a literal tab; without
    this, a pasted CR produced an unreadable file and the next load
    silently fell back to defaults.
    """
    out: list[str] = []
    for ch in s:
        esc = _SIMPLE_ESCAPES.get(ch)
        if esc is not None:
            out.append(esc)
        elif ch in ("\\", '"'):
            out.append("\\" + ch)
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append(f"\\u{ord(ch):04X}")
        else:
            out.append(ch)
    return "".join(out)


def _fmt_key(k: object) -> str:
    """Render a key bare when possible, quoted otherwise."""
    key = str(k)
    return key if _BARE_KEY.fullmatch(key) else '"' + _escape_str(key) + '"'


def _fmt_value(v: object) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_fmt_value(x) for x in cast("list[object]", v)) + "]"
    if isinstance(v, dict):
        items = ", ".join(
            f'"{_escape_str(str(k))}" = {_fmt_value(v2)}'
            for k, v2 in cast("dict[str, object]", v).items()
        )
        return "{ " + items + " }"
    return '"' + _escape_str(str(v)) + '"'


def _render_toml(data: Mapping[str, Mapping[str, object]]) -> str:
    """Minimal TOML writer (avoid extra deps)."""
    lines: list[str] = []
    for section, body in data.items():
        lines.append(f"[{_fmt_key(section)}]")
        for key, val in body.items():
            lines.append(f"{_fmt_key(key)} = {_fmt_value(val)}")
        lines.append("")
    return "\n".join(lines)


def write_atomic(path: Path, text: str) -> None:
    """Write text atomically (see `xdg.write_atomic_bytes`)."""
    xdg.write_atomic_bytes(Path(path), text.encode("utf-8"))


def game_file(appid: str) -> Path:
    """Config path for an AppID. The stem is sanitized so crafted AppIDs
    (e.g. from manual GUI input) cannot escape games_dir()."""
    return xdg.games_dir() / f"{xdg.safe_stem(appid)}.toml"


# --- Removed-game trash and pre-import backups --------------------------

#: Days a removed game's config stays restorable (0 = delete immediately).
TRASH_DAYS_DEFAULT = 30
TRASH_DAYS_MAX = 3650
#: Automatic pre-import backups kept in the state dir.
IMPORT_BACKUPS_KEEP = 10


def clamp_trash_days(value: object) -> int:
    """Trash retention in days, clamped to 0-3650 (default 30)."""
    try:
        return min(TRASH_DAYS_MAX, max(0, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return TRASH_DAYS_DEFAULT


def clamp_cache_budget_mb(value: object) -> int:
    """Downloadable-cache budget in MiB, clamped to 0-65536 (0 = off)."""
    try:
        return min(65536, max(0, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


def trash_dir() -> Path:
    return xdg.app_state_dir() / "trash"


def import_backups_dir() -> Path:
    return xdg.app_state_dir() / "backups"


def _trash_stamp(path: Path) -> int | None:
    m = re.match(r"^(\d+)-.+\.toml$", path.name)
    return int(m.group(1)) if m else None


def trash_game(appid: str, days: int | None = None) -> None:
    """Remove a game config: move it to the trash, or delete when off."""
    path = game_file(appid)
    if not path.exists():
        return
    if days is None:
        days = clamp_trash_days(load_preferences().trash_days)
    # Under the per-game lock so a prefix delete/waiting restore for
    # this AppID cannot interleave with the move (see restore below).
    with _game_lock(appid):
        if days <= 0:
            path.unlink(missing_ok=True)
            return
        d = trash_dir()
        d.mkdir(parents=True, exist_ok=True)
        stamp = int(time.time())
        base = f"{stamp}-{xdg.safe_stem(appid)}"
        dest = d / f"{base}.toml"
        n = 1
        while dest.exists():
            dest = d / f"{base}-{n}.toml"
            n += 1
        try:
            os.replace(path, dest)
        except OSError:
            shutil.move(os.fspath(path), os.fspath(dest))


def purge_expired_trash(days: int | None = None) -> int:
    """Delete trash entries older than the retention window."""
    d = trash_dir()
    if not d.is_dir():
        return 0
    if days is None:
        try:
            days = clamp_trash_days(load_preferences().trash_days)
        except Exception:
            days = TRASH_DAYS_DEFAULT
    cutoff = int(time.time()) - max(0, days) * 86400
    removed = 0
    for path in list(d.glob("*.toml")):
        stamp = _trash_stamp(path)
        if stamp is None:
            continue
        if days <= 0 or stamp <= cutoff:
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def trashed_games() -> list[dict[str, object]]:
    """Rows for the Removed Games dialog (expired entries purged first)."""
    purge_expired_trash()
    try:
        days = clamp_trash_days(load_preferences().trash_days)
    except Exception:
        days = TRASH_DAYS_DEFAULT
    rows: list[tuple[int, dict[str, object]]] = []
    d = trash_dir()
    if not d.is_dir():
        return []
    for path in d.glob("*.toml"):
        stamp = _trash_stamp(path)
        if stamp is None:
            continue
        data = _read_toml(path)
        raw_general = data.get("general")
        general = cast("dict[str, Any]", raw_general) if isinstance(raw_general, dict) else {}
        appid = str(general.get("gameid", "") or "").strip()
        if not appid:
            continue
        name = str(general.get("name", "") or "").strip() or appid
        removed = datetime.datetime.fromtimestamp(stamp).astimezone()
        left = 0
        if days > 0:
            remaining = stamp + days * 86400 - int(time.time())
            left = max(0, (remaining + 86399) // 86400)
        rows.append(
            (
                stamp,
                {
                    "file": path.name,
                    "appid": appid,
                    "name": name,
                    "removed": removed.strftime("%Y-%m-%d %H:%M"),
                    "days_left": left,
                },
            )
        )
    rows.sort(key=lambda item: item[0], reverse=True)
    return [row for _stamp, row in rows]


def restore_trashed_game(file: str) -> str:
    """Move one trashed config back; '' on success, else a message."""
    name = str(file or "")
    if not name or Path(name).name != name or not name.endswith(".toml"):
        return "Invalid Trash Entry."
    path = trash_dir() / name
    if not path.is_file():
        return "That Removed Game Is No Longer in the Trash."
    data = _read_toml(path)
    raw_general = data.get("general")
    general = cast("dict[str, Any]", raw_general) if isinstance(raw_general, dict) else {}
    appid = str(general.get("gameid", "") or "").strip()
    if not appid:
        return "That Trash Entry Has No Game ID."
    # Existence check and move under the per-game lock: prefix cleanup
    # holds the same lock while deleting, so a restore can never land
    # on a prefix that is halfway deleted.
    with _game_lock(appid):
        target = game_file(appid)
        if target.exists():
            return "A Game With This ID Already Exists."
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.replace(path, target)
            except OSError:
                shutil.move(os.fspath(path), os.fspath(target))
        except OSError as e:
            return f"Could Not Restore the Game: {e}"
    return ""


def empty_trash() -> int:
    d = trash_dir()
    if not d.is_dir():
        return 0
    count = 0
    for path in d.glob("*.toml"):
        if _trash_stamp(path) is None:
            continue
        try:
            path.unlink()
            count += 1
        except OSError:
            pass
    return count


def import_backups() -> list[Path]:
    d = import_backups_dir()
    if not d.is_dir():
        return []
    return sorted((p for p in d.glob("import-*.tar.gz") if p.is_file()), key=lambda p: p.name)


def import_backup_info() -> tuple[int, int]:
    """(count, total bytes) of the automatic pre-import backups."""
    files = import_backups()
    total = 0
    for path in files:
        try:
            total += path.stat().st_size
        except OSError:
            continue
    return len(files), total


def clear_import_backups() -> int:
    count = 0
    for path in import_backups():
        try:
            path.unlink()
            count += 1
        except OSError:
            pass
    return count


def _backup_before_import() -> Path:
    """Write a config tarball before an import overwrites the tree."""
    d = import_backups_dir()
    d.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime())
    dest = d / f"import-{stamp}.tar.gz"
    n = 1
    while dest.exists():
        dest = d / f"import-{stamp}-{n}.tar.gz"
        n += 1
    export_configs(dest)
    files = import_backups()
    for old in files[:-IMPORT_BACKUPS_KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    return dest


# --- Global profiles ----------------------------------------------------

#: Settings a global profile may carry, in the order the apply dialog shows.
PROFILE_GROUPS = ("commands", "performance", "system", "runtime", "graphics", "audio", "details")

#: (group, section, attribute) applied by a profile, in dialog order.
_PROFILE_FIELDS = (
    ("commands", "general", "show_menu"),
    ("commands", "general", "menu_timeout"),
    ("commands", "general", "custom_prefix"),
    ("commands", "general", "launch_args"),
    ("commands", "env", "vars"),
    ("commands", "pre_post", "pre_command"),
    ("commands", "pre_post", "pre_args"),
    ("commands", "pre_post", "post_command"),
    ("commands", "pre_post", "post_args"),
    ("commands", "pre_post", "timeout"),
    ("commands", "pre_post", "run_in_shell"),
    ("performance", "gamemode", "feral_gamemode"),
    ("performance", "gamemode", "cachyos_game_performance"),
    ("performance", "gamescope", "enable"),
    ("performance", "gamescope", "args"),
    ("performance", "mangohud", "enable"),
    ("performance", "mangohud", "args"),
    ("performance", "mangohud", "config_file"),
    ("performance", "mangohud", "fps_limit"),
    ("performance", "rtupscale", "enable"),
    ("performance", "rtupscale", "args"),
    ("performance", "debug", "proton_log"),
    ("performance", "debug", "winedebug"),
    ("system", "display", "provider"),
    ("system", "display", "output"),
    ("system", "display", "mode"),
    ("system", "display", "dip_seconds"),
    ("system", "notifications", "notify_on_launch"),
    ("system", "session", "inhibit_idle"),
    ("system", "network", "block_internet"),
    ("system", "nightlight", "disable_during_game"),
    ("system", "nightlight", "provider"),
    ("system", "ludusavi", "enable"),
    ("system", "ludusavi", "restore"),
    ("system", "ludusavi", "backup"),
    ("system", "ludusavi", "use_gui"),
    ("runtime", "runtime", "type"),
    ("runtime", "runtime", "tool"),
    ("runtime", "runtime", "steam_runtime"),
    ("graphics", "graphics", "dxvk"),
    ("graphics", "graphics", "dxvk_version"),
    ("graphics", "graphics", "vkd3d"),
    ("graphics", "graphics", "vkd3d_version"),
    ("audio", "audio", "sink"),
    ("details", "general", "categories"),
    ("details", "metadata", "age_ratings"),
    ("details", "metadata", "region"),
)

_PROFILE_DROP_SECTIONS = ("store", "artwork", "notes")
#: The only [metadata] keys a profile may carry.
_PROFILE_KEEP_METADATA = ("age_ratings", "region")
_PROFILE_DROP_GENERAL = (
    "gameid",
    "name",
    "custom_executable",
    "launch_cwd",
    "active_profile",
    "profile",
    "installed_at",
    "edit_unlocked",
    "hidden",
    "favorite",
)
_PROFILE_DROP_RUNTIME = (
    "prefix",
    "prefix_exact",
    "prefix_name",
    "fresh_prefix",
    "winetricks_verbs",
)


def global_profiles_dir() -> Path:
    """Directory holding the named global profiles (Default stays separate)."""
    return xdg.app_config_dir() / "profiles"


def global_profile_file(name: str) -> Path:
    return global_profiles_dir() / f"{profile_stem(name)}.toml"


_PROFILE_BAD = re.compile(r"[/\\\x00-\x1f]")


def profile_stem(name: str) -> str:
    """Filesystem stem that keeps spaces and Unicode, unlike safe_stem."""
    text = _PROFILE_BAD.sub("_", str(name or "").strip())
    text = text.strip(" .")
    return text[:120].strip(" .") or "unknown"


def list_global_profiles() -> list[str]:
    d = global_profiles_dir()
    if not d.exists():
        return []
    return [
        p.stem for p in sorted(d.glob("*.toml")) if p.is_file() and p.stem.casefold() != "default"
    ]


def _trim_profile_metadata(data: dict[str, Any]) -> None:
    """Keep only the shareable [metadata] keys (age ratings, region)."""
    metadata = data.get("metadata")
    if not isinstance(metadata, dict):
        return
    metadata = cast("dict[str, Any]", metadata)
    for key in list(metadata):
        if key not in _PROFILE_KEEP_METADATA:
            metadata.pop(key, None)
    if not metadata:
        data.pop("metadata", None)


def _profile_only(data: dict[str, Any]) -> dict[str, Any]:
    """Trim a config mapping to what a global profile may carry.

    Applied on save and on load, so a hand-edited file cannot inject an
    identity, a prefix path or artwork into every game it is applied to.
    """
    for section in _PROFILE_DROP_SECTIONS:
        data.pop(section, None)
    _trim_profile_metadata(data)
    general = data.get("general")
    if isinstance(general, dict):
        general = cast("dict[str, Any]", general)
        for key in _PROFILE_DROP_GENERAL:
            general.pop(key, None)
    runtime = data.get("runtime")
    if isinstance(runtime, dict):
        runtime = cast("dict[str, Any]", runtime)
        for key in _PROFILE_DROP_RUNTIME:
            runtime.pop(key, None)
    ludusavi = data.get("ludusavi")
    if isinstance(ludusavi, dict):
        cast("dict[str, Any]", ludusavi).pop("name_override", None)
    return data


def load_global_profile(name: str) -> GameConfig:
    """Read a global profile as a GameConfig (identity always empty)."""
    cfg = GameConfig()
    data = _profile_only(_read_toml(global_profile_file(name)))
    if not data:
        return cfg
    return _build(copy.deepcopy(data), cfg)


def save_global_profile(name: str, cfg: GameConfig) -> Path:
    """Write one named profile; Default is reserved for defaults.toml."""
    name = str(name or "").strip()
    if (
        not name
        or name.casefold() == "default"
        or _PROFILE_BAD.search(name)
        or profile_stem(name) != name
    ):
        raise ValueError("profile name is reserved or invalid")
    path = global_profile_file(name)
    if path.is_dir():
        raise ValueError(f"profile path is a directory: {path}")
    _keep_unparseable(path)
    write_atomic(path, _render_toml(_profile_only(to_toml_dict(cfg))))
    return path


def _clear_profile_marker(cfg: GameConfig, name: str) -> bool:
    if cfg.general.profile != name:
        return False
    cfg.general.profile = ""
    return True


def _rename_profile_marker(cfg: GameConfig, old: str, new: str) -> bool:
    if cfg.general.profile != old:
        return False
    cfg.general.profile = new
    return True


def delete_global_profile(name: str) -> None:
    """Delete a profile and clear the game markers naming it."""
    name = str(name or "").strip()
    global_profile_file(name).unlink(missing_ok=True)
    for appid in list_appids():
        try:
            update(appid, functools.partial(_clear_profile_marker, name=name))
        except Exception as e:
            log.warning("profile delete marker(%s) failed: %s", appid, e)


def rename_global_profile(old: str, new: str) -> str:
    """Rename a profile and the markers naming it; '' or an error message."""
    old, new = str(old or "").strip(), str(new or "").strip()
    if (
        not old
        or not new
        or new.casefold() == "default"
        or _PROFILE_BAD.search(new)
        or profile_stem(new) != new
    ):
        return "Invalid profile name."
    src, dest = global_profile_file(old), global_profile_file(new)
    if not src.is_file():
        return f"Profile '{old}' not found."
    if dest.exists():
        return f"Profile '{new}' already exists."
    try:
        src.rename(dest)
    except OSError as e:
        return str(e)
    for appid in list_appids():
        try:
            update(appid, functools.partial(_rename_profile_marker, old=old, new=new))
        except Exception as e:
            log.warning("profile rename marker(%s) failed: %s", appid, e)
    return ""


def _field_get(cfg: GameConfig, section: str, attr: str) -> Any:
    return getattr(getattr(cfg, section), attr)


def _field_set(cfg: GameConfig, section: str, attr: str, value: object) -> None:
    setattr(getattr(cfg, section), attr, copy.deepcopy(value))


def profile_group_fields(groups: Iterable[str]) -> list[str]:
    """The 'section.attr' keys belonging to the selected groups."""
    selected = {str(group).strip().casefold() for group in groups or ()}
    unknown = selected - set(PROFILE_GROUPS)
    if unknown:
        raise ValueError(f"unknown profile group(s): {', '.join(sorted(unknown))}")
    return [f"{section}.{attr}" for group, section, attr in _PROFILE_FIELDS if group in selected]


def profile_field_diff(cfg: GameConfig, profile: GameConfig) -> list[dict[str, object]]:
    """Every shareable field with the game and profile values."""
    out: list[dict[str, object]] = []
    for group, section, attr in _PROFILE_FIELDS:
        current = _field_get(cfg, section, attr)
        wanted = _field_get(profile, section, attr)
        out.append(
            {
                "key": f"{section}.{attr}",
                "group": group,
                "current": copy.deepcopy(current),
                "profile": copy.deepcopy(wanted),
                "changed": current != wanted,
            }
        )
    return out


def profile_keys_for(profile_name: str, keys: Iterable[str]) -> list[str]:
    """Filter 'section.attr' keys for one profile's apply.

    The Default profile carries launch behaviour only: its Details
    fields (age ratings, region) never apply, so applying Default
    cannot clear a game's metadata.
    """
    wanted = {str(key).strip() for key in keys or ()}
    if str(profile_name or "").strip().casefold() == "default":
        wanted = {
            key for key in wanted if not key.startswith("metadata.") and key != "general.categories"
        }
    return [
        f"{section}.{attr}"
        for _group, section, attr in _PROFILE_FIELDS
        if f"{section}.{attr}" in wanted
    ]


def apply_profile_fields(
    cfg: GameConfig, profile: GameConfig, keys: Iterable[str], name: str = ""
) -> None:
    """Copy only the named fields from a profile; the environment merges."""
    wanted = set(profile_keys_for(name, keys))
    applied = False
    for _group, section, attr in _PROFILE_FIELDS:
        key = f"{section}.{attr}"
        if key not in wanted:
            continue
        applied = True
        if key == "env.vars":
            cfg.env.vars.update(copy.deepcopy(profile.env.vars))
        else:
            _field_set(cfg, section, attr, _field_get(profile, section, attr))
    if applied and name:
        cfg.general.profile = str(name).strip()


def apply_profile(
    cfg: GameConfig, profile: GameConfig, groups: Iterable[str], name: str = ""
) -> None:
    """Copy the selected shareable groups from a global profile into cfg.

    Runtime copies only the choice (type/tool/steam runtime); the prefix and
    its verbs stay with the game. Commands merge the environment, so a
    game-specific variable survives the profile.
    """
    apply_profile_fields(cfg, profile, profile_group_fields(groups), name=name)


def clone_game(src_appid: str, dest_appid: str) -> None:
    """Copy a game's live config to another AppID.

    The destination snapshot is rewritten with the destination AppID
    (a plain byte copy would keep the source id inside the file).
    Overwrites the destination (callers confirm first). Raises
    ValueError when the source has nothing saved.
    """
    import shutil

    src, dest = xdg.safe_stem(src_appid), xdg.safe_stem(dest_appid)
    if not src or not dest or src == dest:
        raise ValueError(f"invalid clone: {src_appid!r} -> {dest_appid!r}")
    live = game_file(src)
    if not live.is_file():
        raise ValueError(f"no saved config for {src!r}")
    shutil.copyfile(live, game_file(dest))
    cfg = load(dest)  # reads the copy; invalid TOML loads as fresh built-ins
    cfg.general.appid = dest_appid
    cfg.general.hidden = False
    cfg.general.favorite = False
    save(cfg)


def _read_toml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        log.warning("ignoring invalid TOML %s: %s", path, e)
        return {}
    except OSError as e:
        log.warning("ignoring unreadable TOML %s: %s", path, e)
        return {}
    return data


def toml_error(path: Path) -> str | None:
    """Parse error of an existing config file; None when missing or valid.

    Unreadable files report as errors too (never raises), so GUI callers
    can warn instead of crashing the dialog open.
    """
    if not path.exists():
        return None
    try:
        if path.stat().st_size == 0:
            return "empty file"
        with path.open("rb") as f:
            tomllib.load(f)
    except OSError as e:
        return f"unreadable: {e}"
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        return str(e)
    return None


def _keep_unparseable(path: Path) -> None:
    """Copy a config that does not parse before a write replaces it.

    The caller loaded built-in defaults from that file, so writing over it
    would turn one typo into silent data loss. The copy keeps the user's
    values for a manual restore; a failed copy refuses the write.
    """
    if toml_error(path) is None:
        return
    backup = path.with_name(path.name + ".bak")
    try:
        shutil.copyfile(path, backup)
        try:
            os.chmod(backup, path.stat().st_mode & 0o777)
        except OSError:
            pass
    except OSError as e:
        raise OSError(f"refusing to overwrite unparseable {path}: {e}") from e
    log.warning("kept unparseable %s as %s", path, backup.name)


def load_with_warning(appid: str) -> tuple[GameConfig, str | None]:
    """Load a game's config without ever raising on disk errors.

    Returns ``(cfg, warning)``: warning is None when the file parses (or
    is absent — a new game starts from the defaults template); otherwise
    it explains the fallback so callers can surface it instead of silently
    showing defaults that the next save would write over the file.
    """
    path = game_file(appid)
    if not path.exists():
        try:
            cfg = load_defaults()
        except OSError:
            cfg = GameConfig()
        cfg.general.appid = appid
        return cfg, None
    try:
        cfg = load(appid)
    except OSError as e:
        fresh = GameConfig()
        fresh.general.appid = appid
        return fresh, (
            f"The saved settings for this game could not be read: {e}\n"
            "Showing built-in defaults instead. Saving will overwrite the file."
        )
    except ConfigVersionError as e:
        fresh = GameConfig()
        fresh.general.appid = appid
        return fresh, (
            f"The saved settings need a newer TKArcade ({e}).\n"
            "Showing built-in defaults instead. Saving will overwrite the file."
        )
    err = toml_error(path)
    if err:
        return cfg, (
            "The saved settings for this game could not be read "
            f"(invalid TOML): {err}\n"
            "Showing defaults instead. Saving will overwrite the file."
        )
    return cfg, None


#: Sections and general keys that never belong in defaults.toml. Identity,
#: runtime/graphics/audio switches, artwork and notes are picked per game;
#: a template carrying them would pre-fill new games.
_TEMPLATE_DROP_SECTIONS = (
    "store",
    "metadata",
    "runtime",
    "graphics",
    "audio",
    "debug",
    "artwork",
    "notes",
)
_TEMPLATE_DROP_GENERAL = (
    "gameid",
    "name",
    "custom_executable",
    "launch_cwd",
    "categories",
    "active_profile",
    "profile",
    "installed_at",
    "edit_unlocked",
    "hidden",
    "favorite",
)


def _template_only(data: dict[str, Any]) -> dict[str, Any]:
    """Drop the per-game keys from a defaults.toml mapping, in place.

    Applied on save (they are never written) and on load (a hand-edited or
    pre-split file cannot pre-fill new games).
    """
    general = data.get("general")
    if isinstance(general, dict):
        general = cast("dict[str, Any]", general)
        for key in _TEMPLATE_DROP_GENERAL:
            general.pop(key, None)
    for section in _TEMPLATE_DROP_SECTIONS:
        data.pop(section, None)
    # Ludusavi's name override names one game's saves: a template value
    # would rename every new game's lookup.
    ludusavi = data.get("ludusavi")
    if isinstance(ludusavi, dict):
        cast("dict[str, Any]", ludusavi).pop("name_override", None)
    return data


def defaults_dict() -> dict[str, Any]:
    return _read_toml(xdg.defaults_file())


def load_defaults() -> GameConfig:
    """Load the global defaults file as a GameConfig (appid empty)."""
    cfg = GameConfig()
    data = _template_only(defaults_dict())
    if not data:
        return cfg
    return _build(copy.deepcopy(data), cfg)


def save_defaults(cfg: GameConfig) -> Path:
    """Save the global defaults file: launch behaviour, no per-game fields."""
    path = xdg.defaults_file()
    _keep_unparseable(path)
    write_atomic(path, _render_toml(_template_only(to_toml_dict(cfg))))
    return path


def prefix_stem(appid: str, name: str = "", game_name: str = "") -> str:
    """Folder name for a game's prefix: explicit name, game name, AppID."""
    for source in (name, game_name):
        stem = xdg.folder_stem(source)
        if stem:
            return stem
    return xdg.safe_stem(appid)


def _prefix_root(per_game: str, base: str) -> Path:
    """Base directory for a managed prefix: per-game, preference, XDG."""
    if per_game.strip():
        return Path(per_game.strip()).expanduser()
    if base.strip():
        return Path(base.strip()).expanduser()
    return xdg.default_prefix_base()


def prefix_origin_dir(appid: str) -> str:
    """Origin subdirectory for a managed prefix (``local``/``itch``)."""
    from . import steam as steammod

    return "itch" if steammod.origin(appid) == "itch" else "local"


def prefix_dir(
    appid: str, per_game: str = "", base: str = "", name: str = "", game_name: str = ""
) -> Path:
    """WINEPREFIX of a managed game: ``<base>/<origin>/<stem>``.

    ``per_game`` (else ``base``, else the built-in XDG data location) is
    the base; the prefix itself is ``<base>/<origin>/<prefix_stem>``.
    ``name`` is the explicit ``[runtime] prefix_name`` override and wins
    over the game name, which wins over the AppID. Stems keep a crafted
    name from escaping the base.
    """
    root = _prefix_root(per_game, base)
    return root / prefix_origin_dir(appid) / prefix_stem(appid, name, game_name)


def legacy_prefix_dir(
    appid: str, per_game: str = "", base: str = "", name: str = "", game_name: str = ""
) -> Path:
    """Pre-origin layout: ``<base>/<stem>``; migration and fallback only."""
    root = _prefix_root(per_game, base)
    return root / prefix_stem(appid, name, game_name)


def _exact_prefix_paths() -> set[str]:
    """WINEPREFIX paths owned by another launcher (never migrated)."""
    paths: set[str] = set()
    for appid in list_appids():
        try:
            cfg = load(appid)
        except Exception:
            continue
        if cfg.runtime.prefix_exact and cfg.runtime.prefix.strip():
            paths.add(os.fspath(Path(cfg.runtime.prefix.strip()).expanduser()))
    return paths


def _managed_prefix_container(
    appid: str, cfg: GameConfig, prefs: Preferences, migrate: bool = True
) -> tuple[Path, bool]:
    """Resolved container and whether TKArcade may delete it.

    Migrates the old ``<base>/<stem>`` layout on first resolution when it
    is safe: no game is running and no exact prefix owns the directory.
    With ``migrate=False`` the target is only computed (preview/dry-run).
    A failed move keeps the old path in use; nothing is deleted.
    """
    new = prefix_dir(
        appid,
        cfg.runtime.prefix,
        prefs.prefix_base,
        cfg.runtime.prefix_name,
        cfg.general.name,
    )
    old = legacy_prefix_dir(
        appid,
        cfg.runtime.prefix,
        prefs.prefix_base,
        cfg.runtime.prefix_name,
        cfg.general.name,
    )
    if old == new or new.exists() or not old.is_dir():
        return new, True
    try:
        from . import running

        if running.list_running(sweep_stale=False):
            return old, True
    except Exception:
        return old, True
    if os.fspath(old) in _exact_prefix_paths():
        return old, False
    if not migrate:
        return new, True
    try:
        new.parent.mkdir(parents=True, exist_ok=True)
        old.rename(new)
        log.info("prefix: migrated %s -> %s", old, new)
        return new, True
    except OSError as e:
        log.warning("prefix: cannot migrate %s -> %s (%s)", old, new, e)
        return old, True


@dataclass(frozen=True)
class PrefixTarget:
    """A game's prefix paths: Steam compatdata/custom dir, local subfolder
    or an exact imported WINEPREFIX."""

    container: Path  # folder shown and deleted; a Steam one holds pfx inside
    wineprefix: Path  # WINEPREFIX: the container, or container/"pfx" on Steam
    managed: bool  # TKArcade-created; never Steam compatdata or an imported prefix


def prefix_target(
    appid: str,
    cfg: GameConfig | None = None,
    prefs: Preferences | None = None,
    *,
    migrate: bool = True,
) -> PrefixTarget | None:
    """Resolve a game's prefix paths (None: Steam's compatdata not created yet).

    ``cfg`` is the caller's view: the GUI's live config or the launcher's
    profile-merged one. None falls back to the local default location, as
    a config already removed by the cleanup scan still needs its path.
    A local or itch game with ``prefix_exact`` uses its stored path
    verbatim and the target is unmanaged, because another launcher owns
    it. A managed prefix migrates from the old root layout on first use;
    migrate=False only computes the target (preview/dry-run).
    """
    from . import steam as steammod

    appid = str(appid)
    if cfg is not None and steammod.is_steam_id(appid):
        custom = cfg.runtime.prefix.strip()
        if not custom:
            container = steammod.prefix_dir(appid)
            if container is None:
                return None
            return PrefixTarget(container, container / "pfx", False)
        container = Path(custom).expanduser()
        return PrefixTarget(container, container / "pfx", True)
    if prefs is None:
        prefs = load_preferences()
    if cfg is None:
        container = prefix_dir(appid, "", prefs.prefix_base, "")
        return PrefixTarget(container, container, True)
    if cfg.runtime.prefix_exact and cfg.runtime.prefix.strip():
        # The other launcher owns this WINEPREFIX: use it verbatim and let
        # cleanup/migration leave it alone.
        container = Path(cfg.runtime.prefix.strip()).expanduser()
        return PrefixTarget(container, container, False)
    container, managed = _managed_prefix_container(appid, cfg, prefs, migrate=migrate)
    return PrefixTarget(container, container, managed)


# Single source of truth for known sections/keys (load, save, extra).
SECTION_KEYS: dict[str, set[str]] = {
    "general": {
        "gameid",
        "name",
        "config_version",
        "custom_executable",
        "environment",  # legacy (pre-1.0): ignored on load, dropped on save
        "appid",  # legacy (pre-1.0): identity lives in the filename, dropped on save
        "game_type",  # legacy (pre-1.0): runtime lives in [runtime] type, dropped on save
        "platform",  # legacy (pre-1.0): derived from the runtime, dropped on save
        "show_menu",
        "menu_timeout",
        "custom_prefix",
        "active_profile",
        "profile",
        "categories",
        "launch_args",
        "launch_cwd",
        "installed_at",
        "edit_unlocked",
        "hidden",
        "favorite",
    },
    "metadata": {
        "version",
        "date",
        "tag",
        "description",
        "developer",
        "publisher",
        "genre",
        "series",
        "age_ratings",
        "region",
        "status",
        "locked",
        "steam_appid",
        "vndb_id",
        "vndb_release",
        "igdb_id",
        "tags",
        "links",
    },
    "env": {"vars"},
    "pre_post": {"pre_command", "pre_args", "post_command", "post_args", "timeout", "run_in_shell"},
    "gamemode": {"feral_gamemode", "cachyos_game_performance"},
    "gamescope": {"enable", "args"},
    "mangohud": {"enable", "args", "config_file", "fps_limit"},
    "ludusavi": {"enable", "restore", "backup", "name_override", "use_gui"},
    "nightlight": {"disable_during_game", "provider"},
    "display": {"provider", "output", "mode", "dip_seconds"},
    "notifications": {"notify_on_launch"},
    "notes": {"text"},
    "debug": {"proton_log", "winedebug"},
    "session": {"inhibit_idle"},
    "network": {"block_internet"},
    "runtime": {
        "type",
        "fresh_prefix",
        "winetricks_verbs",
        "prefix",
        "prefix_exact",
        "prefix_name",
        "tool",
        "steam_runtime",
    },
    "store": {"kind", "id", "path", "target"},
    "graphics": {"dxvk", "dxvk_version", "vkd3d", "vkd3d_version"},
    "audio": {"sink"},
    "rtupscale": {"enable", "args"},
    "artwork": {"icon", "cover", "banner", "background", "artwork_appid", "provider"},
}


def _section_known_keys(section: str) -> set[str]:
    return SECTION_KEYS.get(section, set())


def _ensure_version(data: dict[str, Any]) -> None:
    """Reject configs newer than this build (loud, never silent)."""
    general = _section(data, "general")
    version = general.get("config_version", 0)
    try:
        version = int(version)
    except (TypeError, ValueError):
        return  # malformed stamp: tolerant load, same as unknown keys
    if version > CONFIG_VERSION:
        raise ConfigVersionError(version)


def needs_newer_app(path: Path) -> bool:
    """True when the file parses but stamps a newer config_version.

    Lets GUI callers gate overwrites (Save/Reset) instead of silently
    downgrading a newer config after the loud fallback.
    """
    try:
        with path.open("rb") as f:
            raw_data: Any = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return False
    data: dict[str, Any] = cast("dict[str, Any]", raw_data) if isinstance(raw_data, dict) else {}
    general = _section(data, "general")
    try:
        return int(general.get("config_version", 0)) > CONFIG_VERSION
    except (TypeError, ValueError):
        return False


def _collect_extra(data: dict[str, Any], extra: dict[str, dict[str, object]]) -> None:
    for section, body in data.items():
        if not isinstance(body, dict):
            continue
        if section == "ludusavi":
            continue  # handled by _load_ludusavi
        body_map = cast("dict[str, Any]", body)
        if section in SECTION_KEYS:
            rest: dict[str, object] = {
                str(k): v for k, v in body_map.items() if k not in _section_known_keys(section)
            }
        else:
            rest = cast("dict[str, object]", dict(body_map))
        if rest:
            extra.setdefault(section, {}).update(rest)


def _section(data: dict[str, Any], name: str) -> dict[str, Any]:
    """Return a section mapping; wrong-shaped values become {} (fresh)."""
    body = data.get(name, {})
    return cast("dict[str, Any]", body) if isinstance(body, dict) else {}


def _as_int(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _as_bool(value: object, default: bool) -> bool:
    """Tolerant bool: plain bool() misreads "false"/"0" strings as True."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("1", "true", "yes", "y", "on"):
            return True
        if low in ("0", "false", "no", "n", "off", ""):
            return False
    return default


def _str_list(value: object) -> list[str]:
    return [str(x) for x in cast("list[object]", value)] if isinstance(value, (list, tuple)) else []


def normalize_categories(values: object) -> list[str]:
    """Trim, drop empties and dedupe category tags case-insensitively."""
    out: list[str] = []
    seen: set[str] = set()
    for value in cast("list[object]", values) if isinstance(values, (list, tuple)) else []:
        tag = str(value).strip()
        key = tag.lower()
        if tag and key not in seen:
            seen.add(key)
            out.append(tag)
    return out


#: First letter of each whitespace-separated word, after its punctuation.
_TAG_WORD = re.compile(r"(^|\s)([^\w\s]*)(\w)")


def _capitalize_tag(text: str) -> str:
    """Uppercase the first letter of each word, leaving the rest intact."""
    return _TAG_WORD.sub(
        lambda match: match.group(1) + match.group(2) + match.group(3).upper(), text
    )


def normalize_tag_name(value: object) -> str:
    """One tag: trimmed, single-spaced and title-cased without touching acronyms."""
    text = " ".join(str(value or "").split())
    return _capitalize_tag(text)


def normalize_tags(values: object) -> list[str]:
    """Canonical tag list: title case, deduped case-insensitively, sorted."""
    out: list[str] = []
    seen: set[str] = set()
    for value in cast("list[object]", values) if isinstance(values, (list, tuple)) else []:
        tag = normalize_tag_name(value)
        key = tag.lower()
        if tag and key not in seen:
            seen.add(key)
            out.append(tag)
    out.sort(key=str.lower)
    return out


def normalize_genre(value: object) -> str:
    """Canonical `; `-joined genre string, accepting older comma-only data."""
    text = str(value or "").strip()
    if not text:
        return ""
    parts = text.split(";") if ";" in text else text.split(",")
    return "; ".join(normalize_tags(parts))


@dataclass
class Category:
    """A category entity: free-form name plus the sidebar icon."""

    name: str
    icon: str = "folder"


def categories_file() -> Path:
    return xdg.app_config_dir() / "categories.toml"


def load_categories() -> list[Category]:
    """Categories created so far (they outlive their game tags)."""
    data = _read_toml(categories_file())
    table = _section(data, "categories")
    out: list[Category] = []
    seen: set[str] = set()
    for raw_name, raw_icon in table.items():
        name = str(raw_name).strip()
        key = name.lower()
        if not name or key in seen:
            continue
        seen.add(key)
        icon = str(raw_icon or "").strip()
        out.append(Category(name, icon or "folder"))
    return out


def save_categories(entries: list[Category]) -> Path:
    """Write the category store (sorted, deduped case-insensitively)."""
    table: dict[str, str] = {}
    seen: set[str] = set()
    for entry in sorted(entries, key=lambda c: c.name.strip().lower()):
        name = str(entry.name).strip()
        key = name.lower()
        if not name or key in seen:
            continue
        seen.add(key)
        table[name] = str(entry.icon or "").strip() or "folder"
    path = categories_file()
    _keep_unparseable(path)
    write_atomic(path, _render_toml({"categories": table}))
    return path


def tags_file() -> Path:
    return xdg.app_config_dir() / "tags.toml"


def load_tags() -> list[str]:
    """Tags created so far (they outlive the games that carried them)."""
    data = _read_toml(tags_file())
    table = _section(data, "tags")
    names = table.get("names", [])
    return normalize_tags(_str_list(names))


def normalize_color(value: object) -> str:
    """`#rrggbb` in lowercase, or "" for none or an invalid value."""
    text = str(value or "").strip().lower()
    if len(text) == 7 and text.startswith("#"):
        try:
            int(text[1:], 16)
        except ValueError:
            return ""
        return text
    return ""


def load_tag_colors() -> dict[str, str]:
    """Color per stored tag name, as written in `[tags] colors`."""
    data = _read_toml(tags_file())
    raw_colors = _section(data, "tags").get("colors")
    colors: dict[str, Any] = (
        cast("dict[str, Any]", raw_colors) if isinstance(raw_colors, dict) else {}
    )
    out: dict[str, str] = {}
    for name, value in colors.items():
        color = normalize_color(value)
        names = normalize_tags([name])
        if color and names:
            out[names[0]] = color
    return out


def save_tags(names: list[str], colors: dict[str, str] | None = None) -> Path:
    """Write the tag store (sorted, deduped case-insensitively).

    `colors` defaults to the colors already on record, so every existing
    caller keeps them; entries for names no longer stored are dropped.
    """
    entries = normalize_tags(names)
    known = colors if colors is not None else load_tag_colors()
    by_key = {str(name).strip().lower(): color for name, color in (known or {}).items()}
    palette: dict[str, str] = {}
    for name in entries:
        color = normalize_color(by_key.get(name.lower(), ""))
        if color:
            palette[name] = color
    table: dict[str, object] = {"names": entries}
    if palette:
        table["colors"] = palette
    path = tags_file()
    _keep_unparseable(path)
    write_atomic(path, _render_toml({"tags": table}))
    return path


#: Saved smart views: a named filter combination, not a live link.
_VIEW_ORIGINS = ("all", "steam", "local", "itch")
_VIEW_RUNTIMES = ("native", "wine", "umu", "proton", "unset")
_VIEW_NAME_MAX = 120


@dataclass
class SavedView:
    """A named filter combination applied from the Views popover."""

    name: str
    origin: str = "all"
    category: str = ""
    collection: str = ""
    tags: list[str] = field(default_factory=list[str])
    tag_match_any: bool = False
    issues: bool = False
    status: str = ""
    runtime: str = ""
    history: bool = False
    favorites: bool = False


def views_file() -> Path:
    return xdg.app_config_dir() / "views.toml"


def clean_saved_view(view: SavedView) -> SavedView:
    """Normalize one view; raises ValueError for an invalid name."""
    name = " ".join(str(view.name or "").split())
    if not name or len(name) > _VIEW_NAME_MAX or any(ch in name for ch in "\r\n\t"):
        raise ValueError("invalid view name")
    origin = str(view.origin or "all").strip().lower()
    status = str(view.status or "").strip().lower()
    runtime = str(view.runtime or "").strip().lower()
    raw_tags: object = view.tags
    tags = normalize_tags([raw_tags] if isinstance(raw_tags, str) else raw_tags)
    return SavedView(
        name=name,
        origin=origin if origin in _VIEW_ORIGINS else "all",
        category=str(view.category or "").strip(),
        collection=str(view.collection or "").strip(),
        tags=tags,
        tag_match_any=bool(view.tag_match_any),
        issues=bool(view.issues),
        status=status if status in GAME_STATUSES else "",
        runtime=runtime if runtime in _VIEW_RUNTIMES else "",
        history=bool(view.history),
        favorites=bool(view.favorites),
    )


def load_saved_views() -> list[SavedView]:
    """Saved views in file order (invalid entries are ignored)."""
    table = _section(_read_toml(views_file()), "views")
    out: list[SavedView] = []
    seen: set[str] = set()
    for raw_name, raw_data in table.items():
        if not isinstance(raw_data, dict):
            continue
        data = cast("dict[str, object]", raw_data)
        try:
            view = clean_saved_view(
                SavedView(
                    name=str(raw_name),
                    origin=str(data.get("origin", "all")),
                    category=str(data.get("category", "")),
                    collection=str(data.get("collection", "")),
                    tags=normalize_tags(data.get("tags", [])),
                    tag_match_any=_as_bool(data.get("tag_match_any", False), False),
                    issues=_as_bool(data.get("issues", False), False),
                    status=str(data.get("status", "")),
                    runtime=str(data.get("runtime", "")),
                    history=_as_bool(data.get("history", False), False),
                    favorites=_as_bool(data.get("favorites", False), False),
                )
            )
        except ValueError:
            continue
        key = view.name.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(view)
    return out


def save_saved_views(views: list[SavedView]) -> Path:
    """Write the view store; duplicate names keep the first entry."""
    table: dict[str, object] = {}
    seen: set[str] = set()
    for raw in views:
        view = clean_saved_view(raw)
        key = view.name.casefold()
        if key in seen:
            continue
        seen.add(key)
        table[view.name] = {
            "origin": view.origin,
            "category": view.category,
            "collection": view.collection,
            "tags": list(view.tags),
            "tag_match_any": view.tag_match_any,
            "issues": view.issues,
            "status": view.status,
            "runtime": view.runtime,
            "history": view.history,
            "favorites": view.favorites,
        }
    path = views_file()
    _keep_unparseable(path)
    write_atomic(path, _render_toml({"views": table}))
    return path


#: Imported source collections shown in Views; each stores a resolved
#: snapshot of configured game IDs, not a live link to the source.
@dataclass
class ImportedCollection:
    key: str
    name: str
    source: str
    source_ids: list[str] = field(default_factory=list[str])


def imported_collections_file() -> Path:
    return xdg.app_config_dir() / "collections.toml"


def clean_imported_collection(item: ImportedCollection) -> ImportedCollection:
    """Normalize one collection; raises ValueError for an empty key/name."""
    key = str(item.key or "").strip()
    name = str(item.name or "").strip()
    source = str(item.source or "").strip().lower()
    if not key or not name or source not in ("steam", "itch"):
        raise ValueError("invalid imported collection")
    source_ids = sorted(
        {str(source_id).strip() for source_id in item.source_ids if str(source_id).strip()}
    )
    return ImportedCollection(key=key, name=name, source=source, source_ids=source_ids)


def load_imported_collections() -> list[ImportedCollection]:
    """Imported collections in file order; invalid entries are ignored."""
    table = _section(_read_toml(imported_collections_file()), "collections")
    out: list[ImportedCollection] = []
    seen: set[str] = set()
    for raw_key, raw_data in table.items():
        if not isinstance(raw_data, dict):
            continue
        data = cast("dict[str, object]", raw_data)
        try:
            item = clean_imported_collection(
                ImportedCollection(
                    key=str(raw_key),
                    name=str(data.get("name", raw_key)),
                    source=str(data.get("source", "")),
                    source_ids=_str_list(data.get("source_ids", [])),
                )
            )
        except ValueError:
            continue
        if item.key in seen:
            continue
        seen.add(item.key)
        out.append(item)
    return out


def save_imported_collections(collections: list[ImportedCollection]) -> Path:
    """Write the imported collections store; duplicate keys keep the first."""
    table: dict[str, object] = {}
    seen: set[str] = set()
    for raw in collections:
        item = clean_imported_collection(raw)
        if item.key in seen:
            continue
        seen.add(item.key)
        table[item.key] = {
            "name": item.name,
            "source": item.source,
            "source_ids": list(item.source_ids),
        }
    path = imported_collections_file()
    _keep_unparseable(path)
    write_atomic(path, _render_toml({"collections": table}))
    return path


class ConfigVersionError(Exception):
    """Config file needs a newer TKArcade than this one."""

    def __init__(self, version: object) -> None:
        super().__init__(f"config version {version} is newer than supported 1")
        self.version = version


#: Config schema version, stamped on every save. Missing stamp means
#: pre-versioning (treated as current shape). Newer stamps never load
#: silently: callers fall back loudly instead of resetting user data.
CONFIG_VERSION = 1


def _build(data: dict[str, Any], cfg: GameConfig) -> GameConfig:
    _ensure_version(data)
    _collect_extra(data, cfg.extra)

    g = _section(data, "general")
    cfg.general.name = str(g.get("name", ""))
    cfg.general.custom_executable = str(g.get("custom_executable", ""))
    cfg.general.show_menu = _as_bool(g.get("show_menu", False), False)
    cfg.general.menu_timeout = max(0, _as_int(g.get("menu_timeout", 0), 0))
    cfg.general.custom_prefix = str(g.get("custom_prefix", ""))
    cfg.general.profile = str(g.get("profile", "")).strip()
    cfg.general.categories = normalize_categories(_str_list(g.get("categories", [])))
    cfg.general.launch_args = str(g.get("launch_args", ""))
    cfg.general.launch_cwd = str(g.get("launch_cwd", ""))
    cfg.general.installed_at = str(g.get("installed_at", "")).strip()
    cfg.general.edit_unlocked = normalize_edit_unlocked(g.get("edit_unlocked", ""))
    cfg.general.hidden = _as_bool(g.get("hidden", False), False)
    cfg.general.favorite = _as_bool(g.get("favorite", False), False)
    st = _section(data, "store")
    cfg.store.kind = str(st.get("kind", "")).strip().casefold()
    cfg.store.id = str(st.get("id", "")).strip()
    cfg.store.path = str(st.get("path", "")).strip()
    cfg.store.target = str(st.get("target", "")).strip()
    md = _section(data, "metadata")
    cfg.metadata.version = str(md.get("version", "")).strip()
    cfg.metadata.date = str(md.get("date", "")).strip()
    cfg.metadata.tag = str(md.get("tag", "")).strip()
    cfg.metadata.description = str(md.get("description", "")).strip()
    cfg.metadata.developer = str(md.get("developer", "")).strip()
    cfg.metadata.publisher = str(md.get("publisher", "")).strip()
    cfg.metadata.genre = normalize_genre(md.get("genre", ""))
    cfg.metadata.series = str(md.get("series", "")).strip()
    raw_ratings = md.get("age_ratings", [])
    if isinstance(raw_ratings, str):
        raw_ratings = [part.strip() for part in raw_ratings.split(",")]
    elif not isinstance(raw_ratings, (list, tuple)):
        raw_ratings = []
    ratings: list[str] = []
    for value in cast("list[object]", raw_ratings):
        rating = str(value).strip()
        if rating in AGE_RATINGS and rating not in ratings:
            ratings.append(rating)
    cfg.metadata.age_ratings = ratings
    region = str(md.get("region", "")).strip().lower()
    cfg.metadata.region = region if region in REGIONS else ""
    status = str(md.get("status", "")).strip().lower()
    cfg.metadata.status = status if status in GAME_STATUSES else ""
    cfg.metadata.locked = normalize_locked_fields(md.get("locked", ""))
    cfg.metadata.steam_appid = normalize_steam_appid(md.get("steam_appid", ""))
    cfg.metadata.vndb_id = normalize_vndb_id(md.get("vndb_id", ""))
    cfg.metadata.vndb_release = (
        normalize_vndb_release(md.get("vndb_release", "")) if cfg.metadata.vndb_id else ""
    )
    cfg.metadata.igdb_id = normalize_igdb_id(md.get("igdb_id", ""))
    cfg.metadata.tags = normalize_tags(md.get("tags", []))
    cfg.metadata.links = clean_links(md.get("links", []))
    raw_vars = _section(data, "env").get("vars", {})
    cfg.env.vars = (
        {str(k): str(v) for k, v in cast("dict[str, object]", raw_vars).items()}
        if isinstance(raw_vars, dict)
        else {}
    )
    p = _section(data, "pre_post")
    cfg.pre_post.pre_command = str(p.get("pre_command", ""))
    cfg.pre_post.pre_args = _str_list(p.get("pre_args", []))
    cfg.pre_post.post_command = str(p.get("post_command", ""))
    cfg.pre_post.post_args = _str_list(p.get("post_args", []))
    cfg.pre_post.timeout = max(1, min(3600, _as_int(p.get("timeout", 60), 60)))
    cfg.pre_post.run_in_shell = _as_bool(p.get("run_in_shell", False), False)
    gm = _section(data, "gamemode")
    cfg.gamemode.feral_gamemode = _as_bool(gm.get("feral_gamemode", False), False)
    cfg.gamemode.cachyos_game_performance = _as_bool(
        gm.get("cachyos_game_performance", False), False
    )
    gs = _section(data, "gamescope")
    cfg.gamescope.enable = _as_bool(gs.get("enable", False), False)
    cfg.gamescope.args = str(gs.get("args", ""))
    mh = _section(data, "mangohud")
    cfg.mangohud.enable = _as_bool(mh.get("enable", False), False)
    cfg.mangohud.args = str(mh.get("args", ""))
    cfg.mangohud.config_file = str(mh.get("config_file", ""))
    cfg.mangohud.fps_limit = max(0, _as_int(mh.get("fps_limit", 0), 0))
    cfg.ludusavi = _load_ludusavi(data.get("ludusavi", {}), cfg.extra)
    nl = _section(data, "nightlight")
    cfg.nightlight.disable_during_game = _as_bool(nl.get("disable_during_game", False), False)
    cfg.nightlight.provider = str(nl.get("provider", "auto"))
    dp = _section(data, "display")
    cfg.display.provider = str(dp.get("provider", "auto"))
    cfg.display.output = str(dp.get("output", ""))
    cfg.display.mode = str(dp.get("mode", ""))
    cfg.display.dip_seconds = min(15, max(3, _as_int(dp.get("dip_seconds", 8), 8)))
    nt = _section(data, "notifications")
    cfg.notifications.notify_on_launch = _as_bool(nt.get("notify_on_launch", True), True)
    cfg.notes.text = str(_section(data, "notes").get("text", ""))
    cfg.debug.proton_log = _as_bool(_section(data, "debug").get("proton_log", False), False)
    cfg.debug.winedebug = str(_section(data, "debug").get("winedebug", ""))
    cfg.session.inhibit_idle = _as_bool(_section(data, "session").get("inhibit_idle", False), False)
    cfg.network.block_internet = _as_bool(
        _section(data, "network").get("block_internet", False), False
    )
    rt = _section(data, "runtime")
    cfg.runtime.type = normalize_runtime(rt.get("type", ""))
    cfg.runtime.fresh_prefix = _as_bool(rt.get("fresh_prefix", False), False)
    cfg.runtime.winetricks_verbs = _str_list(rt.get("winetricks_verbs", []))
    cfg.runtime.prefix = str(rt.get("prefix", "")).strip()
    cfg.runtime.prefix_exact = _as_bool(rt.get("prefix_exact", False), False)
    cfg.runtime.prefix_name = str(rt.get("prefix_name", "")).strip()
    cfg.runtime.tool = str(rt.get("tool", "")).strip()
    cfg.runtime.steam_runtime = normalize_steam_runtime(rt.get("steam_runtime", ""))
    gfx = _section(data, "graphics")
    cfg.graphics.dxvk = _as_bool(gfx.get("dxvk", False), False)
    cfg.graphics.dxvk_version = str(gfx.get("dxvk_version", "")).strip()
    cfg.graphics.vkd3d = normalize_graphics_vkd3d(gfx.get("vkd3d", ""))
    cfg.graphics.vkd3d_version = str(gfx.get("vkd3d_version", "")).strip()
    cfg.audio.sink = str(_section(data, "audio").get("sink", ""))
    art = _section(data, "artwork")
    cfg.artwork.icon = str(art.get("icon", ""))
    cfg.artwork.cover = str(art.get("cover", ""))
    cfg.artwork.banner = str(art.get("banner", ""))
    cfg.artwork.background = str(art.get("background", ""))
    cfg.artwork.artwork_appid = str(art.get("artwork_appid", "")).strip()
    cfg.artwork.provider = normalize_artwork_provider(art.get("provider", ""))
    rt = _section(data, "rtupscale")
    cfg.rtupscale.enable = _as_bool(rt.get("enable", False), False)
    cfg.rtupscale.args = str(rt.get("args", ""))
    return cfg


def load_preferences() -> Preferences:
    """Load program preferences (all defaults when the file is missing)."""
    out = Preferences()
    data = _read_toml(xdg.preferences_file())
    ui = _section(data, "ui")
    out.show_preview = _as_bool(ui.get("show_preview", False), False)
    out.library_backdrop = _as_bool(ui.get("library_backdrop", False), False)
    out.background_preview = _as_bool(ui.get("background_preview", False), False)
    out.info_panel = _as_bool(ui.get("info_panel", False), False)
    out.backdrop_visibility = clean_backdrop_visibility(ui.get("backdrop_visibility", 30))
    out.backdrop_bold = _as_bool(ui.get("backdrop_bold", False), False)
    view = str(ui.get("library_view", "list") or "list")
    out.library_view = view if view in ("list", "cards") else "list"
    art = str(ui.get("list_art", "icon") or "icon")
    out.list_art = art if art in ("icon", "banner") else "icon"
    try:
        out.card_columns = max(2, min(6, int(ui.get("card_columns", 4))))
    except (TypeError, ValueError):
        out.card_columns = 4
    hidden_mode = str(ui.get("hidden_games_mode", "hide") or "hide").strip().lower()
    out.hidden_games_mode = hidden_mode if hidden_mode in ("hide", "separate", "only") else "hide"
    out.show_dependency_status = _as_bool(ui.get("show_dependency_status", False), False)
    out.trash_days = clamp_trash_days(ui.get("trash_days", 30))
    out.cache_budget_mb = clamp_cache_budget_mb(ui.get("cache_budget_mb", 0))
    out.tray_enable = _as_bool(ui.get("tray_enable", False), False)
    out.tray_icon = str(ui.get("tray_icon", "normal") or "normal")
    if out.tray_icon not in ("normal", "mono"):
        out.tray_icon = "normal"
    out.minimize_to_tray = _as_bool(ui.get("minimize_to_tray", False), False)
    out.close_to_tray = _as_bool(ui.get("close_to_tray", False), False)
    out.close_to_tray_on_game_start = _as_bool(ui.get("close_to_tray_on_game_start", False), False)
    out.sgdb_api_key = str(ui.get("sgdb_api_key", "") or "")
    out.igdb_client_id = str(ui.get("igdb_client_id", "") or "").strip()
    out.igdb_client_secret = str(ui.get("igdb_client_secret", "") or "").strip()
    artwork_source = str(ui.get("artwork_source", "steam") or "steam").strip()
    out.artwork_source = artwork_source if artwork_source in ARTWORK_PROVIDERS else "steam"
    out.artwork_format = normalize_artwork_format(ui.get("artwork_format", "auto"))
    out.artwork_quality = clean_artwork_quality(ui.get("artwork_quality", 85))
    out.hide_explicit_artwork = _as_bool(ui.get("hide_explicit_artwork", False), False)
    out.column_order = _clean_int_list(str(ui.get("column_order", "") or ""))
    out.hidden_columns = _clean_int_list(str(ui.get("hidden_columns", "") or ""))
    out.tag_filter = normalize_tags(ui.get("tag_filter", []))
    out.tag_match_any = _as_bool(ui.get("tag_match_any", False), False)
    out.sort_role = str(ui.get("sort_role", "gameName") or "gameName")
    out.sort_descending = _as_bool(ui.get("sort_descending", False), False)
    out.column_widths = _clean_width_map(str(ui.get("column_widths", "") or ""))
    try:
        out.column_layout_version = max(0, int(ui.get("column_layout_version", 0) or 0))
    except (TypeError, ValueError):
        out.column_layout_version = 0
    out.tray_quick_launch = _as_bool(ui.get("tray_quick_launch", True), True)
    out.tray_quick_count = _clamp_quick_count(ui.get("tray_quick_count", 5))
    lang = str(ui.get("language", "system") or "system").strip()
    out.language = (
        lang if lang == "system" or re.fullmatch(r"[A-Za-z]+(_[A-Za-z]+)?", lang) else "system"
    )
    out.main_window_size = _clean_window_size(ui.get("main_window_size", ""))
    out.main_window_maximized = _as_bool(ui.get("main_window_maximized", False), False)
    out.prefix_base = str(ui.get("prefix_base", "") or "").strip()
    out.wine_versions = clean_wine_versions(ui.get("wine_versions", ""))
    out.wine_default = str(ui.get("wine_default", "") or "").strip()
    # One-way migration: a pre-list wine_binary becomes the first entry. A
    # bare command (not a path) keeps its name, so resolution still works.
    legacy_wine = str(ui.get("wine_binary") or "").strip()
    if legacy_wine and not out.wine_versions:
        out.wine_versions = format_wine_versions([(wine_entry_name(legacy_wine), legacy_wine)])
    names = {name.casefold() for name, _ in parse_wine_versions(out.wine_versions)}
    if out.wine_default.casefold() not in names:
        out.wine_default = ""
    out.proton_default = str(ui.get("proton_default", "") or "").strip()
    out.web_browser = str(ui.get("web_browser", "") or "").strip()
    _load_graphics_prefs(ui, out)
    mode = str(ui.get("drawer_mode", "collapsible") or "collapsible").strip()
    out.drawer_mode = mode if mode in ("overlay", "collapsible") else "collapsible"
    out.drawer_collapsed = _as_bool(ui.get("drawer_collapsed", True), True)
    out.drawer_width = clamp_drawer_width(ui.get("drawer_width", 0))
    if not out.tray_enable:
        out.minimize_to_tray = False
        out.close_to_tray = False
        out.close_to_tray_on_game_start = False
    return out


def clean_download_mirror(value: object) -> str:
    """An https:// prefix for GitHub asset URLs; "" means download direct."""
    text = str(value or "").strip()
    return text if text.lower().startswith("https://") else ""


def clean_backdrop_visibility(value: object) -> int:
    """Backdrop visibility percent, clamped to 10-60 (default 30)."""
    try:
        return min(60, max(10, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 30


def _load_graphics_prefs(ui: dict[str, Any], out: Preferences) -> None:
    """Defaults, source picker and the one-way directory migration."""
    out.dxvk_default = str(ui.get("dxvk_default", "") or "").strip()
    out.vkd3d_default = str(ui.get("vkd3d_default", "") or "").strip()
    out.dxvk_source = clean_graphics_source("dxvk", ui.get("dxvk_source", ""))
    out.vkd3d_source = clean_graphics_source("vkd3d", ui.get("vkd3d_source", ""))
    out.download_mirror = clean_download_mirror(ui.get("download_mirror", ""))
    # The retired per-layer directory lists become external roots the
    # manager can list and remove.
    for kind, key in (("dxvk", "dxvk_dirs"), ("vkd3d", "vkd3d_dirs")):
        for path in str(ui.get(key, "") or "").split(os.pathsep):
            if path.strip():
                add_external_dir(kind, path.strip())


def parse_wine_versions(text: object) -> list[tuple[str, str]]:
    """``[ui] wine_versions`` -> (name, path) pairs; malformed ones dropped."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw in str(text or "").split(os.pathsep):
        raw = raw.strip()
        if "=" not in raw:
            continue
        name, path = (part.strip() for part in raw.split("=", 1))
        if not name or not path or "/" in name or "\\" in name or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        out.append((name, path))
    return out


def format_wine_versions(pairs: Iterable[tuple[str, str]]) -> str:
    """(name, path) pairs -> the stored ``[ui] wine_versions`` string."""
    return os.pathsep.join(f"{name}={path}" for name, path in pairs)


def clean_wine_versions(text: object) -> str:
    return format_wine_versions(parse_wine_versions(text))


def wine_entry_name(path: object, taken: Iterable[str] = ()) -> str:
    """A stable, unique label for a Wine binary.

    ``/opt/wine-cachyos/bin/wine`` -> ``wine-cachyos``; a bare command keeps
    its name. ``taken`` holds the labels already in use (case-insensitive).
    """
    parts = [part for part in Path(str(path or "")).expanduser().parts if part not in ("/", "")]
    if parts and parts[-1] in ("wine", "wine64"):
        parts.pop()
    if parts and parts[-1] in ("bin", "sbin"):
        parts.pop()
    base = parts[-1] if parts else "wine"
    if base in ("usr", "usr/local", "opt", "home"):
        base = "wine"
    base = re.sub(r"[^A-Za-z0-9._+-]+", "-", base).strip("-._") or "wine"
    lowered = {str(item).casefold() for item in taken}
    name = base
    index = 2
    while name.casefold() in lowered:
        name = f"{base}-{index}"
        index += 1
    return name


_DXVK_SOURCES = ("official", "sarek", "gplasync")
_VKD3D_SOURCES = ("official",)
_EXTERNAL_FILE = ".external.json"


def _source_allowed(kind: str) -> tuple[str, ...]:
    return _DXVK_SOURCES if kind == "dxvk" else _VKD3D_SOURCES


def clean_graphics_source(kind: str, text: object) -> str:
    """Preset id or ``custom:owner/repo``; anything else falls back to official."""
    allowed = _source_allowed(kind)
    value = str(text or "").strip()
    if value in allowed:
        return value
    if value.startswith("custom:"):
        repo = _clean_repo(value.split(":", 1)[1])
        return f"custom:{repo}" if repo else "official"
    return "official"


def graphics_source_value(kind: str, source: object, repo: object = "") -> str:
    """Stored value for the manager picker ("custom" plus a repo field)."""
    text = str(source or "").strip()
    if text == "custom":
        clean = _clean_repo(repo)
        return f"custom:{clean}" if clean else "official"
    return text if text in _source_allowed(kind) else "official"


def _external_file() -> Path:
    return xdg.runtimes_dir() / _EXTERNAL_FILE


def external_dirs(kind: str) -> list[str]:
    """Version roots registered for one graphics layer (missing file = none)."""
    if kind not in ("dxvk", "vkd3d"):
        return []
    try:
        data: Any = json.loads(_external_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    data_map = cast("dict[str, object]", data) if isinstance(data, dict) else None
    raw = data_map.get(kind) if data_map is not None else None
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in cast("list[object]", raw) if str(item).strip()]


def _write_external(data: dict[str, list[str]]) -> None:
    path = _external_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps(data, indent=2, sort_keys=True) + "\n")


def add_external_dir(kind: str, path: object) -> str:
    """Register one extra version root for a layer ("" = saved)."""
    if kind not in ("dxvk", "vkd3d"):
        return "Unknown Runtime Layer."
    text = str(path or "").strip()
    if not text or not Path(text).expanduser().is_dir():
        return "Not a Directory."
    data = {k: external_dirs(k) for k in ("dxvk", "vkd3d")}
    real = os.path.realpath(os.path.expanduser(text))
    if any(os.path.realpath(os.path.expanduser(item)) == real for item in data[kind]):
        return "Already in the List."
    data[kind].append(text)
    _write_external(data)
    return ""


def remove_external_dir(kind: str, path: object) -> str:
    """Drop one registered root (the files stay on disk; "" = saved)."""
    wanted = os.path.realpath(os.path.expanduser(str(path or "").strip()))
    data = {k: external_dirs(k) for k in ("dxvk", "vkd3d")}
    kept = [
        item for item in data.get(kind, []) if os.path.realpath(os.path.expanduser(item)) != wanted
    ]
    if len(kept) == len(data.get(kind, [])):
        return "Not in the List."
    data[kind] = kept
    _write_external(data)
    return ""


def _clean_repo(text: object) -> str:
    """Normalize a GitHub owner/repo, dropping anything else ("" = official)."""
    value = str(text or "").strip().strip("/")
    parts = value.split("/")
    if len(parts) != 2 or not all(re.fullmatch(r"[A-Za-z0-9._-]+", p) for p in parts):
        return ""
    return "/".join(parts)


def _clean_int_list(text: str) -> str:
    """Normalize a comma list to digits-only, preserving order ("" stays "")."""
    # isdecimal (not isdigit): int() only accepts decimal digits, so other
    # "digits" (superscripts, fractions) must be dropped, not crash int().
    return ",".join(p for p in (x.strip() for x in text.split(",")) if p.isdecimal())


#: The upper bound must match the table width the model writes (14
#: columns): a smaller one silently dropped every width for the library
#: columns past 'Source' on the next load.
def parse_width_map(text: object) -> dict[int, int]:
    """Parsed 'logical=px' pairs (logical 0-13, px 20-2000)."""
    out: dict[int, int] = {}
    for part in (x.strip() for x in str(text or "").split(",")):
        if "=" not in part:
            continue
        left, _, right = part.partition("=")
        if left.strip().isdecimal() and right.strip().isdecimal():
            logical, width = int(left.strip()), int(right.strip())
            if 0 <= logical <= 13 and 20 <= width <= 2000:
                out[logical] = width
    return out


def _clean_width_map(text: str) -> str:
    """Normalize 'logical=px' pairs (logical 0-13, px 20-2000)."""
    return ",".join(f"{logical}={width}" for logical, width in parse_width_map(text).items())


def _clamp_quick_count(value: object) -> int:
    """Clamp the tray quick-launch count into 1-10 (default 5)."""
    try:
        return min(10, max(1, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 5


def _clean_window_size(text: object) -> str:
    """Normalize 'WxH' (floored at 640x480); garbage becomes '' (default)."""
    m = re.fullmatch(r"\s*(\d+)\s*x\s*(\d+)\s*", str(text or ""))
    if not m:
        return ""
    return f"{max(640, int(m.group(1)))}x{max(480, int(m.group(2)))}"


def save_preferences(prefs: Preferences) -> Path:
    """Save program preferences (flat [ui] table)."""
    path = xdg.preferences_file()
    data = {
        "ui": {
            "show_preview": bool(prefs.show_preview),
            "library_backdrop": bool(prefs.library_backdrop),
            "background_preview": bool(prefs.background_preview),
            "info_panel": bool(prefs.info_panel),
            "backdrop_visibility": clean_backdrop_visibility(prefs.backdrop_visibility),
            "backdrop_bold": bool(prefs.backdrop_bold),
            "library_view": prefs.library_view
            if prefs.library_view in ("list", "cards")
            else "list",
            "list_art": prefs.list_art if prefs.list_art in ("icon", "banner") else "icon",
            "card_columns": max(2, min(6, int(prefs.card_columns))),
            "hidden_games_mode": prefs.hidden_games_mode
            if prefs.hidden_games_mode in ("hide", "separate", "only")
            else "hide",
            "show_dependency_status": bool(prefs.show_dependency_status),
            "trash_days": clamp_trash_days(prefs.trash_days),
            "cache_budget_mb": clamp_cache_budget_mb(prefs.cache_budget_mb),
            "tray_enable": bool(prefs.tray_enable),
            "tray_icon": prefs.tray_icon if prefs.tray_icon in ("normal", "mono") else "normal",
            "minimize_to_tray": bool(prefs.minimize_to_tray),
            "close_to_tray": bool(prefs.close_to_tray),
            "close_to_tray_on_game_start": bool(prefs.close_to_tray_on_game_start),
            "sgdb_api_key": prefs.sgdb_api_key,
            "igdb_client_id": prefs.igdb_client_id,
            "igdb_client_secret": prefs.igdb_client_secret,
            "artwork_source": prefs.artwork_source
            if prefs.artwork_source in ARTWORK_PROVIDERS
            else "steam",
            "artwork_format": normalize_artwork_format(prefs.artwork_format),
            "artwork_quality": clean_artwork_quality(prefs.artwork_quality),
            "hide_explicit_artwork": bool(prefs.hide_explicit_artwork),
            "column_order": _clean_int_list(prefs.column_order),
            "hidden_columns": _clean_int_list(prefs.hidden_columns),
            "column_widths": _clean_width_map(prefs.column_widths),
            "column_layout_version": max(0, int(prefs.column_layout_version or 0)),
            "tag_filter": list(prefs.tag_filter),
            "tag_match_any": bool(prefs.tag_match_any),
            "sort_role": prefs.sort_role,
            "sort_descending": bool(prefs.sort_descending),
            "tray_quick_launch": bool(prefs.tray_quick_launch),
            "tray_quick_count": _clamp_quick_count(prefs.tray_quick_count),
            "language": prefs.language,
            "main_window_size": _clean_window_size(prefs.main_window_size),
            "main_window_maximized": bool(prefs.main_window_maximized),
            "prefix_base": str(prefs.prefix_base or "").strip(),
            "wine_versions": clean_wine_versions(prefs.wine_versions),
            "wine_default": str(prefs.wine_default or "").strip(),
            "proton_default": str(prefs.proton_default or "").strip(),
            "dxvk_default": str(prefs.dxvk_default or "").strip(),
            "vkd3d_default": str(prefs.vkd3d_default or "").strip(),
            "dxvk_source": clean_graphics_source("dxvk", prefs.dxvk_source),
            "vkd3d_source": clean_graphics_source("vkd3d", prefs.vkd3d_source),
            "download_mirror": clean_download_mirror(prefs.download_mirror),
            "web_browser": str(prefs.web_browser or "").strip(),
            "drawer_mode": (
                prefs.drawer_mode
                if prefs.drawer_mode in ("overlay", "collapsible")
                else "collapsible"
            ),
            "drawer_collapsed": bool(prefs.drawer_collapsed),
            "drawer_width": clamp_drawer_width(prefs.drawer_width),
        }
    }
    _keep_unparseable(path)
    write_atomic(path, _render_toml(data))
    return path


def load(appid: str) -> GameConfig:
    """Load a game's complete config snapshot.

    Games without a file fall back to the global defaults template (with
    the appid set), so unconfigured games still launch.
    """
    cfg = GameConfig()
    cfg.general.appid = appid
    data = _read_toml(game_file(appid))
    if not data:
        return _build(_template_only(copy.deepcopy(defaults_dict())), cfg)
    return _build(data, cfg)


def load_effective(appid: str) -> GameConfig:
    """Load the config that should launch (per-game profiles are gone)."""
    try:
        return load(appid)
    except ConfigVersionError as e:
        log.error("game config needs a newer app (%s); launching built-in defaults", e)
        cfg = GameConfig()
        cfg.general.appid = appid
        return cfg


def _load_ludusavi(raw: object, extra: dict[str, dict[str, object]]) -> LudusaviConfig:
    """Load ludusavi section (current keys only; unknown kept in extra[])."""
    out = LudusaviConfig()
    if not isinstance(raw, dict):
        return out
    raw = cast("dict[str, Any]", raw)
    out.enable = _as_bool(raw.get("enable", False), False)
    out.restore = _as_bool(raw.get("restore", True), True)
    out.backup = _as_bool(raw.get("backup", True), True)
    out.use_gui = _as_bool(raw.get("use_gui", True), True)
    out.name_override = str(raw.get("name_override", ""))

    rest: dict[str, object] = {
        str(k): v for k, v in raw.items() if k not in _section_known_keys("ludusavi")
    }
    if rest:
        extra.setdefault("ludusavi", {}).update(rest)
    return out


def _statx_birth(path: Path) -> float | None:
    """Birth time via statx (ctypes); None when unavailable."""
    import ctypes

    class _Stamp(ctypes.Structure):
        _fields_ = [
            ("tv_sec", ctypes.c_int64),
            ("tv_nsec", ctypes.c_uint32),
            ("_pad", ctypes.c_int32),
        ]

    class _Statx(ctypes.Structure):
        _fields_ = [
            ("stx_mask", ctypes.c_uint32),
            ("stx_blksize", ctypes.c_uint32),
            ("stx_attributes", ctypes.c_uint64),
            ("stx_nlink", ctypes.c_uint32),
            ("stx_uid", ctypes.c_uint32),
            ("stx_gid", ctypes.c_uint32),
            ("stx_mode", ctypes.c_uint16),
            ("_spare0", ctypes.c_uint16 * 1),
            ("stx_ino", ctypes.c_uint64),
            ("stx_size", ctypes.c_uint64),
            ("stx_blocks", ctypes.c_uint64),
            ("stx_attributes_mask", ctypes.c_uint64),
            ("stx_atime", _Stamp),
            ("stx_btime", _Stamp),
            ("stx_ctime", _Stamp),
            ("stx_mtime", _Stamp),
            ("stx_rdev_major", ctypes.c_uint32),
            ("stx_rdev_minor", ctypes.c_uint32),
            ("stx_dev_major", ctypes.c_uint32),
            ("stx_dev_minor", ctypes.c_uint32),
            ("stx_mnt_id", ctypes.c_uint64),
            ("stx_dio_mem_align", ctypes.c_uint32),
            ("stx_dio_offset_align", ctypes.c_uint32),
            ("_spare3", ctypes.c_uint64 * 12),
        ]

    try:
        statx = ctypes.CDLL(None).statx
    except (OSError, AttributeError):
        return None
    statx.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_uint,
        ctypes.POINTER(_Statx),
    ]
    statx.restype = ctypes.c_int
    buf = _Statx()
    # AT_FDCWD, AT_STATX_SYNC_AS_STAT, STATX_BTIME.
    if statx(-100, os.fsencode(path), 0, 0x800, ctypes.byref(buf)) != 0:
        return None
    if not buf.stx_mask & 0x800:
        return None
    return buf.stx_btime.tv_sec + buf.stx_btime.tv_nsec / 1e9


def installed_stamp(path: Path) -> str:
    """Config file birth time (ISO local), mtime when unavailable."""
    try:
        ts = getattr(os.stat(path), "st_birthtime", None)
    except OSError:
        return ""
    if not ts:
        ts = _statx_birth(path)
    if not ts:
        try:
            ts = os.stat(path).st_mtime
        except OSError:
            return ""
    return datetime.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


@contextlib.contextmanager  # pyright: ignore[reportDeprecated]
def _game_lock(appid: str) -> Iterator[None]:
    """Serialize load-mutate-save for one game across threads and processes."""
    lock_dir = xdg.app_state_dir() / "locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_path = lock_dir / f"{xdg.safe_stem(appid)}.lock"
    with lock_path.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def update(appid: str, mutate: Callable[[GameConfig], bool]) -> bool:
    """Re-read, mutate and save one config for background writers.

    A worker that loaded a config before a network call would otherwise
    rewrite its stale snapshot over whatever the GUI saved meanwhile.
    The mutation runs on a fresh read under a per-game lock, so two
    writers (GUI threads, the editor subprocess, the launcher) cannot
    interleave load and save and lose the first change.
    """
    with _game_lock(appid):
        cfg = load(appid)
        if not mutate(cfg):
            return False
        save(cfg)
        return True


def save(cfg: GameConfig) -> Path:
    """Save a game's complete config snapshot."""
    if not str(cfg.general.appid or "").strip():
        raise ValueError("game config has no game ID")
    path = game_file(cfg.general.appid)
    data = to_toml_dict(cfg)
    general = data.setdefault("general", {})
    general["gameid"] = cfg.general.appid
    if not general.get("installed_at"):
        # Birth time before the atomic replace swaps the inode away.
        now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        general["installed_at"] = installed_stamp(path) or now
    _keep_unparseable(path)
    write_atomic(path, _render_toml(data))
    return path


def diff_vs_defaults(cfg: GameConfig) -> str:
    """Unified diff of a game config against global defaults (no appid)."""
    import difflib

    base = to_toml_dict(load_defaults())
    full = to_toml_dict(cfg)
    for section in (base, full):
        general = section.get("general", {})
        # Identity and selection memory, not settings: never diff noise.
        general.pop("gameid", None)
        general.pop("name", None)
        general.pop("active_profile", None)
        general.pop("profile", None)
        general.pop("installed_at", None)
        general.pop("hidden", None)
        general.pop("favorite", None)
        # Store identity belongs to one game and is never a default.
        section.pop("store", None)
    return "\n".join(
        difflib.unified_diff(
            _render_toml(base).splitlines(),
            _render_toml(full).splitlines(),
            "defaults",
            "this game",
            lineterm="",
        )
    )


def list_appids() -> list[str]:
    d = xdg.games_dir()
    if not d.exists():
        return []
    return [p.stem for p in sorted(d.glob("*.toml"))]


def _exe_path(value: str) -> Path | None:
    text = str(value or "").strip()
    if text.startswith('"'):
        end = text.find('"', 1)
        text = text[1:end] if end > 0 else text[1:]
    text = text.strip()
    if not text:
        return None
    try:
        return Path(text).expanduser().resolve()
    except OSError:
        return None


def local_id_for_executable(exe: str) -> str:
    """The ``local-*`` ID whose executable is `exe` ('' when none/ambiguous)."""
    target = _exe_path(exe)
    if target is None:
        return ""
    hits: list[str] = []
    for appid in list_appids():
        if not appid.startswith("local-"):
            continue
        try:
            cfg = load(appid)
        except ConfigVersionError:
            continue
        if _exe_path(cfg.general.custom_executable) == target:
            hits.append(appid)
    return hits[0] if len(hits) == 1 else ""


def tksteamlaunch_base() -> Path:
    """Config dir of the predecessor project (import source, never written)."""
    return xdg.config_home() / "tksteamlaunch"


def import_tksteamlaunch() -> tuple[list[str], list[str]]:
    """Copy games, defaults and preferences from TKSteamLaunch.

    Only missing files are copied, never overwritten. Returns
    (imported, skipped) paths relative to the config dir.
    Raises ValueError when there is nothing to import.
    """
    src = tksteamlaunch_base()
    wanted: list[Path] = []
    for name in ("defaults.toml", "preferences.toml"):
        cand = src / name
        if cand.is_file():
            wanted.append(cand)
    games = src / "games"
    if games.is_dir():
        wanted += [p for p in sorted(games.glob("*.toml")) if p.is_file()]
    if not wanted:
        raise ValueError("no TKSteamLaunch configs found")
    imported: list[str] = []
    skipped: list[str] = []
    for path in wanted:
        rel = path.relative_to(src)
        dest = xdg.app_config_dir() / rel
        if dest.exists():
            skipped.append(str(rel))
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())
        imported.append(str(rel))
    return imported, skipped


#: Longest slug kept in a local AppID: long names should not produce
#: unreadable file names.
SLUG_MAX = 60

#: Characters NFKD leaves alone but that still need an ASCII spelling.
_TRANSLIT = str.maketrans(
    {
        "ß": "ss",
        "æ": "ae",
        "Æ": "AE",
        "œ": "oe",
        "Œ": "OE",
        "ø": "o",
        "Ø": "O",
        "ł": "l",
        "Ł": "L",
        "đ": "d",
        "Đ": "D",
        "ð": "d",
        "Ð": "D",
        "þ": "th",
        "Þ": "Th",
        "ı": "i",
    }
)

#: Typographic apostrophes are elided like the ASCII one.
_APOSTROPHES = re.compile(r"['\u2018\u2019]")
_NON_SLUG = re.compile(r"[^a-z0-9]+")


def local_slug(name: str) -> str:
    """ASCII slug for a local game name ("" when nothing usable is left).

    Runs of non-alphanumerics collapse into one dash, so the old
    ``local-bad-hero---episode-1`` / ``local-hero_s-...`` shapes are gone.
    Apostrophes are elided rather than turned into a separator.
    """
    text = str(name or "").translate(_TRANSLIT)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = _NON_SLUG.sub("-", _APOSTROPHES.sub("", text.lower())).strip("-")
    if len(text) > SLUG_MAX:
        cut = text[:SLUG_MAX]
        head = cut.rsplit("-", 1)[0]
        text = head if len(head) >= SLUG_MAX // 3 else cut.strip("-")
    return text


def local_name_hash(name: str) -> str:
    """Stable short hash: the ID seed for names with no ASCII letters."""
    norm = unicodedata.normalize("NFC", str(name or "")).strip().casefold()
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:8]


def local_id_base(name: str) -> str:
    """`local-<slug>` for a game name, before the uniqueness suffix."""
    return f"local-{local_slug(name) or local_name_hash(name)}"


def new_local_id(name: str) -> str:
    """Fresh `local-<slug>` ID for a manually added game (unique, safe)."""
    return _new_unique_id(local_id_base(name))


def new_itch_id(slug: str) -> str:
    """Fresh `itch-<slug>` ID for an itch.io game (unique, safe)."""
    body = local_slug(slug) or local_name_hash(slug)
    return _new_unique_id(f"itch-{body}")


def _new_unique_id(base: str) -> str:
    """`base`, or its first free numeric suffix."""
    taken = set(list_appids())
    cand, i = base, 2
    while cand in taken or game_file(cand).exists():
        cand = f"{base}-{i}"
        i += 1
    return cand


def _pin_prefix(appid: str, new: str, cfg: GameConfig) -> None:
    """Keep a game's prefix when its local AppID changes.

    The prefix path is ``<base>/<origin>/<stem>`` and the stem rarely
    depends on the AppID (the game name wins); when it does, the directory
    moves to the new path instead of leaving the saves behind.
    """
    if cfg.runtime.prefix_exact:
        return  # another launcher owns this WINEPREFIX
    prefs = load_preferences()
    target = prefix_target(appid, cfg, prefs)
    if target is None or not target.managed:
        return
    old_path = target.container
    new_path = prefix_dir(
        new, cfg.runtime.prefix, prefs.prefix_base, cfg.runtime.prefix_name, cfg.general.name
    )
    if old_path == new_path:
        return
    if not (old_path / "drive_c").is_dir() or new_path.exists():
        return  # nothing to preserve, or the target is already there
    try:
        new_path.parent.mkdir(parents=True, exist_ok=True)
        old_path.rename(new_path)
    except OSError as e:
        log.warning("migrate: cannot move prefix %s -> %s (%s)", old_path, new_path, e)


def _move_path(src: Path, dest: Path) -> None:
    """Rename src to dest when src exists and dest does not."""
    try:
        if not src.exists() or dest.exists():
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dest)
    except OSError as e:
        log.warning("migrate: cannot move %s -> %s (%s)", src, dest, e)


def _move_storage(appid: str, new: str, cfg: GameConfig) -> None:
    """Move every file keyed by an old game ID to the new one."""
    from . import artwork, config_history, winetricks

    if not appid.isdigit():
        # Steam's prefix is Steam's own compatdata dir, not `prefix_base`.
        _pin_prefix(appid, new, cfg)
    cfg.general.appid = new
    save(cfg)
    game_file(appid).unlink(missing_ok=True)
    _move_path(artwork.manual_dir(appid), artwork.manual_dir(new))
    for kind in artwork.ART_KINDS:
        for src, dest in zip(
            artwork.cache_variants(appid, kind),
            artwork.cache_variants(new, kind),
            strict=True,
        ):
            _move_path(src, dest)
    _move_path(artwork.manifest_path(appid), artwork.manifest_path(new))
    for suffix in (".avif", ".webp", ".png", ".ico"):
        _move_path(artwork.exe_icon_path(appid, suffix), artwork.exe_icon_path(new, suffix))
    _move_path(winetricks.state_path(appid), winetricks.state_path(new))
    _move_path(xdg.game_log_file(appid), xdg.game_log_file(new))
    _move_path(config_history.history_path(appid), config_history.history_path(new))


#: Canonical local AppID body: lowercase words joined by single dashes.
_CLEAN_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def clean_game_id(appid: str, prefix: str) -> bool:
    """True when the body after `prefix` has the canonical slug shape."""
    return _CLEAN_ID.fullmatch(str(appid or "").removeprefix(prefix)) is not None


def rename_game_id(old: str, new: str, cfg: GameConfig | None = None) -> str:
    """Rename a local or itch.io game's ID, moving everything keyed by it.

    Returns "" on success, or an error message. ``cfg`` lets a caller pass
    the already-mapped config (the automatic rename on a name change);
    otherwise the config is read from disk. Steam IDs are derived and
    never renamed here.
    """
    from . import history, running
    from . import steam as steammod

    old = str(old or "").strip()
    new = str(new or "").strip()
    if not old or old.isdigit() or old.startswith("steam-"):
        return "Only Local and itch.io Games Can Change Their ID."
    prefix = "itch-" if steammod.is_itch_id(old) else "local-"
    if not new.startswith(prefix) or not clean_game_id(new, prefix):
        label = "itch" if prefix == "itch-" else "local"
        article = "an" if label == "itch" else "a"
        return f"Use {article} {label}-<slug> ID (Lowercase Words and Dashes)."
    if new == old:
        return "That Is the Same ID."
    if game_file(new).exists():
        return "That ID Is Already Taken."
    record = running.read(old)
    if record and running.is_alive(record):
        return "Close the Game Before Changing Its ID."
    if cfg is None:
        try:
            cfg = load(old)
        except Exception:
            return "Game Not Found."
    _move_storage(old, new, cfg)
    try:
        history.rename_appid(xdg.log_file(), old, new)
    except Exception as e:
        log.warning("rename_game_id: history rewrite for %s failed (%s)", old, e)
    return ""


def export_configs(
    dest: str | Path, include_artwork: bool = False, appids: list[str] | None = None
) -> Path:
    """Pack games/defaults/preferences/categories/tags/views TOML files for migration.

    With ``include_artwork``, every selected game's cached and manual
    artwork (and its provider manifest) goes under ``cache/``. ``appids``
    limits the game configs and art to that selection; the global stores
    still travel so the selection can be imported.
    """
    import tarfile

    selected = None if appids is None else {str(appid) for appid in appids}
    if selected is not None and not selected:
        raise ValueError("no games selected")
    dest = Path(dest)
    if dest.suffixes[-2:] != [".tar", ".gz"]:
        dest = dest.with_suffix(".tar.gz") if dest.suffix != ".gz" else dest
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as raw:
        os.fchmod(raw.fileno(), 0o600)
        with tarfile.open(fileobj=raw, mode="w:gz") as tar:
            _add_configs(tar, selected)
            if include_artwork:
                _add_artwork(tar, selected)
    return dest


def _add_configs(tar: tarfile.TarFile, selected: set[str] | None = None) -> None:
    """Add defaults, preferences, category/tag/view stores and games."""
    for path, arcname in (
        (xdg.defaults_file(), "defaults.toml"),
        (xdg.preferences_file(), "preferences.toml"),
        (categories_file(), "categories.toml"),
        (tags_file(), "tags.toml"),
        (views_file(), "views.toml"),
        (imported_collections_file(), "collections.toml"),
    ):
        if path.exists():
            tar.add(path, arcname=arcname)
    games = xdg.games_dir()
    if games.exists():
        for path in sorted(games.glob("*.toml")):
            if selected is None or path.stem in selected:
                tar.add(path, arcname=f"games/{path.name}")


def _add_artwork(tar: tarfile.TarFile, selected: set[str] | None = None) -> None:
    """Add the selected (or every) configured game's art under cache/."""
    from . import artwork as artmod

    cache_root = xdg.app_cache_dir()
    for appid in list_appids():
        if selected is not None and appid not in selected:
            continue
        for path in artmod.cache_files(appid):
            try:
                rel = path.relative_to(cache_root)
            except ValueError:
                continue
            tar.add(path, arcname=f"cache/{rel.as_posix()}")


def _cache_member_name(name: str) -> str:
    """Safe cache path inside an import tarball, or "" when refused.

    Only ``cache/grids/<file>`` and ``cache/artwork/<game>/<file>`` are
    accepted: no absolute path, no ``..`` and no extra directory level.
    """
    parts = name.split("/")
    if not parts or parts[0] != "cache":
        return ""
    if any(part in ("", ".", "..") for part in parts):
        return ""
    if len(parts) == 3 and parts[1] == "grids":
        return "/".join(parts[1:])
    if len(parts) == 4 and parts[1] == "artwork":
        return "/".join(parts[1:])
    return ""


#: Caps for an import tarball: accepted members, per-member and total bytes.
#: 20 MB per member matches the artwork size the app itself stores.
_IMPORT_MAX_MEMBERS = 20_000
_IMPORT_MAX_MEMBER_BYTES = 20 * 1024 * 1024
_IMPORT_MAX_TOTAL_BYTES = 1024 * 1024 * 1024


def _check_import_members(members: list[tarfile.TarInfo]) -> None:
    """Refuse an import archive past the size caps or with colliding stems.

    A games/ stem that `safe_stem` would rewrite (``a b`` -> ``a_b``)
    would load through a different game's file, so it is refused here
    instead of landing on disk under a name nothing can address.
    """
    if len(members) > _IMPORT_MAX_MEMBERS:
        raise ValueError("archive has too many files")
    total = 0
    seen: set[str] = set()
    for member in members:
        if member.size > _IMPORT_MAX_MEMBER_BYTES:
            raise ValueError(f"archive member too large: {member.name}")
        total += max(member.size, 0)
        if total > _IMPORT_MAX_TOTAL_BYTES:
            raise ValueError("archive expands past the size cap")
        if member.name in seen:
            raise ValueError(f"duplicate archive member: {member.name}")
        seen.add(member.name)
        if (
            member.name.startswith("games/")
            and xdg.safe_stem(Path(member.name).stem) != Path(member.name).stem
        ):
            raise ValueError(f"unsafe game config name: {member.name}")


#: Global stores an export always carries; an import keeps a local copy.
_IMPORT_GLOBAL_FILES = (
    "defaults.toml",
    "preferences.toml",
    "categories.toml",
    "tags.toml",
    "views.toml",
    "collections.toml",
)


def _import_config_member(member: tarfile.TarInfo) -> bool:
    """Whether a tar member is one of the config files an import restores."""
    if not member.isfile():
        return False
    name = member.name
    if name in _IMPORT_GLOBAL_FILES:
        return True
    return name.startswith("games/") and name.endswith(".toml") and "/" not in name[len("games/") :]


def _keep_global_stores(members: Iterable[tarfile.TarInfo], base: Path) -> None:
    """Back up the local global stores an import is about to replace."""
    for member in members:
        if not member.isfile() or member.name not in _IMPORT_GLOBAL_FILES:
            continue
        target = base / member.name
        if target.exists():
            backup = target.with_name(target.name + ".bak")
            shutil.copyfile(target, backup)
            try:
                os.chmod(backup, target.stat().st_mode & 0o777)
            except OSError:
                pass


def _require_import_backup() -> None:
    """Refuse the import when its safety backup cannot be written."""
    try:
        _backup_before_import()
    except Exception as e:
        raise ValueError(f"could not write the pre-import backup: {e}") from e


def _extract_import_archive(tar: tarfile.TarFile, base: Path) -> list[str]:
    members: list[tarfile.TarInfo] = []
    cache_members: list[tarfile.TarInfo] = []
    # Iterate instead of getmembers(): a header bomb is refused while
    # scanning, before its member list can grow without bound.
    for member in tar:
        name = member.name
        cached = _cache_member_name(name)
        if cached:
            if member.isfile():
                member.name = cached
                cache_members.append(member)
        elif _import_config_member(member):
            members.append(member)
        if len(members) + len(cache_members) > _IMPORT_MAX_MEMBERS:
            raise ValueError("archive has too many files")
    if not members:
        raise ValueError("archive contains no TKArcade configs")
    _check_import_members(members + cache_members)
    _require_import_backup()
    _keep_global_stores(members, base)
    tar.extractall(path=base, members=members, filter="data")
    if cache_members:
        cache_root = xdg.app_cache_dir()
        cache_root.mkdir(parents=True, exist_ok=True)
        tar.extractall(path=cache_root, members=cache_members, filter="data")
    return sorted(Path(m.name).stem for m in members if m.name.startswith("games/"))


def import_configs(src: str | Path) -> list[str]:
    """Restore an export tarball. Only known TOML files accepted.

    Returns imported appids. Raises ValueError on invalid archives.
    """
    import tarfile

    src = Path(src)
    if not src.is_file():
        raise ValueError(f"not found: {src}")
    base = xdg.app_config_dir()
    # Archive open/stream errors read as invalid archives; write errors
    # during extraction keep their OSError type.
    try:
        tar = tarfile.open(src, "r:gz")  # noqa: SIM115
    except (tarfile.TarError, EOFError, OSError) as e:
        raise ValueError(f"invalid archive: {e}") from e
    try:
        with tar:
            return _extract_import_archive(tar, base)
    except (tarfile.TarError, EOFError) as e:
        raise ValueError(f"invalid archive: {e}") from e


def games_with_hooks(appids: Iterable[str]) -> list[str]:
    """Imported games whose config runs a pre/post launch command.

    An export tarball is a config backup a user may receive from someone
    else; naming the hooked games on import keeps the first Play from
    silently running a foreign shell command.
    """
    hooked: list[str] = []
    for appid in appids:
        try:
            cfg = load(appid)
        except Exception:
            continue
        if cfg.pre_post.pre_command.strip() or cfg.pre_post.post_command.strip():
            hooked.append(appid)
    return hooked
