"""Selective collection import: source IDs, Views store and dynamic resolution."""

from tkarcade import config as C
from tkarcade import itch as I
from tkarcade import steam as S
from tkarcade.gui import collection_service as svc


class _Host:
    def __init__(self):
        self.refreshed = 0

    def refresh(self):
        self.refreshed += 1


def _collections(monkeypatch):
    monkeypatch.setattr(
        S,
        "list_collections",
        lambda: (
            [
                S.SteamCollection("RPG", ["570", "620", "999"]),
                S.SteamCollection("Unused", ["999"]),
            ],
            "",
        ),
    )
    monkeypatch.setattr(
        I,
        "list_collections",
        lambda: ([I.ItchCollection("7", "Cozy Games", ["101", "202"])], ""),
    )


def _configs():
    steam = C.GameConfig()
    steam.general.appid = "steam-570"
    steam.general.name = "Steam Game"
    steam.runtime.type = "proton"
    C.save(steam)

    linked = C.GameConfig()
    linked.general.appid = "local-linked"
    linked.general.name = "Linked"
    linked.store.kind = "steam"
    linked.store.id = "620"
    C.save(linked)

    itch = C.GameConfig()
    itch.general.appid = "itch-cozy"
    itch.general.name = "Cozy"
    itch.store.kind = "itch"
    itch.store.id = "101"
    C.save(itch)


def test_collection_rows_only_include_configured_games(xdg_env, monkeypatch):
    _configs()
    _collections(monkeypatch)
    assert svc.collection_rows() == [
        {
            "key": "steam:rpg",
            "source": "steam",
            "sourceLabel": "Steam",
            "name": "RPG",
            "count": 2,
        },
        {
            "key": "itch:7",
            "source": "itch",
            "sourceLabel": "itch.io",
            "name": "Cozy Games",
            "count": 1,
        },
    ]


def test_import_stores_source_ids_and_resolves_new_games(xdg_env, monkeypatch):
    _configs()
    _collections(monkeypatch)
    C.save_categories([C.Category("RPG", "applications-games")])
    C.save_tags(["Existing"])
    host = _Host()

    assert svc.import_collections(host, ["steam:rpg"]) == "Imported 1 Collection(s)."
    assert C.load_imported_collections() == [
        C.ImportedCollection("steam:rpg", "RPG", "steam", ["570", "620", "999"])
    ]
    assert C.load("steam-570").general.categories == []
    assert C.load("local-linked").general.categories == []
    assert C.load("local-linked").metadata.tags == []
    assert [(cat.name, cat.icon) for cat in C.load_categories()] == [("RPG", "applications-games")]
    assert C.load_tags() == ["Existing"]
    assert host.refreshed == 1
    assert [row["key"] for row in svc.collection_rows()] == ["itch:7"]
    assert svc.imported_collections() == [
        {
            "key": "steam:rpg",
            "source": "steam",
            "sourceLabel": "Steam",
            "name": "RPG",
            "count": 2,
        }
    ]

    # A game configured later resolves dynamically without reimporting.
    new_game = C.GameConfig()
    new_game.general.appid = "steam-999"
    new_game.general.name = "New"
    new_game.runtime.type = "proton"
    C.save(new_game)
    assert svc.imported_collections()[0]["count"] == 3

    assert svc.import_collections(host, ["steam:rpg", "itch:7"]) == "Imported 2 Collection(s)."
    assert [(item.key, item.source_ids) for item in C.load_imported_collections()] == [
        ("steam:rpg", ["570", "620", "999"]),
        ("itch:7", ["101", "202"]),
    ]
    assert svc.import_collections(host, []) == "Pick at Least One Collection."
    assert svc.import_collections(host, ["steam:missing"]) == "No Matching Collections."
    assert len(C.load_imported_collections()) == 2

    assert svc.remove_collection(host, "steam:rpg") == "Removed Collection 'RPG'."
    assert [item.key for item in C.load_imported_collections()] == ["itch:7"]
    assert svc.remove_collection(host, "steam:rpg") == "Collection Not Found."


def test_refresh_and_sync_keep_snapshot_when_source_is_missing(xdg_env, monkeypatch):
    _configs()
    _collections(monkeypatch)
    host = _Host()
    assert svc.import_collections(host, ["steam:rpg", "itch:7"]) == "Imported 2 Collection(s)."

    monkeypatch.setattr(S, "list_collections", lambda: ([S.SteamCollection("RPG", ["570"])], ""))
    assert svc.refresh_collection(host, "steam:rpg") == "Refreshed Collection 'RPG'."
    assert [
        item.source_ids for item in C.load_imported_collections() if item.key == "steam:rpg"
    ] == [["570"]]

    monkeypatch.setattr(S, "list_collections", lambda: ([], ""))
    monkeypatch.setattr(I, "list_collections", lambda: ([], ""))
    assert svc.refresh_collection(host, "steam:rpg") == "Collection Not Found in Source."
    assert [
        item.source_ids for item in C.load_imported_collections() if item.key == "steam:rpg"
    ] == [["570"]]
    assert svc.sync_imported_collections() is False
    assert sorted(item.key for item in C.load_imported_collections()) == ["itch:7", "steam:rpg"]

    _collections(monkeypatch)
    monkeypatch.setattr(
        S,
        "list_collections",
        lambda: ([S.SteamCollection("RPG", ["570", "620"])], ""),
    )
    assert svc.sync_imported_collections() is True
    assert [
        item.source_ids for item in C.load_imported_collections() if item.key == "steam:rpg"
    ] == [["570", "620"]]
    assert svc.sync_imported_collections() is False
