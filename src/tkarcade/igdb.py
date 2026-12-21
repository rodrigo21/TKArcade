# pyright: strict
"""IGDB metadata payload (Apicalypse over HTTP, stdlib urllib).

IGDB needs a Twitch application: the client id and secret live in
``[ui]`` and an app access token is cached in the provider's cache dir,
renewed when it expires or the client id changes. A title search picks
one game, whose numeric id saves in ``[metadata] igdb_id`` so the next
download skips the search. The cache and the rate gate live in
``metadata.py``.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from . import config as cfgmod
from . import steam as steammod
from . import xdg
from .artwork_net import read_capped

log = logging.getLogger("tkarcade.igdb")

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
API_URL = "https://api.igdb.com/v4/games"
SEARCH_FIELDS = "id,name,first_release_date"
FETCH_FIELDS = (
    "name,slug,summary,first_release_date,genres.name,franchises.name,"
    "themes.name,keywords.name,"
    "involved_companies.company.name,involved_companies.developer,"
    "involved_companies.publisher,age_ratings.rating"
)
#: Artwork kinds IGDB serves, with the size token its CDN takes. IGDB has
#: no square icon.
ART_FIELDS = "cover.url,artworks.url,screenshots.url"
ART_SIZES = {"cover": "t_720p", "banner": "t_1080p"}
#: Bigger tokens for the chooser thumbnails; the download keeps ART_SIZES.
ART_PREVIEW_SIZES = {"cover": "t_cover_big_2x", "banner": "t_screenshot_big"}
SEARCH_RESULTS = 10

#: IGDB age-rating value -> ``config.AGE_RATINGS`` entry. The enum is one
#: global list, not per board; EC (7), GRAC_TESTING (27) and ACB_RC (39)
#: have no config label and stay out.
RATINGS: dict[int, str] = {
    1: "PEGI 3",
    2: "PEGI 7",
    3: "PEGI 12",
    4: "PEGI 16",
    5: "PEGI 18",
    6: "ESRB RP",
    8: "ESRB E",
    9: "ESRB E10+",
    10: "ESRB T",
    11: "ESRB M",
    12: "ESRB AO",
    13: "CERO A",
    14: "CERO B",
    15: "CERO C",
    16: "CERO D",
    17: "CERO Z",
    18: "USK 0",
    19: "USK 6",
    20: "USK 12",
    21: "USK 16",
    22: "USK 18",
    23: "GRAC All",
    24: "GRAC 12",
    25: "GRAC 15",
    26: "GRAC 18",
    28: "ClassInd L",
    29: "ClassInd 10",
    30: "ClassInd 12",
    31: "ClassInd 14",
    32: "ClassInd 16",
    33: "ClassInd 18",
    34: "ACB G",
    35: "ACB PG",
    36: "ACB M",
    37: "ACB MA15+",
    38: "ACB R18+",
}


def credentials() -> tuple[str, str]:
    """Twitch client id and secret from ``[ui]`` ("" when unset)."""
    try:
        prefs = cfgmod.load_preferences()
    except Exception:
        return "", ""
    return str(prefs.igdb_client_id or "").strip(), str(prefs.igdb_client_secret or "").strip()


def resolve(game_id: str, target: str = "") -> str:
    """IGDB numeric id to query: the dialog draft wins over ``[metadata] igdb_id``."""
    wanted = cfgmod.normalize_igdb_id(target)
    if wanted:
        return wanted
    try:
        cfg = cfgmod.load(steammod.canonical_id(str(game_id)))
        return cfgmod.normalize_igdb_id(cfg.metadata.igdb_id)
    except Exception:
        return ""


def _token_path() -> Path:
    return xdg.app_cache_dir() / "igdb-meta" / ".token.json"


def _harden(path: Path) -> None:
    """Keep the token file and its directory private to this account."""
    try:
        os.chmod(path.parent, 0o700)
        os.chmod(path, 0o600)
    except OSError:
        pass  # a cache on a filesystem without modes keeps its default


def _write_token(path: Path, client_id: str, token: str, expires_in: object) -> None:
    """Write the cached token atomically with owner-only permissions."""
    tmp_path: Path | None = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        tmp_path = Path(tmp)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "client_id": client_id,
                        "token": token,
                        "expires": int(time.time())
                        + int(cast("int | float | str", expires_in or 0)),
                    }
                )
            )
        os.replace(tmp, path)
        _harden(path)
    except Exception as e:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        log.debug("igdb token cache write failed: %s", e)


def _token(client_id: str, secret: str, timeout: int = 15) -> str:
    """Cached app token, renewed on expiry or a changed client id."""
    path = _token_path()
    try:
        stored = cast("dict[str, object] | None", json.loads(path.read_text(encoding="utf-8")))
    except Exception:
        stored = None
    if isinstance(stored, dict) and stored.get("client_id") == client_id:
        try:
            if float(cast("float | str", stored.get("expires", 0))) > time.time() + 60:
                token = str(stored.get("token", "") or "")
                if token:
                    _harden(path)
                    return token
        except (TypeError, ValueError):
            pass
    body = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": secret,
            "grant_type": "client_credentials",
        }
    ).encode("utf-8")
    request = urllib.request.Request(TOKEN_URL, data=body, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload_obj = json.loads(read_capped(response).decode("utf-8"))
    except Exception as e:
        log.debug("igdb token request failed: %s", e)
        return ""
    payload = cast("dict[str, object]", payload_obj) if isinstance(payload_obj, dict) else {}
    token = str(payload.get("access_token", "") or "")
    if not token:
        return ""
    _write_token(path, client_id, token, payload.get("expires_in"))
    return token


def _query(body: str, timeout: int = 15, retry: bool = True) -> list[dict[str, object]]:
    """One Apicalypse query; [] on a missing key, a failure or a bad answer."""
    client_id, secret = credentials()
    if not (client_id and secret):
        return []
    token = _token(client_id, secret, timeout)
    if not token:
        return []
    request = urllib.request.Request(
        API_URL,
        data=body.encode("utf-8"),
        headers={
            "Client-ID": client_id,
            "Authorization": f"Bearer {token}",
            "Content-Type": "text/plain",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(read_capped(response).decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403) and retry:
            # Twitch revoked or rotated the token: a cached one would fail
            # every query until its expiry, with no way back from the UI.
            _token_path().unlink(missing_ok=True)
            return _query(body, timeout, retry=False)
        log.debug("igdb request failed: %s", e)
        return []
    except Exception as e:
        log.debug("igdb request failed: %s", e)
        return []
    return cast("list[dict[str, object]]", payload) if isinstance(payload, list) else []


def _escaped(term: str) -> str:
    """Apicalypse string: backslashes and quotes cannot break the query."""
    return term.replace("\\", "\\\\").replace('"', '\\"')


def _date(value: object) -> str:
    """Unix release date -> ``YYYY-MM-DD``; "" when missing or invalid."""
    try:
        stamp = int(cast("int | float | str", value))
    except (TypeError, ValueError):
        return ""
    try:
        text = datetime.fromtimestamp(stamp, tz=UTC).strftime("%Y-%m-%d")
    except (OSError, OverflowError, ValueError):
        return ""
    return text if cfgmod.metadata_date_valid(text) else ""


def _label(row: dict[str, object]) -> str:
    """Candidate row: title and release year."""
    name = str(row.get("name", "") or "").strip()
    year = ""
    try:
        year = datetime.fromtimestamp(
            int(cast("int | float | str", row.get("first_release_date"))), tz=UTC
        ).strftime("%Y")
    except (TypeError, ValueError, OSError):
        year = ""
    return f"{name} ({year})" if year else name


def _name_list(value: object) -> list[str]:
    """``name`` keys of a genre, franchise or company list, deduped."""
    if not isinstance(value, list):
        return []
    names: list[str] = []
    for part in cast("list[object]", value):
        name = (
            str(cast("dict[str, object]", part).get("name", "")).strip()
            if isinstance(part, dict)
            else ""
        )
        if name and name not in names:
            names.append(name)
    return names


def _names(value: object) -> str:
    """Joined ``name`` keys of a genre, franchise or company list."""
    return "; ".join(_name_list(value))


def _tags(data: dict[str, object]) -> list[str]:
    """Genres, franchise, themes and keywords, as one tag list."""
    out: list[str] = []
    for key in ("genres", "franchises", "themes", "keywords"):
        for name in _name_list(data.get(key)):
            if name not in out:
                out.append(name)
    return out


def _companies(value: object, flag: str) -> str:
    """Companies whose ``developer``/``publisher`` flag is set."""
    if not isinstance(value, list):
        return ""
    names: list[str] = []
    for part in cast("list[object]", value):
        if not isinstance(part, dict):
            continue
        entry = cast("dict[str, object]", part)
        if not entry.get(flag):
            continue
        company = entry.get("company")
        name = (
            str(cast("dict[str, object]", company).get("name", "")).strip()
            if isinstance(company, dict)
            else ""
        )
        if name and name not in names:
            names.append(name)
    return "; ".join(names)


def _ratings(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for part in cast("list[object]", value):
        if not isinstance(part, dict):
            continue
        try:
            label = RATINGS.get(
                int(cast("int | float | str", cast("dict[str, object]", part).get("rating")))
            )
        except (TypeError, ValueError):
            label = None
        if label and label not in out:
            out.append(label)
    return out


def search(query: str, timeout: int = 15) -> list[dict[str, object]]:
    """Games matching a title: [{"id", "name"}], best first."""
    term = str(query or "").strip()
    if not term:
        return []
    rows = _query(
        f'search "{_escaped(term)}"; fields {SEARCH_FIELDS}; limit {SEARCH_RESULTS};',
        timeout,
    )
    found: list[dict[str, object]] = []
    for row in rows:
        gid = str(row.get("id", "") or "").strip()
        if gid.isdigit():
            found.append({"id": gid, "name": _label(row)})
    return found


def _page_link(slug: object) -> list[dict[str, object]]:
    """The game's IGDB page as a link row (none without a slug)."""
    text = str(slug or "").strip()
    if not text:
        return []
    return [{"name": "IGDB", "url": f"https://www.igdb.com/games/{text}"}]


def fetch(
    game_id: str, target: str = "", timeout: int = 15, release: str = ""
) -> dict[str, object] | None:
    """Fetch one IGDB game's metadata. None on any failure or no entry.

    ``release`` is the registry's shared qualifier; IGDB has none.
    """
    wanted = resolve(game_id, target)
    if not wanted:
        return None
    rows = _query(f"fields {FETCH_FIELDS}; where id = {wanted};", timeout)
    if not rows:
        return None
    data = rows[0]
    companies = data.get("involved_companies")
    return {
        "description": str(data.get("summary", "") or "").strip(),
        "developer": _companies(companies, "developer"),
        "publisher": _companies(companies, "publisher"),
        "genre": _names(data.get("genres")),
        "series": _names(data.get("franchises")),
        "age_ratings": _ratings(data.get("age_ratings")),
        "date": _date(data.get("first_release_date")),
        "tags": _tags(data),
        "links": _page_link(data.get("slug")),
    }


def _image(url: object, size: str) -> str:
    """Absolute CDN URL at the requested size token ("" when missing)."""
    text = str(url or "").strip()
    if not text:
        return ""
    if text.startswith("//"):
        text = "https:" + text
    return text.replace("/t_thumb/", f"/{size}/")


def _option(url: str, thumb: str, auto: bool = False) -> dict[str, object]:
    """One chooser row; the first row of a kind is the automatic pick."""
    return {"url": url, "thumb": thumb or url, "auto": auto, "label": "", "note": ""}


def _artwork_banner(data: dict[str, object]) -> list[dict[str, object]]:
    """Every artwork then every screenshot, deduplicated, first marked auto."""
    banner: list[dict[str, object]] = []
    seen: set[str] = set()
    for key in ("artworks", "screenshots"):
        entries = data.get(key)
        if not isinstance(entries, list):
            continue
        for raw_entry in cast("list[object]", entries):
            if not isinstance(raw_entry, dict):
                continue
            entry = cast("dict[str, object]", raw_entry)
            if not entry.get("url"):
                continue
            url = _image(entry["url"], ART_SIZES["banner"])
            if not url or url in seen:
                continue
            seen.add(url)
            banner.append(_option(url, _image(entry["url"], ART_PREVIEW_SIZES["banner"])))
    if banner:
        banner[0]["auto"] = True
    return banner


def art_options(
    game_id: str, target: str = "", timeout: int = 15
) -> tuple[dict[str, list[dict[str, object]]], str]:
    """Candidate images per kind: ({"cover": [...], "banner": [...]}, error).

    The first row of each kind is the automatic pick. The banner lists
    artworks before screenshots, both 16:9. Error tokens: "no-igdb-key",
    "no-id", "not-found".
    """
    client_id, secret = credentials()
    if not (client_id and secret):
        return {}, "no-igdb-key"
    wanted = resolve(game_id, target)
    if not wanted:
        return {}, "no-id"
    rows = _query(f"fields {ART_FIELDS}; where id = {wanted};", timeout)
    if not rows:
        return {}, "not-found"
    data = rows[0]
    out: dict[str, list[dict[str, object]]] = {}
    cover = data.get("cover")
    cover_raw = cast("dict[str, object]", cover).get("url") if isinstance(cover, dict) else ""
    cover_url = _image(cover_raw, ART_SIZES["cover"])
    if cover_url:
        thumb = _image(cover_raw, ART_PREVIEW_SIZES["cover"])
        out["cover"] = [_option(cover_url, thumb, auto=True)]
    banner = _artwork_banner(data)
    if banner:
        out["banner"] = banner
    return (out, "") if out else ({}, "not-found")


def art(game_id: str, target: str = "", timeout: int = 15) -> tuple[dict[str, str], str]:
    """Cover and banner URLs for one game: ({"cover", "banner"}, error).

    Wraps `art_options` and keeps the automatic pick. IGDB has no square
    icon.
    """
    options, error = art_options(game_id, target, timeout)
    if error:
        return {}, error
    found = {kind: str(rows[0]["url"]) for kind, rows in options.items() if rows}
    return (found, "") if found else ({}, "not-found")
