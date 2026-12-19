import gzip
import json
import sqlite3
from pathlib import Path

from tkarcade import config as cfgmod
from tkarcade import itch as I


def test_itch_collections_read_from_database(xdg_env):
    home = Path.home()
    path = _write_db(home, [])
    con = sqlite3.connect(path)
    try:
        con.executescript(
            """
            create table collections (
                id integer primary key, title text
            );
            create table collection_games (
                collection_id integer, game_id integer
            );
            """
        )
        con.execute("insert into collections (id, title) values (7, 'Cozy Games')")
        con.execute("insert into collections (id, title) values (8, 'Empty')")
        con.execute("insert into collection_games values (7, 101)")
        con.execute("insert into collection_games values (7, 102)")
        con.commit()
    finally:
        con.close()
    cols, hint = I.list_collections()
    assert hint == ""
    assert [(col.key, col.name, col.game_ids) for col in cols] == [
        ("7", "Cozy Games", ["101", "102"])
    ]


def _write_db(
    home: Path,
    rows: list[dict],
    locations: dict[str, str] | None = None,
) -> Path:
    path = home / ".config" / "itch" / "db" / "butler.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    try:
        con.executescript(
            """
            create table games (
                id integer primary key, title text, url text, classification text
            );
            create table install_locations (id text primary key, path text);
            create table caves (
                id text primary key, game_id integer, install_location_id text,
                install_folder_name text, verdict text
            );
            """
        )
        for loc_id, loc_path in (locations or {"loc": str(home / "Games")}).items():
            con.execute(
                "insert into install_locations (id, path) values (?, ?)", (loc_id, loc_path)
            )
        for row in rows:
            con.execute(
                "insert or replace into games (id, title, url, classification) values (?, ?, ?, ?)",
                (
                    row["game_id"],
                    row.get("title", f"Game {row['game_id']}"),
                    row.get("url", ""),
                    row.get("classification", "game"),
                ),
            )
            con.execute(
                "insert into caves (id, game_id, install_location_id, install_folder_name, verdict) values (?, ?, ?, ?, ?)",
                (
                    row.get("cave_id", f"cave-{row['game_id']}"),
                    row["game_id"],
                    row.get("location", "loc"),
                    row.get("folder", f"game-{row['game_id']}"),
                    json.dumps(row.get("verdict", {})),
                ),
            )
        con.commit()
    finally:
        con.close()
    return path


def _cave(
    game_id: int,
    *,
    title: str = "",
    folder: str = "",
    base: str = "",
    candidates: list[dict] | None = None,
    url: str = "",
) -> dict:
    folder = folder or f"game-{game_id}"
    verdict = {
        "basePath": base or f"/games/{folder}",
        "candidates": candidates
        if candidates is not None
        else [{"path": f"{folder}/run.sh", "flavor": "script"}],
    }
    return {
        "game_id": game_id,
        "title": title or f"Game {game_id}",
        "folder": folder,
        "url": url or f"https://someone.itch.io/{folder}",
        "verdict": verdict,
    }


def _receipt(base: Path, files: list[str]) -> None:
    folder = base / ".itch"
    folder.mkdir(parents=True)
    with gzip.open(folder / "receipt.json.gz", "wt", encoding="utf-8") as handle:
        json.dump({"files": files, "game": {}, "upload": {}}, handle)


def test_native_script_maps(xdg_env):
    home = Path(xdg_env["home"])
    row = _cave(11, title="FJORDS", folder="fjords")
    _write_db(home, [row])

    games, hint = I.list_games()
    assert hint == ""
    assert len(games) == 1
    game = games[0]
    assert game.store_id == "11"
    assert game.slug == "fjords"
    assert game.name == "FJORDS"
    assert game.kind == "native"
    assert game.runtime == "native"
    assert game.custom_executable == "/games/fjords/fjords/run.sh"
    assert game.working_dir == "/games/fjords/fjords"
    assert game.problem == ""


def test_slug_comes_from_the_title_not_the_folder(xdg_env):
    home = Path(xdg_env["home"])
    row = _cave(22, title="Rhinestone Gentlemen's Club", folder="rhinestone")
    _write_db(home, [row])

    games, _hint = I.list_games()
    assert games[0].slug == "rhinestone-gentlemens-club"


def test_migrates_ids_built_from_the_folder(xdg_env):
    Path(xdg_env["home"])
    cfg = cfgmod.GameConfig()
    cfg.general.appid = "itch-rhinestone"
    cfg.general.name = "Rhinestone Gentlemen's Club"
    cfg.store.kind = "itch"
    cfg.store.id = "4435659"
    cfg.store.path = "/games/rhinestone"
    cfg.store.target = "Rhinestone/Rhinestone.sh"
    cfgmod.save(cfg)

    assert I.migrate_old_ids() == [("itch-rhinestone", "itch-rhinestone-gentlemens-club")]
    new = cfgmod.load("itch-rhinestone-gentlemens-club")
    assert new.general.name == "Rhinestone Gentlemen's Club"
    assert new.store.kind == "itch"
    assert not cfgmod.game_file("itch-rhinestone").exists()


def test_windows_exe_uses_managed_wine(xdg_env, monkeypatch):
    home = Path(xdg_env["home"])
    row = _cave(
        12,
        title="Town",
        folder="town",
        candidates=[{"path": "Town/Town.exe", "flavor": "executable"}],
    )
    _write_db(home, [row])
    monkeypatch.setattr(I.runtimes, "wine_path", lambda: "/usr/bin/wine")

    games, _hint = I.list_games()
    game = games[0]
    assert game.kind == "windows"
    assert game.runtime == "wine"
    assert game.custom_executable == "/games/town/Town/Town.exe"


def test_windows_exe_falls_back_to_umu(xdg_env, monkeypatch):
    home = Path(xdg_env["home"])
    row = _cave(
        13,
        title="Town",
        folder="town",
        candidates=[{"path": "Town/Town.exe", "flavor": "executable"}],
    )
    _write_db(home, [row])
    monkeypatch.setattr(I.runtimes, "wine_path", lambda: "")
    monkeypatch.setattr(
        I.shutil, "which", lambda name: "/usr/bin/umu-run" if name == "umu-run" else None
    )

    games, _hint = I.list_games()
    assert games[0].runtime == "umu"


def test_java_and_html_targets(xdg_env, monkeypatch):
    home = Path(xdg_env["home"])
    _write_db(
        home,
        [
            _cave(
                14,
                title="Unciv",
                folder="unciv",
                candidates=[{"path": "Unciv.jar", "flavor": "jar"}],
            ),
            _cave(
                15,
                title="Web Game",
                folder="web",
                candidates=[{"path": "www/index.html", "flavor": "html"}],
            ),
        ],
    )

    def which(name):
        return {"java": "/usr/bin/java", "xdg-open": "/usr/bin/xdg-open"}.get(name)

    monkeypatch.setattr(I.shutil, "which", which)
    games, _hint = I.list_games()
    by_id = {game.store_id: game for game in games}
    java = by_id["14"]
    assert java.kind == "java"
    assert java.runtime == "native"
    assert java.custom_executable == "/usr/bin/java"
    assert java.launch_args == "-jar /games/unciv/Unciv.jar"
    assert java.notes == ["Runs with Java."]
    html = by_id["15"]
    assert html.kind == "html"
    assert html.custom_executable == "/usr/bin/xdg-open"
    assert html.launch_args == "/games/web/www/index.html"
    assert "opens in the browser" in html.notes[0]


def test_html_uses_configured_web_browser(xdg_env, monkeypatch):
    home = Path(xdg_env["home"])
    _write_db(
        home,
        [
            _cave(
                15,
                title="Web Game",
                folder="web",
                candidates=[{"path": "www/index.html", "flavor": "html"}],
            ),
        ],
    )
    prefs = cfgmod.load_preferences()
    prefs.web_browser = "firefox"
    cfgmod.save_preferences(prefs)

    def which(name):
        return {
            "firefox": "/usr/bin/firefox",
            "xdg-open": "/usr/bin/xdg-open",
        }.get(name)

    monkeypatch.setattr(I.shutil, "which", which)
    games, _hint = I.list_games()
    html = games[0]
    assert html.kind == "html"
    assert html.custom_executable == "/usr/bin/firefox"
    assert html.launch_args == "/games/web/www/index.html"
    assert html.problem == ""


def test_missing_configured_web_browser_is_reported(xdg_env, monkeypatch):
    home = Path(xdg_env["home"])
    _write_db(
        home,
        [
            _cave(
                15,
                title="Web Game",
                folder="web",
                candidates=[{"path": "www/index.html", "flavor": "html"}],
            ),
        ],
    )
    prefs = cfgmod.load_preferences()
    prefs.web_browser = "missing-browser"
    cfgmod.save_preferences(prefs)
    monkeypatch.setattr(
        I.shutil,
        "which",
        lambda name: "/usr/bin/xdg-open" if name == "xdg-open" else None,
    )
    games, _hint = I.list_games()
    html = games[0]
    assert html.custom_executable == ""
    assert html.launch_args == ""
    assert html.problem == "The configured web browser was not found."


def test_missing_java_is_reported(xdg_env, monkeypatch):
    home = Path(xdg_env["home"])
    _write_db(
        home,
        [
            _cave(
                16,
                title="Unciv",
                folder="unciv",
                candidates=[{"path": "Unciv.jar", "flavor": "jar"}],
            )
        ],
    )
    monkeypatch.setattr(I.shutil, "which", lambda _name: None)
    games, _hint = I.list_games()
    assert games[0].problem == "Java is not installed."


def test_receipt_fallback_when_candidates_are_empty(xdg_env):
    home = Path(xdg_env["home"])
    base = home / "Games" / "fallback"
    base.mkdir(parents=True)
    _receipt(base, ["Fallback/Game.sh", "Fallback/Game.exe"])
    row = _cave(
        17,
        title="Fallback",
        folder="fallback",
        base=str(base),
        candidates=[],
    )
    _write_db(home, [row])

    games, _hint = I.list_games()
    game = games[0]
    assert game.target == "Fallback/Game.sh"
    assert game.kind == "native"
    assert game.custom_executable == str(base / "Fallback" / "Game.sh")


def test_receipt_prefers_html_entry_point(xdg_env):
    home = Path(xdg_env["home"])
    base = home / "Games" / "web"
    base.mkdir(parents=True)
    _receipt(base, ["web/other.html", "web/index.html"])
    row = _cave(18, title="Web", folder="web", base=str(base), candidates=[])
    _write_db(home, [row])

    games, _hint = I.list_games()
    assert games[0].target == "web/index.html"


def test_scan_finds_the_exe_behind_an_archive_receipt(xdg_env, monkeypatch):
    home = Path(xdg_env["home"])
    base = home / "Games" / "archive-game"
    install = base / "Archive_Game"
    install.mkdir(parents=True)
    (install / "Archive Game.exe").write_text("")
    (install / "UnityCrashHandler32.exe").write_text("")
    _receipt(base, ["Archive_Game_1.0.rar"])
    row = _cave(23, title="Archive Game", folder="archive-game", base=str(base), candidates=[])
    _write_db(home, [row])
    monkeypatch.setattr(I.runtimes, "wine_path", lambda: "/usr/bin/wine")

    games, _hint = I.list_games()
    game = games[0]
    assert game.target == "Archive_Game/Archive Game.exe"
    assert game.kind == "windows"
    assert game.problem == ""


def test_duplicate_caves_are_deduped(xdg_env):
    home = Path(xdg_env["home"])
    row = _cave(19, title="Once", folder="once")
    duplicate = dict(row, cave_id="other-cave")
    _write_db(home, [row, duplicate])

    games, _hint = I.list_games()
    assert len(games) == 1
    assert games[0].source_name == "Once"


def test_title_suffixes_are_split(xdg_env):
    home = Path(xdg_env["home"])
    _write_db(home, [_cave(20, title="Game [v1.2] (Abandoned)", folder="game")])

    games, _hint = I.list_games()
    assert games[0].source_name == "Game [v1.2] (Abandoned)"
    assert games[0].name == "Game"
    assert games[0].version == "v1.2"
    assert games[0].tag == "Abandoned"


def test_no_target_is_a_problem(xdg_env):
    home = Path(xdg_env["home"])
    _write_db(home, [_cave(21, title="Empty", folder="empty", candidates=[])])

    games, _hint = I.list_games()
    assert games[0].problem == "No launch target was found."


def test_missing_database_hint(xdg_env):
    games, hint = I.list_games()
    assert games == []
    assert "not found" in hint


def test_broken_schema_is_a_hint(xdg_env):
    home = Path(xdg_env["home"])
    path = home / ".config" / "itch" / "db" / "butler.db"
    path.parent.mkdir(parents=True)
    sqlite3.connect(path).close()

    games, hint = I.list_games()
    assert games == []
    assert "close the app" in hint


def test_flatpak_database_path(xdg_env):
    home = Path(xdg_env["home"])
    path = home / ".var" / "app" / "io.itch.itch" / "config" / "itch" / "db" / "butler.db"
    path.parent.mkdir(parents=True)
    sqlite3.connect(path).close()

    assert I.find_database() == path
