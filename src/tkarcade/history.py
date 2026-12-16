"""Session history parsed from the global launcher.log (tolerant reader)."""

# pyright: strict

from __future__ import annotations

import contextlib
import fcntl
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

_LINE_RE = re.compile(
    r"^(?P<stamp>\S+)\s+appid=(?P<appid>\S+)\s+exit=(?P<exit>-?\d+)"
    r"(?:\s+dur=(?P<dur>\d+))?\s+cmd=(?P<cmd>.*)$"
)
#: Keep the newest half when the global log passes this size.
MAX_LOG_BYTES = 2_000_000


@dataclass(frozen=True)
class Session:
    stamp: str
    appid: str
    exit: int
    duration: int | None
    cmd: str


@dataclass
class GameStats:
    appid: str
    last: str = ""
    runs: int = 0
    total_dur: int = 0
    fails: int = 0
    last_exit: int = 0  # most recent non-zero exit code


_PARSE_CACHE: dict[str, tuple[tuple[int, int, int], list[Session]]] = {}


def parse_log(path: Path | str) -> list[Session]:
    """Parse global log lines; skips malformed ones. Old lines lack dur=."""
    log = Path(path)
    try:
        st = log.stat()
        key = str(log)
        signature = (st.st_mtime_ns, st.st_size, st.st_ctime_ns)
        cached = _PARSE_CACHE.get(key)
        if cached is not None and cached[0] == signature:
            return list(cached[1])
    except OSError:
        return []
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []
    out: list[Session] = []
    for line in text.splitlines():
        match = _LINE_RE.match(line.strip())
        if not match:
            continue
        try:
            out.append(
                Session(
                    stamp=match.group("stamp"),
                    appid=match.group("appid"),
                    exit=int(match.group("exit")),
                    duration=int(match.group("dur")) if match.group("dur") is not None else None,
                    cmd=match.group("cmd"),
                )
            )
        except ValueError:
            continue
    if len(_PARSE_CACHE) >= 8:
        _PARSE_CACHE.clear()
    _PARSE_CACHE[str(log)] = (signature, out)
    return list(out)


@contextlib.contextmanager  # pyright: ignore[reportDeprecated]
def _locked(path: Path) -> Iterator[None]:
    """Serialize log appends and history rewrites across processes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + ".lock")
    with lock_path.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _append_raw(log: Path, line: str) -> None:
    with log.open("a", encoding="utf-8") as f:
        f.write(line)


def _trim_locked(log: Path) -> None:
    try:
        if log.stat().st_size <= MAX_LOG_BYTES:
            return
        data = log.read_bytes()
    except OSError:
        return
    tail = data[-(MAX_LOG_BYTES // 2) :]
    newline = tail.find(b"\n")
    if newline >= 0:
        tail = tail[newline + 1 :]
    _rewrite_log_bytes(log, tail)


def append_line(path: Path | str, line: str) -> None:
    """Append one session line under the shared history lock."""
    log = Path(path)
    with _locked(log):
        _append_raw(log, line)
        _trim_locked(log)


def clear_all(path: Path | str) -> None:
    """Truncate the session log atomically under the shared history lock."""
    log = Path(path)
    with _locked(log):
        _rewrite_log(log, "")


def _rewrite_log_bytes(path: Path, data: bytes) -> None:
    """Atomically rewrite the launcher log bytes (temp file + replace)."""
    fd, tmp = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent if path.parent.exists() else None
    )
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _rewrite_log(path: Path, text: str) -> None:
    """Atomically rewrite the launcher log as UTF-8 text."""
    _rewrite_log_bytes(path, text.encode("utf-8"))


def clear_appid(path: Path | str, appid: str) -> int:
    """Drop one game's lines from the launcher log. Returns lines removed.

    Matches the exact `appid=` token (`8` never catches `80`). Atomic
    rewrite; missing file counts as zero.
    """
    log = Path(path)
    with _locked(log):
        try:
            text = log.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return 0
        token = re.compile(rf"(?:^|\s)appid={re.escape(appid)}(?=\s|$)")
        kept = [line for line in text.splitlines(keepends=True) if not token.search(line)]
        removed = len(text.splitlines()) - len(kept)
        if not removed:
            return 0
        _rewrite_log(log, "".join(kept))
        return removed


def rename_appid(path: Path | str, old: str, new: str) -> int:
    """Rewrite one game's `appid=` token in the launcher log.

    Historical lines follow the renamed game instead of becoming orphans
    in the stats. Atomic rewrite like `clear_appid`; returns lines changed.
    """
    log = Path(path)
    with _locked(log):
        try:
            text = log.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return 0
        token = re.compile(rf"(?m)(?P<lead>(?:^|\s)appid=){re.escape(old)}(?=\s|$)")
        updated, changed = token.subn(lambda m: f"{m.group('lead')}{new}", text)
        if not changed:
            return 0
        _rewrite_log(log, updated)
        return changed


def summarize(sessions: list[Session]) -> dict[str, GameStats]:
    """Aggregate sessions per game (unknown durations count as 0)."""
    stats: dict[str, GameStats] = {}
    for s in sessions:
        entry = stats.setdefault(s.appid, GameStats(appid=s.appid))
        entry.last = max(entry.last, s.stamp)
        entry.runs += 1
        entry.total_dur += s.duration or 0
        if s.exit != 0:
            entry.fails += 1
            entry.last_exit = s.exit
    return stats
