# pyright: strict
"""Per-game config snapshots in one zstd-compressed tar per game.

Snapshots are taken automatically before risky edits (save, reset,
Apply Profile, Bulk Edit, restore) and kept in
`$XDG_STATE_HOME/tkarcade/config-history/<gameid>.tar.zst`. Identical
back-to-back content is ignored; the newest KEEP_VERSIONS survive.
zstd comes from the Python 3.14 stdlib `compression.zstd` or the
`zstandard` package on older interpreters.
"""

from __future__ import annotations

import datetime
import difflib
import io
import logging
import re
import tarfile
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import config as cfgmod
from . import xdg

if TYPE_CHECKING:
    from pathlib import Path

log = logging.getLogger("tkarcade.config_history")

KEEP_VERSIONS = 10
_REASON_RE = re.compile(r"[^a-z0-9-]+")


@dataclass(frozen=True)
class Version:
    """One stored config snapshot."""

    name: str
    stamp: int
    reason: str
    data: bytes


def history_dir() -> Path:
    return xdg.app_state_dir() / "config-history"


def history_path(appid: str) -> Path:
    return history_dir() / f"{xdg.safe_stem(appid)}.tar.zst"


def _compress(data: bytes) -> bytes:
    try:
        from compression import zstd  # pyright: ignore[reportMissingImports,reportMissingTypeStubs,reportUnknownVariableType]
    except ImportError:
        import zstandard  # pyright: ignore[reportMissingTypeStubs]

        return zstandard.ZstdCompressor().compress(data)
    return bytes(zstd.compress(data))  # pyright: ignore[reportUnknownMemberType,reportUnknownArgumentType]


def _decompress(data: bytes) -> bytes:
    try:
        from compression import zstd  # pyright: ignore[reportMissingImports,reportMissingTypeStubs,reportUnknownVariableType]
    except ImportError:
        import zstandard  # pyright: ignore[reportMissingTypeStubs]

        with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data)) as reader:
            return bytes(reader.read())
    return bytes(zstd.decompress(data))  # pyright: ignore[reportUnknownMemberType,reportUnknownArgumentType]


def _stamp_from_name(name: str) -> int:
    head = name.split("-", 1)[0]
    return int(head) if head.isdigit() else 0


def _reason_from_name(name: str) -> str:
    stem = name.removesuffix(".toml")
    parts = stem.split("-", 1)
    return parts[1] if len(parts) > 1 else "save"


def _read_versions(path: Path) -> list[Version]:
    try:
        raw = _decompress(path.read_bytes())
    except OSError:
        return []
    except Exception as e:
        log.debug("config history read failed (%s): %s", path, e)
        return []
    versions: list[Version] = []
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tar:
            for member in tar.getmembers():
                if not member.isfile() or not member.name.endswith(".toml"):
                    continue
                handle = tar.extractfile(member)
                if handle is None:
                    continue
                versions.append(
                    Version(
                        name=member.name,
                        stamp=_stamp_from_name(member.name),
                        reason=_reason_from_name(member.name),
                        data=handle.read(),
                    )
                )
    except Exception as e:
        log.debug("config history archive unreadable (%s): %s", path, e)
        return []
    versions.sort(key=lambda item: (item.stamp, item.name))
    return versions


def _write_versions(path: Path, versions: list[Version]) -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for version in versions:
            info = tarfile.TarInfo(name=version.name)
            info.size = len(version.data)
            info.mtime = version.stamp
            tar.addfile(info, io.BytesIO(version.data))
    xdg.write_atomic_bytes(path, _compress(buffer.getvalue()))


def _safe_reason(reason: str) -> str:
    text = _REASON_RE.sub("-", str(reason or "").strip().lower()).strip("-")
    return text or "save"


def snapshot(appid: str, reason: str = "save", data: bytes | None = None) -> bool:
    """Record the current config as a new version; False when unchanged.

    `data` lets callers pass bytes they already hold; otherwise the
    saved config file is read. A missing config is ignored.
    """
    appid = str(appid or "").strip()
    if not appid:
        return False
    if data is None:
        try:
            data = cfgmod.game_file(appid).read_bytes()
        except OSError:
            return False
    path = history_path(appid)
    versions = _read_versions(path)
    if versions and versions[-1].data == data:
        return False
    stamp = int(time.time())
    if versions and stamp <= versions[-1].stamp:
        stamp = versions[-1].stamp + 1
    safe_reason = _safe_reason(reason)
    name = f"{stamp}-{safe_reason}.toml"
    versions.append(Version(name=name, stamp=stamp, reason=safe_reason, data=data))
    if len(versions) > KEEP_VERSIONS:
        versions = versions[-KEEP_VERSIONS:]
    try:
        _write_versions(path, versions)
    except Exception as e:
        log.debug("config history write failed (%s): %s", path, e)
        return False
    return True


def list_versions(appid: str) -> list[dict[str, object]]:
    """Stored versions, newest first, for the history dialog."""
    return [
        {
            "name": version.name,
            "stamp": version.stamp,
            "when": datetime.datetime.fromtimestamp(version.stamp)
            .astimezone()
            .strftime("%Y-%m-%d %H:%M:%S"),
            "reason": version.reason,
            "bytes": len(version.data),
        }
        for version in reversed(_read_versions(history_path(str(appid or ""))))
    ]


def _find_version(appid: str, name: str) -> Version | None:
    for version in _read_versions(history_path(str(appid or ""))):
        if version.name == name:
            return version
    return None


def diff_version(appid: str, name: str) -> str:
    """Unified diff from the stored version to the current config."""
    version = _find_version(appid, name)
    if version is None:
        return ""
    old = version.data.decode("utf-8", errors="replace").splitlines()
    try:
        current_text = cfgmod.game_file(str(appid)).read_text(encoding="utf-8", errors="replace")
    except OSError:
        current_text = ""
    current = current_text.splitlines()
    return "\n".join(
        difflib.unified_diff(
            old, current, fromfile=f"version/{name}", tofile="current", lineterm=""
        )
    )


def restore(appid: str, name: str) -> str:
    """Write one stored version back; '' on success or an error message."""
    appid = str(appid or "").strip()
    if not appid:
        return "Game Not Found."
    version = _find_version(appid, name)
    if version is None:
        return "That Version No Longer Exists."
    snapshot(appid, "before-restore")
    try:
        xdg.write_atomic_bytes(cfgmod.game_file(appid), version.data)
    except OSError as e:
        return f"Could Not Restore the Version: {e}"
    return ""


def forget(appid: str) -> bool:
    """Delete one game's history archive; True when a file was removed."""
    try:
        history_path(str(appid or "")).unlink()
        return True
    except OSError:
        return False
