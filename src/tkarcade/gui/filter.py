# pyright: strict
"""Library filter proxy: source/text/tag filtering over GameListModel.

Split from model.py; GameListModel stays there and this proxy reads
its roles through the source model.
"""

from __future__ import annotations

import logging
import re
import weakref
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import (
    Property,
    QAbstractItemModel,
    QAbstractTableModel,
    QByteArray,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QSortFilterProxyModel,
    Qt,
    Signal,
    Slot,
)

from .. import config as cfgmod
from .. import steam as steammod
from . import collection_service
from .model import GameListModel

if TYPE_CHECKING:
    from collections.abc import Callable

log = logging.getLogger("tkarcade.kirigami")

_TOKEN_RE = re.compile(r'(\w+):(?:"([^"]*)"|(\S+))|(\S+)')
_PLAYED_RE = re.compile(r"^(>=|<=|>|<|=)?(\d+(?:\.\d+)?)([smh]?)$")
_FAVORITE_TRUE = {"yes", "true", "1", "on"}
_FAVORITE_FALSE = {"no", "false", "0", "off"}
_QUERY_ORIGINS = ("steam", "local", "itch")
_QUERY_RUNTIMES = ("native", "wine", "umu", "proton", "unset")
_OPERATOR_LISTS = {
    "tag": "tags",
    "tags": "tags",
    "category": "categories",
    "cat": "categories",
    "status": "statuses",
    "origin": "origins",
    "runtime": "runtimes",
    "tier": "tiers",
}
_VALUE_CHECKS: dict[str, Callable[[str], bool]] = {
    "status": lambda value: value in cfgmod.GAME_STATUSES,
    "origin": lambda value: value in _QUERY_ORIGINS,
    "runtime": lambda value: value in _QUERY_RUNTIMES,
}


@dataclass(frozen=True)
class Query:
    """Parsed quick-filter text: operators plus the remaining text."""

    text: str = ""
    tags: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    statuses: tuple[str, ...] = ()
    origins: tuple[str, ...] = ()
    runtimes: tuple[str, ...] = ()
    tiers: tuple[str, ...] = ()
    favorite: bool | None = None
    played: tuple[str, int] | None = None


@dataclass
class _QueryParts:
    tags: list[str] = field(default_factory=list[str])
    categories: list[str] = field(default_factory=list[str])
    statuses: list[str] = field(default_factory=list[str])
    origins: list[str] = field(default_factory=list[str])
    runtimes: list[str] = field(default_factory=list[str])
    tiers: list[str] = field(default_factory=list[str])
    favorite: bool | None = None
    played: tuple[str, int] | None = None


def _played_seconds(value: str) -> tuple[str, int] | None:
    match = _PLAYED_RE.match(value)
    if match is None:
        return None
    units = {"h": 3600, "m": 60, "s": 1}
    seconds = int(float(match.group(2)) * units[match.group(3) or "h"])
    return (match.group(1) or ">=", seconds)


def _take_operator(key: str, low: str, parts: _QueryParts) -> bool:
    attr = _OPERATOR_LISTS.get(key)
    if attr is not None:
        check = _VALUE_CHECKS.get(key)
        if check is not None and not check(low):
            return False
        cast("list[str]", getattr(parts, attr)).append(low)
        return True
    if key == "favorite":
        if low in _FAVORITE_TRUE:
            parts.favorite = True
            return True
        if low in _FAVORITE_FALSE:
            parts.favorite = False
            return True
        return False
    if key == "played":
        played = _played_seconds(low)
        if played is None:
            return False
        parts.played = played
        return True
    return False


def parse_query(text: str) -> Query:
    """Split quick-filter text into operators and free text.

    `key:value` tokens with a known key and a valid value become
    criteria; everything else stays free text matched against name and
    AppID like the plain filter always did.
    """
    words: list[str] = []
    parts = _QueryParts()
    for match in _TOKEN_RE.finditer(text or ""):
        key = (match.group(1) or "").lower()
        raw_value = match.group(2) if match.group(2) is not None else match.group(3) or ""
        value = str(raw_value).strip().lower()
        if key and value and _take_operator(key, value, parts):
            continue
        words.append(match.group(0))
    return Query(
        text=" ".join(words).lower(),
        tags=tuple(parts.tags),
        categories=tuple(parts.categories),
        statuses=tuple(parts.statuses),
        origins=tuple(parts.origins),
        runtimes=tuple(parts.runtimes),
        tiers=tuple(parts.tiers),
        favorite=parts.favorite,
        played=parts.played,
    )


def _runtime_matches(label: str, wanted: str) -> bool:
    if wanted == "native":
        return (
            label == "Native"
            or label == "SLR"
            or label.startswith("SLR ")
            or label.startswith("Steam Runtime")
        )
    if wanted == "unset":
        return label in ("", "Not Set")
    names = {"wine": "Wine", "umu": "UMU", "proton": "Steam Proton"}
    return label == names.get(wanted, "")


def _compare(value: int, op: str, target: int) -> bool:
    if op == ">":
        return value > target
    if op == ">=":
        return value >= target
    if op == "<":
        return value < target
    if op == "<=":
        return value <= target
    return value == target


def _matches_identity(query: Query, appid: str, get: Callable[[int], object]) -> bool:
    name = str(get(GameListModel.NameRole) or "").lower()
    if query.text and query.text not in name and query.text not in str(appid).lower():
        return False
    if query.favorite is not None and bool(get(GameListModel.FavoriteRole)) != query.favorite:
        return False
    if query.tags:
        raw: object = get(GameListModel.TagsRole) or []
        values = (
            cast("list[object]", raw) if isinstance(raw, (list, tuple)) else str(raw).split(",")
        )
        have = {str(tag).strip().lower() for tag in values if str(tag).strip()}
        if not set(query.tags) <= have:
            return False
    if query.categories:
        cats = str(get(GameListModel.CategoryRole) or "")
        have_cats = {c.strip().lower() for c in cats.split(",")}
        if not set(query.categories) <= have_cats:
            return False
    return True


def _matches_attributes(query: Query, appid: str, get: Callable[[int], object]) -> bool:
    if query.statuses:
        status = str(get(GameListModel.StatusRole) or "").strip().lower()
        if status not in query.statuses:
            return False
    if query.origins and steammod.origin(str(appid)) not in query.origins:
        return False
    if query.runtimes:
        label = str(get(GameListModel.RuntimeRole) or "").strip()
        if not all(_runtime_matches(label, wanted) for wanted in query.runtimes):
            return False
    if query.tiers:
        tier = str(get(GameListModel.TierRole) or "").strip().lower()
        if tier not in query.tiers:
            return False
    return True


def _matches_played(query: Query, get: Callable[[int], object]) -> bool:
    if query.played is None:
        return True
    op, seconds = query.played
    raw_secs: object = get(GameListModel.PlayedSecsRole) or 0
    try:
        have_secs = int(cast("int | float | str", raw_secs))
    except (TypeError, ValueError):
        have_secs = 0
    if have_secs < 0:
        have_secs = 0
    return _compare(have_secs, op, seconds)


def query_matches(query: Query, appid: str, get: Callable[[int], object]) -> bool:
    """True when one row satisfies the parsed quick-filter query."""
    return (
        _matches_identity(query, appid, get)
        and _matches_attributes(query, appid, get)
        and _matches_played(query, get)
    )


class GameFilterModel(QSortFilterProxyModel):
    """Source + text filter over a GameListModel (drawer + search drive it).

    Also a real table model for QtQuick TableView: fixed logical columns
    [#, name, appid, played, tier, source] with order/visibility owned
    here (persisted to the same prefs keys). Custom roles stay
    row-based (column-independent), so delegates keep working.
    """

    sourceChanged = Signal()
    textChanged = Signal()
    issuesChanged = Signal()
    tagsChanged = Signal()
    tagMatchChanged = Signal()
    statusChanged = Signal()
    runtimeChanged = Signal()
    historyChanged = Signal()
    favoritesChanged = Signal()
    collectionChanged = Signal()
    activeViewChanged = Signal()
    filteredCountChanged = Signal()
    sortChanged = Signal()

    TABLE_COLUMNS = (
        "#",
        "gameName",
        "gameId",
        "gamePlayed",
        "gameTier",
        "gameOrigin",
        "gameLastPlayed",
        "gamePlatform",
        "gameRuntime",
        "gameWine",
        "gameInstallDir",
        "gameReleaseDate",
        "gameInstalledAt",
        "gameTags",
    )
    COLUMN_TITLES = {
        "#": "#",
        "gameName": "Game",
        "gameId": "Game ID",
        "gamePlayed": "Played",
        "gameTier": "ProtonDB",
        "gameOrigin": "Origin",
        "gameLastPlayed": "Last Played",
        "gamePlatform": "Platform",
        "gameRuntime": "Runtime",
        "gameWine": "Wine",
        "gameInstallDir": "Install Dir",
        "gameReleaseDate": "Release Date",
        "gameInstalledAt": "Installed",
        "gameTags": "Tags",
    }

    #: Default view order: Release Date, Origin, Platform, Played, Last
    #: Played and Installed show after the game name; the rest hide.
    _DEFAULT_ORDER = (0, 1, 11, 5, 7, 3, 6, 12, 8, 9, 13, 4, 2, 10)
    _DEFAULT_HIDDEN = frozenset({2, 4, 8, 9, 10, 13})

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._source = "all"
        self._category = ""
        self._text = ""
        self._query = parse_query("")
        self._issues = False
        self._status = ""
        self._runtime = ""
        self._history = False
        self._favorites = False
        self._collection_key = ""
        self._collection_games = self._load_collection_membership()
        self._active_view = ""
        self._tags: list[str] = []
        prefs = cfgmod.load_preferences()
        self._tags = cfgmod.normalize_tags(prefs.tag_filter)
        self._tag_match_any = bool(prefs.tag_match_any)
        self._source_ref: weakref.ReferenceType[GameListModel] | None = None
        self._source_mode = "hide"
        self._order, self._hidden = self._load_columns()
        self._widths = self._load_widths()
        saved_role = str(getattr(prefs, "sort_role", "gameName") or "gameName")
        self._sort_role = saved_role if saved_role in GameListModel.ROLE_NAMES else "gameName"
        self._sort_role_id = GameListModel.NameRole
        self._sort_descending = bool(getattr(prefs, "sort_descending", False))
        # QML cannot track rowCount(): a property with a notify signal lets
        # the empty state and the footer react to a filter change.
        for signal in (self.rowsInserted, self.rowsRemoved, self.modelReset, self.layoutChanged):
            signal.connect(self._emit_filtered_count)
        self._view_model = GameViewRowsModel(self)
        for signal in (self.rowsInserted, self.rowsRemoved, self.modelReset, self.layoutChanged):
            signal.connect(self._view_model.rebuild)
        self.dataChanged.connect(self._view_model.forward_data_changed)

    viewModel = Property(QObject, lambda self: self._view_model, constant=True)

    def _emit_filtered_count(self, *_args: object) -> None:
        self.filteredCountChanged.emit()

    def _game_source(self) -> GameListModel | None:
        """Live source model without Shiboken's leaking sourceModel() wrapper."""
        return self._source_ref() if self._source_ref is not None else None

    def hidden_mode(self) -> str:
        return self._source_mode

    @Slot()
    def _on_source_hidden_mode_changed(self) -> None:
        source = self._game_source()
        if source is not None:
            self._source_mode = str(source.hiddenGamesMode)

    def _filtered_count(self) -> int:
        return self.rowCount()

    @staticmethod
    def _load_columns() -> tuple[list[int], set[int]]:
        """Column order + hidden set from prefs (garbage means defaults).

        A layout one version back gains the new columns and keeps the
        user's order and widths; an older or invalid layout resets once
        to the current defaults.
        """
        prefs = cfgmod.load_preferences()
        total = len(GameFilterModel.TABLE_COLUMNS)
        try:
            version = int(prefs.column_layout_version or 0)
        except (TypeError, ValueError):
            version = 0
        try:
            order: list[int] = [int(x) for x in prefs.column_order.split(",")]
        except Exception:
            order = []
        try:
            hidden: set[int] = {int(x) for x in prefs.hidden_columns.split(",")}
        except Exception:
            hidden = set()
        if version >= cfgmod.COLUMN_LAYOUT_VERSION and sorted(order) == list(range(total)):
            return order, {h for h in hidden if 1 <= h < total}
        if version == cfgmod.COLUMN_LAYOUT_VERSION - 1 and sorted(order) == list(range(total - 1)):
            # One-time insert: the new column lands before ProtonDB, at
            # the position defaults use, hidden. Fitted widths survive
            # (keyed by logical).
            order.insert(order.index(4), total - 1)
            hidden = {h for h in hidden if 1 <= h < total - 1}
            hidden.add(total - 1)
        else:
            order = list(GameFilterModel._DEFAULT_ORDER)
            hidden = set(GameFilterModel._DEFAULT_HIDDEN)
        prefs.column_order = ",".join(map(str, order))
        prefs.hidden_columns = ",".join(map(str, sorted(hidden)))
        prefs.column_layout_version = cfgmod.COLUMN_LAYOUT_VERSION
        try:
            cfgmod.save_preferences(prefs)
        except OSError as e:
            log.debug("save column layout failed: %s", e)
        return order, hidden

    def _view_columns(self) -> list[int]:
        """Logical columns in view order (hidden stay mapped, QML widths them 0)."""
        return list(self._order)

    @staticmethod
    def _load_widths() -> dict[int, int]:
        """Fitted column widths from prefs (garbage means no overrides)."""
        try:
            raw = cfgmod.load_preferences().column_widths
        except Exception:
            return {}
        return cfgmod.parse_width_map(raw)

    def _save_columns(self) -> None:
        try:
            prefs = cfgmod.load_preferences()
        except Exception as e:
            log.debug("save columns: could not load preferences: %s", e)
            return
        prefs.column_order = ",".join(map(str, self._order))
        prefs.hidden_columns = ",".join(map(str, sorted(self._hidden)))
        prefs.column_widths = ",".join(f"{k}={v}" for k, v in sorted(self._widths.items()))
        prefs.column_layout_version = cfgmod.COLUMN_LAYOUT_VERSION
        try:
            cfgmod.save_preferences(prefs)
        except OSError as e:
            log.debug("save columns failed: %s", e)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex | None = None) -> int:
        if parent is not None and parent.isValid():
            return 0
        return len(self.TABLE_COLUMNS)

    @Slot(int, result=int)
    def columnLogical(self, section: int) -> int:
        """Logical column at a view position (-1 when out of range)."""
        order = self._view_columns()
        return order[section] if 0 <= section < len(order) else -1

    @Slot(result=str)
    def columnOrderJson(self) -> str:
        """View column order as JSON (QML parses to a fresh JS array).

        A Property(list) would arrive as QVariantList, which lays out
        at zero width on Qt 6.11 — never feed Repeaters from Python.
        """
        import json

        return json.dumps(list(self._order))

    @Slot(result=str)
    def columnWidthsJson(self) -> str:
        """Fitted widths as JSON ({logical: px}); empty object by default.

        Fresh JS object per call (same QVariantList rule as the order).
        """
        import json

        return json.dumps({str(k): v for k, v in sorted(self._widths.items())})

    @Slot(int, result=int)
    def columnWidth(self, logical: int) -> int:
        """Fitted width for a logical column (0 means default sizing)."""
        try:
            return int(self._widths.get(int(logical), 0))
        except (TypeError, ValueError):
            return 0

    @Slot(int, int)
    def setColumnWidth(self, logical: int, width: int) -> None:
        """Store a width without saving (drag preview; save on release)."""
        try:
            logical, width = int(logical), int(width)
        except (TypeError, ValueError):
            return
        if not 1 <= logical <= 13 or not 20 <= width <= 2000:
            return
        if self._widths.get(logical) != width:
            self._widths[logical] = width
            self.widthsChanged.emit()

    @Slot()
    def saveColumnWidths(self) -> None:
        """Persist the current widths (drag release)."""
        self._save_columns()

    #: Fresh/reset default: fit every column, capped so one monster
    #: cell cannot eat the table.
    DEFAULT_FIT_MAX = 300

    def _measure_column(self, logical: int) -> int:
        """Content width (rows + title/glyph/icon), unclamped, 0 on error."""
        try:
            from PySide6.QtGui import QFontMetrics, QGuiApplication

            metrics = QFontMetrics(QGuiApplication.font())
        except Exception:
            return 0
        order = self._view_columns()
        try:
            section = order.index(int(logical))
        except ValueError:
            return 0
        widest = 0
        rows = self.rowCount()
        for row in range(rows):
            text = self.data(self.index(row, section))
            if text:
                widest = max(widest, metrics.horizontalAdvance(str(text)))
        title = self.COLUMN_TITLES.get(self.TABLE_COLUMNS[logical], "")
        if title:
            # Title plus the sort glyph room: a fitted sort column must
            # never print under its own triangle.
            glyph = metrics.horizontalAdvance("▲")
            widest = max(widest, metrics.horizontalAdvance(title) + glyph + 8)
        if logical == 1:
            # Game cells lead with a 32px icon plus row margins.
            widest += 48
        return widest + 24

    @Slot(int, result=int)
    def autofitColumn(self, logical: int) -> int:
        """Fit a column to its contents (header + every row), persist it.

        Measures the exact DisplayRole strings the delegates show, so no
        delegate instantiation (the view virtualizes rows). Returns the
        stored width.
        """
        try:
            logical = int(logical)
        except (TypeError, ValueError):
            return 0
        if not 0 <= logical <= 13:
            return 0
        measured = self._measure_column(logical)
        if not measured:
            return self.columnWidth(logical)
        width = min(1200, max(40, measured))
        self._widths[logical] = width
        self._save_columns()
        self.widthsChanged.emit()
        return width

    @Slot()
    def fitDefaults(self) -> None:
        """Fit visible content columns capped: fresh starts and resets."""
        for logical in range(1, 14):
            measured = self._measure_column(logical)
            if measured:
                self._widths[logical] = min(max(40, measured), self.DEFAULT_FIT_MAX)
        self._save_columns()
        self.widthsChanged.emit()

    def data(
        self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ):
        # Presentation permutation only: view column c shows logical
        # _order[c]; rows/filters/sorts stay base-mapped, so no
        # index/map overrides exist (hand-made indexes segfault).
        if not index.isValid():
            return None
        order = self._view_columns()
        if not (0 <= index.row() < self.rowCount() and 0 <= index.column() < len(order)):
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            logical = order[index.column()]
            if logical == 0:
                return str(index.row() + 1)
            model = self._game_source()
            sidx = super().mapToSource(index)
            if model is None or not sidx.isValid():
                return None
            roles = {
                1: GameListModel.NameRole,
                2: GameListModel.IdRole,
                3: GameListModel.PlayedRole,
                4: GameListModel.TierRole,
                5: GameListModel.OriginRole,
                6: GameListModel.LastPlayedRole,
                7: GameListModel.PlatformRole,
                8: GameListModel.RuntimeRole,
                9: GameListModel.WineRole,
                10: GameListModel.InstallDirRole,
                11: GameListModel.ReleaseDateRole,
                12: GameListModel.InstalledAtRole,
                13: GameListModel.TagsRole,
            }
            if logical == 13:
                # Tags display in their stored order, like the Details
                # row; the delegate joins the same role for its text.
                tags = cast("list[object]", model.data(sidx, GameListModel.TagsRole) or [])
                return ", ".join(str(tag) for tag in tags)
            return str(model.data(sidx, roles[logical]) or "")
        return super().data(index, role)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = 0):
        if orientation == Qt.Orientation.Horizontal and role in (
            Qt.ItemDataRole.DisplayRole,
            0,
        ):
            order = self._view_columns()
            if 0 <= section < len(order):
                return self.COLUMN_TITLES[self.TABLE_COLUMNS[order[section]]]
        return None

    # Name collides with Qt's moveColumn virtual on purpose: QML calls
    # this slot with (logical, direction), never the Qt 5-arg form.
    @Slot(int, int)
    def moveColumn(self, logical: int, direction: int) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        """Swap a logical column with its neighbour (-1 left, +1 right)."""
        order = list(self._order)
        if logical not in order:
            return
        pos, swap = order.index(logical), order.index(logical) + int(direction)
        if not 0 <= swap < len(order):
            return
        order[pos], order[swap] = order[swap], order[pos]
        self._order = order
        self._save_columns()
        self.layoutChanged.emit()
        self.columnsChanged.emit()

    @Slot()
    def resetColumns(self) -> None:
        """Default order and visibility, columns fitted capped."""
        self._order = list(self._DEFAULT_ORDER)
        self._hidden = set(self._DEFAULT_HIDDEN)
        self._widths = {}
        self._save_columns()
        self.layoutChanged.emit()
        self.columnsChanged.emit()
        self.fitDefaults()

    def _get_source(self) -> str:
        return self._source

    def _clear_active_view(self) -> None:
        if self._active_view:
            self._active_view = ""
            self.activeViewChanged.emit()

    def _set_source(self, key: str) -> None:
        key = key if key in ("all", "steam", "local", "itch") else "all"
        if key != self._source:
            self._source = key
            self._clear_active_view()
            self.invalidate()
            self.sourceChanged.emit()

    sourceKey = Property(str, _get_source, _set_source, notify=sourceChanged)
    filteredCount = Property(int, _filtered_count, notify=filteredCountChanged)

    def _get_category(self) -> str:
        return self._category

    def _set_category(self, key: str) -> None:
        key = str(key or "")
        if key != self._category:
            self._category = key
            self._clear_active_view()
            self.invalidate()
            self.sourceChanged.emit()

    categoryKey = Property(str, _get_category, _set_category, notify=sourceChanged)

    def _get_text(self) -> str:
        return self._text

    def _set_text(self, query: str) -> None:
        query = query or ""
        if query != self._text:
            self._text = query
            self._query = parse_query(query)
            self._clear_active_view()
            self.invalidate()
            self.textChanged.emit()

    textQuery = Property(str, _get_text, _set_text, notify=textChanged)

    def _get_issues(self) -> bool:
        return self._issues

    def _set_issues(self, value: bool) -> None:
        value = bool(value)
        if value != self._issues:
            self._issues = value
            self._clear_active_view()
            self.invalidate()
            self.issuesChanged.emit()

    issuesOnly = Property(bool, _get_issues, _set_issues, notify=issuesChanged)

    def _get_tags(self) -> list[str]:
        return list(self._tags)

    def _set_tags(self, keys: list[str] | str) -> None:
        if isinstance(keys, str):
            keys = [keys]
        tags = cfgmod.normalize_tags(list(keys or []))
        if tags != self._tags:
            self._tags = tags
            self._clear_active_view()
            self.invalidate()
            self.tagsChanged.emit()
            self._save_tag_state()

    tagKeys = Property(list, _get_tags, _set_tags, notify=tagsChanged)

    def _get_tag_match_any(self) -> bool:
        return self._tag_match_any

    def _set_tag_match_any(self, value: bool) -> None:
        value = bool(value)
        if value != self._tag_match_any:
            self._tag_match_any = value
            self._clear_active_view()
            self.invalidate()
            self.tagMatchChanged.emit()
            self._save_tag_state()

    tagMatchAny = Property(bool, _get_tag_match_any, _set_tag_match_any, notify=tagMatchChanged)

    def _get_status(self) -> str:
        return self._status

    def _set_status(self, value: str) -> None:
        value = str(value or "").strip().lower()
        value = value if value in cfgmod.GAME_STATUSES else ""
        if value != self._status:
            self._status = value
            self._clear_active_view()
            self.invalidate()
            self.statusChanged.emit()

    statusKey = Property(str, _get_status, _set_status, notify=statusChanged)

    def _get_runtime(self) -> str:
        return self._runtime

    def _set_runtime(self, value: str) -> None:
        value = str(value or "").strip().lower()
        value = value if value in ("native", "wine", "umu", "proton", "unset") else ""
        if value != self._runtime:
            self._runtime = value
            self._clear_active_view()
            self.invalidate()
            self.runtimeChanged.emit()

    runtimeKey = Property(str, _get_runtime, _set_runtime, notify=runtimeChanged)

    def _get_history(self) -> bool:
        return self._history

    def _set_history(self, value: bool) -> None:
        value = bool(value)
        if value != self._history:
            self._history = value
            self._clear_active_view()
            self.invalidate()
            self.historyChanged.emit()

    historyOnly = Property(bool, _get_history, _set_history, notify=historyChanged)

    def _get_favorites(self) -> bool:
        return self._favorites

    def _set_favorites(self, value: bool) -> None:
        value = bool(value)
        if value != self._favorites:
            self._favorites = value
            self._clear_active_view()
            self.invalidate()
            self.favoritesChanged.emit()

    favoritesOnly = Property(bool, _get_favorites, _set_favorites, notify=favoritesChanged)

    @staticmethod
    def _load_collection_membership() -> dict[str, set[str]]:
        try:
            return collection_service.resolved_membership()
        except Exception:
            return {}

    def _get_collection(self) -> str:
        return self._collection_key

    def _set_collection(self, value: str) -> None:
        key = str(value or "").strip()
        if key and key not in self._collection_games:
            key = ""
        if key != self._collection_key:
            self._collection_key = key
            self._clear_active_view()
            self.invalidate()
            self.collectionChanged.emit()

    collectionKey = Property(str, _get_collection, _set_collection, notify=collectionChanged)

    def _get_active_view(self) -> str:
        return self._active_view

    def _set_active_view(self, value: str) -> None:
        value = str(value or "").strip()
        if value != self._active_view:
            self._active_view = value
            self.activeViewChanged.emit()

    activeView = Property(str, _get_active_view, _set_active_view, notify=activeViewChanged)

    def _save_tag_state(self) -> None:
        """Persist the selection and the match mode with the other prefs."""
        try:
            prefs = cfgmod.load_preferences()
            prefs.tag_filter = list(self._tags)
            prefs.tag_match_any = self._tag_match_any
            cfgmod.save_preferences(prefs)
        except OSError as e:
            log.debug("save tag state failed: %s", e)

    def setSourceModel(self, model: QAbstractItemModel | None) -> None:
        old = self._game_source()
        if old is not None:
            for signal, slot in (
                (old.refreshed, self._prune_tag_selection),
                (old.hiddenGamesChanged, self._on_source_hidden_mode_changed),
            ):
                try:
                    signal.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
        super().setSourceModel(cast("QAbstractItemModel", model))
        if model is not None:
            source = cast("GameListModel", model)
            self._source_ref = weakref.ref(source)
            self._source_mode = str(source.hiddenGamesMode)
            source.refreshed.connect(self._prune_tag_selection)
            source.hiddenGamesChanged.connect(self._on_source_hidden_mode_changed)
        else:
            self._source_ref = None
            self._source_mode = "hide"
        self.sortBy(self._sort_role, self._sort_descending)
        self._view_model.rebuild()

    @Slot()
    def _prune_tag_selection(self) -> None:
        """Drop selected names that left the store on a refresh."""
        self._collection_games = self._load_collection_membership()
        if self._collection_key and self._collection_key not in self._collection_games:
            self._collection_key = ""
            self._clear_active_view()
            self.invalidate()
            self.collectionChanged.emit()
        model = self._game_source()
        if model is None or not self._tags:
            return
        known = {str(tag).lower() for tag in model.allTags()}
        kept = [tag for tag in self._tags if tag.lower() in known]
        if kept != self._tags:
            self._tags = kept
            self.invalidate()
            self.tagsChanged.emit()
            self._save_tag_state()

    columnsChanged = Signal()
    widthsChanged = Signal()

    _FLAG_COLUMNS = {
        "showAppId": 2,
        "showPlayed": 3,
        "showTier": 4,
        "showOrigin": 5,
        "showLastPlayed": 6,
        "showPlatform": 7,
        "showRuntime": 8,
        "showWine": 9,
        "showInstallDir": 10,
        "showReleaseDate": 11,
        "showInstalled": 12,
        "showTags": 13,
    }

    def _get_flag(self, name: str) -> bool:
        return self._FLAG_COLUMNS[name] not in self._hidden

    def _set_flag(self, name: str, value: bool) -> None:
        logical = self._FLAG_COLUMNS[name]
        value = bool(value)
        if (logical in self._hidden) == (not value):
            return
        if value:
            self._hidden.discard(logical)
        else:
            self._hidden.add(logical)
        self._save_columns()
        self.layoutChanged.emit()
        self.columnsChanged.emit()

    def _get_showAppId(self) -> bool:
        return self._get_flag("showAppId")

    def _set_showAppId(self, value: bool) -> None:
        self._set_flag("showAppId", value)

    def _get_showPlayed(self) -> bool:
        return self._get_flag("showPlayed")

    def _set_showPlayed(self, value: bool) -> None:
        self._set_flag("showPlayed", value)

    def _get_showTier(self) -> bool:
        return self._get_flag("showTier")

    def _set_showTier(self, value: bool) -> None:
        self._set_flag("showTier", value)

    def _get_showOrigin(self) -> bool:
        return self._get_flag("showOrigin")

    def _set_showOrigin(self, value: bool) -> None:
        self._set_flag("showOrigin", value)

    def _get_showLastPlayed(self) -> bool:
        return self._get_flag("showLastPlayed")

    def _set_showLastPlayed(self, value: bool) -> None:
        self._set_flag("showLastPlayed", value)

    def _get_showPlatform(self) -> bool:
        return self._get_flag("showPlatform")

    def _set_showPlatform(self, value: bool) -> None:
        self._set_flag("showPlatform", value)

    def _get_showRuntime(self) -> bool:
        return self._get_flag("showRuntime")

    def _set_showRuntime(self, value: bool) -> None:
        self._set_flag("showRuntime", value)

    def _get_showWine(self) -> bool:
        return self._get_flag("showWine")

    def _set_showWine(self, value: bool) -> None:
        self._set_flag("showWine", value)

    def _get_showInstallDir(self) -> bool:
        return self._get_flag("showInstallDir")

    def _set_showInstallDir(self, value: bool) -> None:
        self._set_flag("showInstallDir", value)

    def _get_showReleaseDate(self) -> bool:
        return self._get_flag("showReleaseDate")

    def _set_showReleaseDate(self, value: bool) -> None:
        self._set_flag("showReleaseDate", value)

    def _get_showInstalled(self) -> bool:
        return self._get_flag("showInstalled")

    def _set_showInstalled(self, value: bool) -> None:
        self._set_flag("showInstalled", value)

    def _get_showTags(self) -> bool:
        return self._get_flag("showTags")

    def _set_showTags(self, value: bool) -> None:
        self._set_flag("showTags", value)

    showAppId = Property(bool, _get_showAppId, _set_showAppId, notify=columnsChanged)
    showPlayed = Property(bool, _get_showPlayed, _set_showPlayed, notify=columnsChanged)
    showTier = Property(bool, _get_showTier, _set_showTier, notify=columnsChanged)
    showOrigin = Property(bool, _get_showOrigin, _set_showOrigin, notify=columnsChanged)
    showLastPlayed = Property(bool, _get_showLastPlayed, _set_showLastPlayed, notify=columnsChanged)
    showPlatform = Property(bool, _get_showPlatform, _set_showPlatform, notify=columnsChanged)
    showRuntime = Property(bool, _get_showRuntime, _set_showRuntime, notify=columnsChanged)
    showWine = Property(bool, _get_showWine, _set_showWine, notify=columnsChanged)
    showInstallDir = Property(bool, _get_showInstallDir, _set_showInstallDir, notify=columnsChanged)
    showReleaseDate = Property(
        bool, _get_showReleaseDate, _set_showReleaseDate, notify=columnsChanged
    )
    showInstalled = Property(bool, _get_showInstalled, _set_showInstalled, notify=columnsChanged)
    showTags = Property(bool, _get_showTags, _set_showTags, notify=columnsChanged)

    @Slot(int, result="QVariantMap")
    def rowData(self, row: int) -> dict[str, object]:
        """Display roles for one proxy row (QML table delegates)."""
        model = self._game_source()
        if model is None or not 0 <= row < self.rowCount():
            return {}
        try:
            source_row = self.mapToSource(self.index(row, 0)).row()
        except Exception:
            return {}
        try:
            return dict(model.rowData(source_row))
        except Exception:
            return {}

    @Slot(int, result="QModelIndex")
    def proxyIndex(self, row: int):
        """Index for a proxy row (QML-callable; index() defaults misfire)."""
        if 0 <= row < self.rowCount():
            return self.index(row, 0)
        return QModelIndex()

    @Slot(str, result=int)
    def indexOf(self, appid: str) -> int:
        """Proxy row for an AppID (-1 when filtered out). Drives selection."""
        model = self._game_source()
        if model is None:
            return -1
        row = model.rowForId(appid)
        if row < 0:
            return -1
        mapped = self.mapFromSource(model.index(row, 0))
        return mapped.row() if mapped.isValid() else -1

    @Slot(int, result=str)
    def idAt(self, row: int) -> str:
        """AppID at a proxy row ('' out of range). Keeps highlight on keys."""
        if 0 <= row < self.rowCount():
            return str(self.data(self.index(row, 0), GameListModel.IdRole) or "")
        return ""

    @Slot(str, bool)
    def sortBy(self, roleName: str, descending: bool) -> None:
        """Sort by a role name (header clicks); numeric-aware."""
        role = roleName if roleName in GameListModel.ROLE_NAMES else "gameName"
        changed = role != self._sort_role or bool(descending) != self._sort_descending
        model = self._game_source()
        ids = (
            {bytes(v.data()).decode(): k for k, v in model.roleNames().items()}
            if model is not None
            else {}
        )
        self._sort_role = role
        self._sort_role_id = ids.get(role, GameListModel.NameRole)
        self._sort_descending = bool(descending)
        self.sort(
            0,
            Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder,
        )
        # sort() with the same column/order is a no-op when only the custom
        # role changes; invalidate so the new role actually reorders rows.
        self.invalidate()
        if changed:
            self._clear_active_view()
        prefs = cfgmod.load_preferences()
        prefs.sort_role = self._sort_role
        prefs.sort_descending = self._sort_descending
        cfgmod.save_preferences(prefs)
        self.sortChanged.emit()

    def _get_sort_role(self) -> str:
        return self._sort_role

    def _get_sort_descending(self) -> bool:
        return self._sort_descending

    # QSortFilterProxyModel already owns a numeric `sortRole`; keep our
    # names out of its way for QML.
    librarySortRole = Property(str, _get_sort_role, notify=sortChanged)
    librarySortDescending = Property(bool, _get_sort_descending, notify=sortChanged)

    def lessThan(
        self, left: QModelIndex | QPersistentModelIndex, right: QModelIndex | QPersistentModelIndex
    ) -> bool:
        model = self._game_source()
        if model is None:
            return False
        role = self._sort_role_id
        left_value = model.data(left, role)
        right_value = model.data(right, role)
        if role == GameListModel.TagsRole:
            # Sort by the visible list, not by the repr of a Python list.
            left_tags = cast("list[object]", left_value) if isinstance(left_value, list) else []
            right_tags = cast("list[object]", right_value) if isinstance(right_value, list) else []
            lang = ", ".join(str(tag) for tag in left_tags)
            rang = ", ".join(str(tag) for tag in right_tags)
        else:
            lang = str(left_value or "")
            rang = str(right_value or "")
        try:
            return float(lang) < float(rang)
        except (TypeError, ValueError):
            return lang.lower() < rang.lower()

    def filterAcceptsRow(
        self, source_row: int, source_parent: QModelIndex | QPersistentModelIndex
    ) -> bool:
        model = self._game_source()
        if model is None:
            return False
        index = model.index(source_row, 0, source_parent)
        appid = str(model.data(index, GameListModel.IdRole) or "")
        return (
            self._accepts_source(appid)
            and self._accepts_text(model, index, appid)
            and self._accepts_issues(model, appid)
            and self._accepts_category(model, index)
            and self._accepts_tags(model, index)
            and self._accepts_status(model, index)
            and self._accepts_runtime(model, index)
            and self._accepts_history(model, index)
            and self._accepts_favorites(model, index)
            and self._accepts_collection(appid)
        )

    def _accepts_source(self, appid: str) -> bool:
        if self._source == "all":
            return True
        return steammod.origin(str(appid)) == self._source

    def _accepts_text(self, model: GameListModel, index: QModelIndex, appid: str) -> bool:
        if not self._text:
            return True
        return query_matches(self._query, str(appid), lambda role: model.data(index, role))

    def _accepts_issues(self, model: GameListModel, appid: str) -> bool:
        if not self._issues:
            return True
        try:
            return bool(model.cached_issue_report(str(appid)))
        except Exception:
            return False

    def _accepts_favorites(self, model: GameListModel, index: QModelIndex) -> bool:
        if not self._favorites:
            return True
        return bool(model.data(index, GameListModel.FavoriteRole))

    def _accepts_category(self, model: GameListModel, index: QModelIndex) -> bool:
        if not self._category:
            return True
        cats = str(model.data(index, GameListModel.CategoryRole) or "")
        return self._category.lower() in [c.strip().lower() for c in cats.split(",")]

    def _accepts_tags(self, model: GameListModel, index: QModelIndex) -> bool:
        """All selected tags (AND) or any of them (OR) must be on the game."""
        if not self._tags:
            return True
        raw: object = model.data(index, GameListModel.TagsRole) or []
        values = (
            cast("list[object]", raw) if isinstance(raw, (list, tuple)) else str(raw).split(",")
        )
        have = {str(tag).strip().lower() for tag in values if str(tag).strip()}
        wanted = {tag.strip().lower() for tag in self._tags if tag.strip()}
        if self._tag_match_any:
            return bool(wanted & have)
        return wanted <= have

    def _accepts_status(self, model: GameListModel, index: QModelIndex) -> bool:
        if not self._status:
            return True
        status = str(model.data(index, GameListModel.StatusRole) or "").strip().lower()
        return status == self._status

    def _accepts_runtime(self, model: GameListModel, index: QModelIndex) -> bool:
        if not self._runtime:
            return True
        label = str(model.data(index, GameListModel.RuntimeRole) or "").strip()
        return _runtime_matches(label, self._runtime)

    def _accepts_collection(self, appid: str) -> bool:
        if not self._collection_key:
            return True
        return str(appid) in self._collection_games.get(self._collection_key, set())

    def _accepts_history(self, model: GameListModel, index: QModelIndex) -> bool:
        if not self._history:
            return True
        raw: object = model.data(index, GameListModel.LastSecsRole)
        try:
            return int(cast("int | float", raw)) >= 0
        except (TypeError, ValueError):
            return False

    @Slot(result="QVariantMap")
    def tagCountsForFilter(self) -> dict[str, int]:
        """Per-tag counts as the current filters would show after checking it.

        Source, text, issues and category narrow every count. In AND mode
        a row counts for its tags only when it carries every selected tag;
        in Match Any mode checking a tag can only add rows, so the tag
        selection itself does not narrow the counts. Keys are lowercase so
        the caller matches whatever casing the store shows.
        """
        model = self._game_source()
        if model is None:
            return {}
        counts: dict[str, int] = {}
        wanted = {tag.strip().lower() for tag in self._tags if tag.strip()}
        for row in range(model.rowCount()):
            index = model.index(row, 0)
            appid = str(model.data(index, GameListModel.IdRole) or "")
            if not (
                self._accepts_source(appid)
                and self._accepts_text(model, index, appid)
                and self._accepts_issues(model, appid)
                and self._accepts_category(model, index)
                and self._accepts_status(model, index)
                and self._accepts_runtime(model, index)
                and self._accepts_history(model, index)
                and self._accepts_favorites(model, index)
                and self._accepts_collection(appid)
            ):
                continue
            raw: object = model.data(index, GameListModel.TagsRole) or []
            values = (
                cast("list[object]", raw) if isinstance(raw, (list, tuple)) else str(raw).split(",")
            )
            labels = [str(tag).strip() for tag in values if str(tag).strip()]
            if (
                not self._tag_match_any
                and wanted
                and not wanted <= {label.lower() for label in labels}
            ):
                continue
            for label in labels:
                key = label.lower()
                counts[key] = counts.get(key, 0) + 1
        return counts


class GameViewRowsModel(QAbstractTableModel):
    """View-only rows over GameFilterModel for separate hidden games.

    In separate mode the filtered game rows are split into visible and
    hidden groups with a synthetic header/filler so the list and grid can
    render a **Hidden Games** section. Synthetic rows carry no AppID and
    are not selectable; the source filter model keeps only real rows.
    """

    SECTION_ROLE = int(Qt.ItemDataRole.UserRole) + 1000
    ROW_NUMBER_ROLE = SECTION_ROLE + 1
    _HEADER = 1
    _FILLER = 2
    _STRING_ROLES = frozenset(
        {
            GameListModel.IdRole,
            GameListModel.NameRole,
            GameListModel.OriginRole,
            GameListModel.PlayedRole,
            GameListModel.TierRole,
            GameListModel.TierBgRole,
            GameListModel.TierFgRole,
            GameListModel.IconRole,
            GameListModel.PlayedTipRole,
            GameListModel.LastPlayedRole,
            GameListModel.PlatformRole,
            GameListModel.RuntimeRole,
            GameListModel.WineRole,
            GameListModel.InstallDirRole,
            GameListModel.CategoryRole,
            GameListModel.CoverRole,
            GameListModel.IssueLevelRole,
            GameListModel.IssuesTipRole,
            GameListModel.ReleaseDateRole,
            GameListModel.InstalledAtRole,
            GameListModel.StatusRole,
            GameListModel.StatusBgRole,
            GameListModel.StatusFgRole,
            GameListModel.BannerRole,
        }
    )

    viewLayoutChanged = Signal()
    _entries: list[tuple[int, int]] = []
    _id_rows: dict[str, int] = {}
    _row_numbers: dict[int, int] = {}
    _columns = 0
    _separate = False
    _header_row = -1
    _hidden_start = -1
    _hidden_count = 0

    def __init__(self, parent: GameFilterModel) -> None:
        self._entries = []
        self._id_rows = {}
        self._row_numbers = {}
        self._columns = 0
        self._separate = False
        self._header_row = -1
        self._hidden_start = -1
        self._hidden_count = 0
        super().__init__(parent)

    def _filter(self) -> GameFilterModel | None:
        parent = self.parent()
        return parent if isinstance(parent, GameFilterModel) else None

    def _get_columns(self) -> int:
        return self._columns

    def _set_columns(self, value: int) -> None:
        try:
            columns = max(0, int(value))
        except (TypeError, ValueError):
            columns = 0
        if columns == self._columns:
            return
        self._columns = columns
        self.rebuild()

    columns = Property(int, _get_columns, _set_columns, notify=viewLayoutChanged)

    def _get_separate(self) -> bool:
        return self._separate

    separateHidden = Property(bool, _get_separate, notify=viewLayoutChanged)

    def _get_header_row(self) -> int:
        return self._header_row

    headerRow = Property(int, _get_header_row, notify=viewLayoutChanged)

    def _get_hidden_start(self) -> int:
        return self._hidden_start

    hiddenStart = Property(int, _get_hidden_start, notify=viewLayoutChanged)

    def _get_hidden_count(self) -> int:
        return self._hidden_count

    hiddenCount = Property(int, _get_hidden_count, notify=viewLayoutChanged)

    def _separate_entries(
        self, model: GameFilterModel, count: int
    ) -> tuple[list[tuple[int, int]], int, int, int] | None:
        visible: list[int] = []
        hidden: list[int] = []
        for row in range(count):
            index = model.index(row, 0)
            if bool(model.data(index, GameListModel.HiddenRole)):
                hidden.append(row)
            else:
                visible.append(row)
        if not hidden:
            return None
        if self._columns > 0:
            fillers = (-len(visible)) % self._columns
            entries = (
                [(0, row) for row in visible]
                + [(self._FILLER, -1)] * fillers
                + [(0, row) for row in hidden]
            )
            return entries, -1, len(visible) + fillers, len(hidden)
        entries = (
            [(0, row) for row in visible] + [(self._HEADER, -1)] + [(0, row) for row in hidden]
        )
        return entries, len(visible), len(visible) + 1, len(hidden)

    def _rebuild_entries(self) -> None:
        model = self._filter()
        entries: list[tuple[int, int]] = []
        header_row = -1
        hidden_start = -1
        hidden_count = 0
        separate = False
        count = model.rowCount() if model is not None else 0
        if model is not None:
            if model.hidden_mode() == "separate":
                separated = self._separate_entries(model, count)
                if separated is not None:
                    entries, header_row, hidden_start, hidden_count = separated
                    separate = True
                    count = 0
            if not entries:
                entries = [(0, row) for row in range(count)]
        id_rows: dict[str, int] = {}
        row_numbers: dict[int, int] = {}
        if model is not None:
            number = 0
            for view_row, (kind, source_row) in enumerate(entries):
                if kind == 0:
                    number += 1
                    row_numbers[view_row] = number
                    appid = model.idAt(source_row)
                    if appid:
                        id_rows[appid] = view_row
        self._entries = entries
        self._id_rows = id_rows
        self._row_numbers = row_numbers
        self._separate = separate
        self._header_row = header_row
        self._hidden_start = hidden_start
        self._hidden_count = hidden_count

    def rebuild(self, *_args: object) -> None:
        self.beginResetModel()
        try:
            self._rebuild_entries()
        finally:
            self.endResetModel()
        self.viewLayoutChanged.emit()

    def forward_data_changed(
        self,
        top_left: QModelIndex | QPersistentModelIndex,
        bottom_right: QModelIndex | QPersistentModelIndex,
        roles: list[int] | None = None,
    ) -> None:
        if not top_left.isValid() or not bottom_right.isValid():
            return
        if not roles or GameListModel.HiddenRole in roles:
            self.rebuild()
            return
        lo, hi = sorted((top_left.row(), bottom_right.row()))
        for view_row, (kind, source_row) in enumerate(self._entries):
            if kind != 0 or not lo <= source_row <= hi:
                continue
            left = self.index(view_row, top_left.column())
            right = self.index(view_row, bottom_right.column())
            if left.isValid() and right.isValid():
                self.dataChanged.emit(left, right, roles)

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex | None = None) -> int:
        return 0 if (parent is not None and parent.isValid()) else len(self._entries)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex | None = None) -> int:
        model = self._filter()
        if parent is not None and parent.isValid():
            return 0
        return model.columnCount() if model is not None else 0

    def index(
        self, row: int, column: int, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> QModelIndex:
        if parent is not None and parent.isValid():
            return QModelIndex()
        if 0 <= row < len(self._entries) and 0 <= column < self.columnCount():
            return self.createIndex(row, column)
        return QModelIndex()

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = 0) -> object:
        model = self._filter()
        return model.headerData(section, orientation, role) if model is not None else None

    def flags(self, index: QModelIndex | QPersistentModelIndex) -> Qt.ItemFlag:
        if not index.isValid() or not 0 <= index.row() < len(self._entries):
            return Qt.ItemFlag.NoItemFlags
        kind, _source_row = self._entries[index.row()]
        if kind != 0:
            return Qt.ItemFlag.ItemIsEnabled
        return (
            Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemNeverHasChildren
        )

    @staticmethod
    def _fake_value(role: int) -> object:
        if role == GameViewRowsModel.SECTION_ROLE:
            return 0
        if role in (GameListModel.RunningRole, GameListModel.HiddenRole):
            return False
        if role == GameListModel.TagsRole:
            return []
        if role in (GameListModel.PlayedSecsRole, GameListModel.LastSecsRole):
            return 0
        if role in GameViewRowsModel._STRING_ROLES:
            return ""
        return None

    def data(
        self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ) -> object:
        if not index.isValid():
            return None
        row = index.row()
        if not 0 <= row < len(self._entries):
            return None
        kind, source_row = self._entries[row]
        if role == self.SECTION_ROLE:
            return kind
        if role == self.ROW_NUMBER_ROLE:
            return self._row_numbers.get(row, 0)
        if kind == 0:
            model = self._filter()
            if model is None:
                return None
            return model.data(model.index(source_row, index.column()), role)
        if role == Qt.ItemDataRole.DisplayRole:
            return ""
        return self._fake_value(role)

    def roleNames(self) -> dict[int, QByteArray]:
        model = self._filter()
        names = dict(model.roleNames()) if model is not None else {}
        names[self.SECTION_ROLE] = QByteArray(b"gameSection")
        names[self.ROW_NUMBER_ROLE] = QByteArray(b"gameRowNumber")
        return names

    @Slot(int, result=str)
    def idAt(self, row: int) -> str:
        if 0 <= row < len(self._entries):
            kind, source_row = self._entries[row]
            if kind == 0:
                model = self._filter()
                return model.idAt(source_row) if model is not None else ""
        return ""

    @Slot(str, result=int)
    def indexOf(self, appid: str) -> int:
        return self._id_rows.get(str(appid), -1)

    @Slot(int, result="QModelIndex")
    def proxyIndex(self, row: int) -> QModelIndex:
        if 0 <= row < len(self._entries):
            return self.index(row, 0)
        return QModelIndex()

    @Slot(result=int)
    def count(self) -> int:
        return len(self._entries)
