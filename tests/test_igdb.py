"""IGDB adapter: token cache, Apicalypse queries and the field mapping."""

import json
import urllib.error

from tkarcade import config as C
from tkarcade import igdb


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, size=-1):
        return json.dumps(self._payload).encode("utf-8")


def _creds(client_id="cid", secret="sec"):
    prefs = C.Preferences()
    prefs.igdb_client_id = client_id
    prefs.igdb_client_secret = secret
    C.save_preferences(prefs)


def _stub(monkeypatch, rows=None, token=None, error=None):
    calls = []

    def fake_open(request, timeout=15):
        calls.append(request)
        if error is not None:
            raise error
        if "id.twitch.tv" in request.full_url:
            return _Resp(
                token if token is not None else {"access_token": "tok", "expires_in": 3600}
            )
        return _Resp(rows if rows is not None else [])

    monkeypatch.setattr("urllib.request.urlopen", fake_open)
    return calls


def _api_calls(calls):
    return [call for call in calls if "api.igdb.com" in call.full_url]


def _token_calls(calls):
    return [call for call in calls if "id.twitch.tv" in call.full_url]


def test_missing_credentials_is_offline(monkeypatch, xdg_env):
    calls = _stub(monkeypatch)
    assert igdb.fetch("local-x", "1145360") is None
    assert igdb.search("Hades") == []
    assert calls == []


def test_credentials_are_stripped(xdg_env):
    _creds("  cid  ", "  sec  ")
    assert igdb.credentials() == ("cid", "sec")


def test_resolve_prefers_the_dialog_draft(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "local-x"
    cfg.metadata.igdb_id = "42"
    C.save(cfg)
    assert igdb.resolve("local-x") == "42"
    assert igdb.resolve("local-x", "7") == "7"
    assert igdb.resolve("local-x", "nope") == "42"


def test_resolve_reads_a_steam_config_by_canonical_id(xdg_env):
    cfg = C.GameConfig()
    cfg.general.appid = "steam-570"
    cfg.metadata.igdb_id = "42"
    C.save(cfg)
    assert igdb.resolve("570") == "42"


def test_fetch_maps_the_payload(monkeypatch, xdg_env):
    _creds()
    calls = _stub(
        monkeypatch,
        rows=[
            {
                "name": "Hades",
                "summary": "Escape the underworld.",
                "first_release_date": 1581379200,
                "genres": [{"name": "Adventure"}, {"name": "Indie"}],
                "franchises": [{"name": "Hades"}],
                "themes": [{"name": "Fantasy"}, {"name": "Action"}],
                "keywords": [{"name": "roguelike"}, {"name": "greek mythology"}],
                "involved_companies": [
                    {
                        "company": {"name": "Supergiant Games"},
                        "developer": True,
                        "publisher": True,
                    },
                    {"company": {"name": "Private Division"}, "publisher": True},
                ],
                "age_ratings": [{"rating": 10}, {"rating": 3}],
            }
        ],
    )
    assert igdb.fetch("local-hades", "1145360") == {
        "description": "Escape the underworld.",
        "developer": "Supergiant Games",
        "publisher": "Supergiant Games; Private Division",
        "genre": "Adventure; Indie",
        "series": "Hades",
        "age_ratings": ["ESRB T", "PEGI 12"],
        "date": "2020-02-11",
        "tags": [
            "Adventure",
            "Indie",
            "Hades",
            "Fantasy",
            "Action",
            "roguelike",
            "greek mythology",
        ],
        "links": [],
    }
    request = _api_calls(calls)[0]
    assert "where id = 1145360;" in request.data.decode()
    assert request.get_header("Client-id") == "cid"
    assert request.get_header("Authorization") == "Bearer tok"


def test_search_labels_candidates(monkeypatch, xdg_env):
    _creds()
    _stub(
        monkeypatch,
        rows=[
            {"id": 1145360, "name": "Hades", "first_release_date": 1581379200},
            {"id": 2, "name": "Hades II"},
        ],
    )
    assert igdb.search("Hades") == [
        {"id": "1145360", "name": "Hades (2020)"},
        {"id": "2", "name": "Hades II"},
    ]


def test_search_escapes_quotes(monkeypatch, xdg_env):
    _creds()
    calls = _stub(monkeypatch, rows=[{"id": 10, "name": 'Half-"Life"'}])
    igdb.search('Half-"Life"')
    assert 'search "Half-\\"Life\\""' in _api_calls(calls)[0].data.decode()


def test_token_is_cached_between_calls(monkeypatch, xdg_env):
    _creds()
    calls = _stub(monkeypatch, rows=[])
    igdb.search("Hades")
    igdb.search("Hades")
    assert len(_token_calls(calls)) == 1


def test_token_renews_for_a_new_client_id(monkeypatch, xdg_env):
    _creds("cid-a")
    calls = _stub(monkeypatch, rows=[])
    igdb.search("Hades")
    _creds("cid-b")
    igdb.search("Hades")
    assert len(_token_calls(calls)) == 2


def test_token_cache_is_private_to_the_account(monkeypatch, xdg_env):
    """The cached bearer token must not be readable by other local users."""
    import stat

    _creds()
    _stub(monkeypatch, rows=[])
    igdb.search("Hades")
    path = igdb._token_path()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_token_creation_is_private_without_the_harden_pass(monkeypatch, xdg_env):
    """The mode is set on creation, not only by the post-write chmod."""
    import stat

    _creds()
    _stub(monkeypatch, rows=[])
    monkeypatch.setattr(igdb, "_harden", lambda _path: None)
    igdb.search("Hades")
    path = igdb._token_path()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_unknown_ratings_and_bad_dates_are_dropped(monkeypatch, xdg_env):
    _creds()
    _stub(
        monkeypatch,
        rows=[
            {
                "age_ratings": [
                    {"rating": 7},
                    {"rating": 27},
                    {"rating": 39},
                    {"rating": 13},
                    {"rating": 13},
                ],
                "first_release_date": "TBA",
            }
        ],
    )
    data = igdb.fetch("local-x", "1")
    assert data["age_ratings"] == ["CERO A"]
    assert data["date"] == ""


def test_request_failure_returns_none(monkeypatch, xdg_env):
    _creds()
    _stub(
        monkeypatch,
        error=urllib.error.HTTPError(
            "https://api.igdb.com/v4/games", 401, "Unauthorized", {}, None
        ),
    )
    assert igdb.fetch("local-x", "1") is None
    assert igdb.search("Hades") == []


def test_art_maps_cover_and_artwork(monkeypatch, xdg_env):
    _creds()
    calls = _stub(
        monkeypatch,
        rows=[
            {
                "cover": {"url": "//images.igdb.com/igdb/image/upload/t_thumb/co1.jpg"},
                "artworks": [{"url": "//images.igdb.com/igdb/image/upload/t_thumb/ar1.jpg"}],
                "screenshots": [{"url": "//images.igdb.com/igdb/image/upload/t_thumb/sc1.jpg"}],
            }
        ],
    )
    assert igdb.art("local-hades", "1145360") == (
        {
            "cover": "https://images.igdb.com/igdb/image/upload/t_720p/co1.jpg",
            "banner": "https://images.igdb.com/igdb/image/upload/t_1080p/ar1.jpg",
        },
        "",
    )
    body = _api_calls(calls)[0].data.decode()
    assert "fields cover.url,artworks.url,screenshots.url;" in body


def test_art_falls_back_to_a_screenshot(monkeypatch, xdg_env):
    _creds()
    _stub(
        monkeypatch,
        rows=[{"screenshots": [{"url": "//images.igdb.com/igdb/image/upload/t_thumb/sc1.jpg"}]}],
    )
    urls, error = igdb.art("local-x", "1")
    assert error == ""
    assert urls == {"banner": "https://images.igdb.com/igdb/image/upload/t_1080p/sc1.jpg"}


def test_art_needs_the_key_before_the_id(monkeypatch, xdg_env):
    calls = _stub(monkeypatch)
    assert igdb.art("local-x") == ({}, "no-igdb-key")
    assert calls == []


def test_art_without_an_id_is_reported(monkeypatch, xdg_env):
    _creds()
    calls = _stub(monkeypatch, rows=[])
    assert igdb.art("local-x") == ({}, "no-id")
    assert calls == []


def test_art_without_images_is_not_found(monkeypatch, xdg_env):
    _creds()
    _stub(monkeypatch, rows=[{"name": "Hades"}])
    assert igdb.art("local-x", "1") == ({}, "not-found")


def test_art_options_lists_every_banner_candidate(monkeypatch, xdg_env):
    """The chooser keeps the art order and offers a smaller preview URL."""
    _creds()
    _stub(
        monkeypatch,
        rows=[
            {
                "cover": {"url": "//images.igdb.com/igdb/image/upload/t_thumb/co1.jpg"},
                "artworks": [
                    {"url": "//images.igdb.com/igdb/image/upload/t_thumb/ar1.jpg"},
                    {"url": "//images.igdb.com/igdb/image/upload/t_thumb/ar2.jpg"},
                ],
                "screenshots": [{"url": "//images.igdb.com/igdb/image/upload/t_thumb/sc1.jpg"}],
            }
        ],
    )
    groups, error = igdb.art_options("local-hades", "1145360")
    assert error == ""
    assert [row["url"] for row in groups["banner"]] == [
        "https://images.igdb.com/igdb/image/upload/t_1080p/ar1.jpg",
        "https://images.igdb.com/igdb/image/upload/t_1080p/ar2.jpg",
        "https://images.igdb.com/igdb/image/upload/t_1080p/sc1.jpg",
    ]
    assert [row["auto"] for row in groups["banner"]] == [True, False, False]
    assert groups["cover"][0]["auto"] is True
    assert groups["cover"][0]["thumb"].endswith("/t_cover_big_2x/co1.jpg")
    assert groups["banner"][0]["thumb"].endswith("/t_screenshot_big/ar1.jpg")


def test_rejected_token_is_dropped_and_reauthenticated(monkeypatch, xdg_env):
    """A 401 on the API invalidates the cached token and retries once."""
    _creds()
    tokens = []
    api_calls = []

    def fake_open(request, timeout=15):
        if "id.twitch.tv" in request.full_url:
            tokens.append(request)
            return _Resp({"access_token": f"tok{len(tokens)}", "expires_in": 3600})
        api_calls.append(request)
        if len(api_calls) == 1:
            raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, None)
        return _Resp([{"id": 1}])

    monkeypatch.setattr("urllib.request.urlopen", fake_open)
    assert igdb._query('search "doom";') == [{"id": 1}]
    assert len(tokens) == 2
    assert len(api_calls) == 2
