"""Artwork transport: downloads, ICO frames and atomic writes.

Split from artwork.py; that module re-exports the public surface.
"""

# pyright: strict

from __future__ import annotations

import json
import logging
import os
import struct
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, cast

log = logging.getLogger("tkarcade.artwork")

__all__ = [
    "IMAGE_MAX_PIXELS",
    "IMAGE_MAX_SIDE",
    "IMAGE_SOFT_SIDE",
    "IMAGE_SUFFIXES",
    "JSON_LIMIT",
    "URL_IMAGE_LIMIT",
    "USER_AGENT",
    "_CACHE_SUFFIXES",
    "_MANUAL_SUFFIXES",
    "_declared_length",
    "_get",
    "_get_json",
    "_ico_entries",
    "_is_avif",
    "_is_image",
    "_largest_first_ico",
    "_stored_suffix",
    "_url_exists",
    "_write_atomic",
    "best_ico_frame",
    "ico_png_frame",
    "image_suffix",
]


USER_AGENT = "tkarcade (+https://github.com/rodrigo21/TKArcade)"

#: Artwork the dialog and the views ask for. `icon` is the small/square
#: art, `cover` the portrait one, `banner` the wide one and `background`
#: the wide backdrop, which falls back to the banner.
_CACHE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".avif", ".ico")

#: Suffixes an image file in our cache or manual slot may carry.
IMAGE_SUFFIXES = _CACHE_SUFFIXES

#: Suffixes a manual slot may carry; the first present one wins.
_MANUAL_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".avif")

#: Sidecar key: the user removed this AppID's art, the background fetch
#: must not fill it back until Fetch Artwork is pressed.
URL_IMAGE_LIMIT = 20 * 1024 * 1024

#: Largest API or store JSON body; a bigger answer is refused unread.
JSON_LIMIT = 8 * 1024 * 1024

#: Stored art warns above 4K and is refused above 8K or 32 megapixels.
#: The refusal keeps a small file from decoding into hundreds of MB.
IMAGE_SOFT_SIDE = 4096
IMAGE_MAX_SIDE = 8192
IMAGE_MAX_PIXELS = 33_554_432


def image_suffix(data: bytes) -> str:
    """Suffix for the detected image type ("" when the bytes are not one)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if _is_avif(data):
        return ".avif"
    return ""


def _is_avif(data: bytes) -> bool:
    """True for AVIF/AVIF-sequence: an ISO-BMFF box with that brand."""
    if len(data) < 16 or data[4:8] != b"ftyp":
        return False
    size = int.from_bytes(data[:4], "big")
    end = min(len(data), size if size >= 16 else len(data))
    brands = data[8:end]
    return any(
        brands[index : index + 4] in (b"avif", b"avis") for index in range(0, len(brands) - 3, 4)
    )


def _declared_length(response: Any) -> int | None:
    """The response's Content-Length, when the server sent one."""
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    try:
        return int(headers.get("Content-Length"))
    except (TypeError, ValueError):
        return None


def _get(
    url: str, api_key: str = "", timeout: int = 30, limit: int = JSON_LIMIT
) -> tuple[bytes | None, str]:
    """Fetch a URL. Returns (body, error), error "" on success.

    Error tokens: "blocked" (403, Cloudflare's browser check),
    "not-found" (404), "http" (anything else), "too-large" (body over
    `limit`) and "network".
    """
    headers = {"User-Agent": USER_AGENT}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(limit + 1)
            declared = _declared_length(response)
    except urllib.error.HTTPError as e:
        if e.code == 403:
            log.warning("artwork: %s refused the request (403)", url)
            return None, "blocked"
        if e.code == 404:
            return None, "not-found"
        log.warning("artwork: %s answered HTTP %s", url, e.code)
        return None, "http"
    except Exception as e:
        log.warning("artwork: %s failed: %s", url, e)
        return None, "network"
    if len(body) > limit:
        # Read one byte past the cap: a huge body must not reach memory.
        log.warning("artwork: %s answered more than %s bytes", url, limit)
        return None, "too-large"
    if declared is not None and len(body) < declared:
        # A proxy or server that closes early returns a short body without
        # raising; storing it would replace a good image with a cut one.
        log.warning("artwork: %s returned %s of %s bytes", url, len(body), declared)
        return None, "network"
    return body, ""


def _get_json(url: str, api_key: str = "") -> dict[str, object] | list[object] | None:
    body, _error = _get(url, api_key, timeout=20)
    if body is None:
        return None
    try:
        data = json.loads(body.decode("utf-8"))
    except Exception as e:
        log.warning("artwork: %s returned invalid JSON: %s", url, e)
        return None
    return (
        cast("dict[str, object] | list[object]", data) if isinstance(data, (dict, list)) else None
    )


def _url_exists(url: str, timeout: int = 5) -> bool:
    """True when a HEAD request says a Steam asset exists.

    Only a 404 hides a candidate; a network or CDN failure keeps it, so a
    hiccup never removes the automatic pick from the chooser.
    """
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 200 <= getattr(response, "status", 200) < 400
    except urllib.error.HTTPError as e:
        return e.code != 404
    except Exception:
        return True


def ico_png_frame(blob: bytes) -> bytes | None:
    """The largest PNG frame inside an .ico file, or None.

    Steam's client icons are multi-size ICOs whose biggest frame is a
    plain PNG; Qt reads the first (16x16) frame of the container, so the
    frame is unwrapped here and stored as a normal image. Icons with only
    BMP frames return None (the caller falls back to the jpg).
    """
    if len(blob) < 22 or blob[:4] != b"\x00\x00\x01\x00":
        return None
    try:
        count = struct.unpack("<H", blob[4:6])[0]
    except struct.error:
        return None
    best: tuple[int, bytes] | None = None
    for index in range(count):
        offset = 6 + index * 16
        entry = blob[offset : offset + 16]
        if len(entry) < 16:
            continue
        width, height, _colors, _res, _planes, _bpp, size, start = struct.unpack("<BBBBHHII", entry)
        frame = blob[start : start + size]
        if frame[:8] != b"\x89PNG\r\n\x1a\n":
            continue
        area = (width or 256) * (height or 256)
        if best is None or area > best[0]:
            best = (area, frame)
    return best[1] if best else None


def _ico_entries(blob: bytes) -> list[tuple[int, bytes, bytes]] | None:
    """(area, directory entry, frame bytes) per ICO entry, or None."""
    if len(blob) < 6 or blob[:4] != b"\x00\x00\x01\x00":
        return None
    try:
        count = struct.unpack("<H", blob[4:6])[0]
    except struct.error:
        return None
    if count <= 0 or 6 + count * 16 > len(blob):
        return None
    entries: list[tuple[int, bytes, bytes]] = []
    for index in range(count):
        start = 6 + index * 16
        entry = blob[start : start + 16]
        width, height = entry[0] or 256, entry[1] or 256
        try:
            size, offset = struct.unpack("<II", entry[8:16])
        except struct.error:
            return None
        if offset + size > len(blob):
            return None
        entries.append((width * height, entry, blob[offset : offset + size]))
    return entries


def _largest_first_ico(blob: bytes) -> bytes:
    """The ICO with its directory sorted largest frame first.

    Qt reads the first frame when no size is requested, and icon editors
    write the frames smallest first: the GUI would draw the 16x16 one.
    The data offsets are absolute and stay untouched.
    """
    entries = _ico_entries(blob)
    if entries is None:
        return blob
    ordered = sorted(entries, key=lambda item: item[0], reverse=True)
    directory = b"".join(entry for _area, entry, _frame in ordered)
    return blob[:6] + directory + blob[6 + 16 * len(ordered) :]


def best_ico_frame(blob: bytes) -> tuple[bytes, str]:
    """Best frame of an ICO: (bytes, suffix).

    The largest frame by area wins. A PNG frame comes out as an image of
    its own; a BMP frame keeps the ICO, with the directory sorted so Qt
    decodes the biggest one. An unreadable icon is returned as it came.
    """
    entries = _ico_entries(blob)
    if entries is None:
        return blob, ".ico"
    frame = max(entries, key=lambda item: item[0])[2]
    if frame[:8] == b"\x89PNG\r\n\x1a\n":
        return frame, ".png"
    return _largest_first_ico(blob), ".ico"


def _write_atomic(path: Path, body: bytes) -> None:
    """Write an image through a temp file so a failed write keeps the old one."""
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(body)
        try:
            os.chmod(tmp, path.stat().st_mode & 0o777)
        except OSError:
            pass  # new file: keep mkstemp's owner-only mode
        os.replace(tmp, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _stored_suffix(url: str, body: bytes) -> str:
    """Suffix for a downloaded body: the URL's, unless it was unwrapped."""
    suffix = Path(url.split("?")[0]).suffix.lower()
    if suffix not in _CACHE_SUFFIXES:
        return ".png"
    if suffix == ".ico" and body[:8] == b"\x89PNG\r\n\x1a\n":
        # The ICO was unwrapped: the cache holds a real PNG now.
        return ".png"
    return suffix


def _is_image(entry: dict[str, object]) -> bool:
    """A thumb we can hand to Qt (it cannot read the .ico submissions)."""
    thumb = str(entry.get("thumb") or "")
    mime = str(entry.get("mime") or "")
    if not thumb.startswith("https://"):
        return False
    return mime in ("", "image/png", "image/jpeg", "image/webp")
