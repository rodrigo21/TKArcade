"""Session history parsed from the global launcher.log (tolerant reader)."""

# pyright: strict

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

_LINE_RE = re.compile(
    r"^(?P<stamp>\S+)\s+appid=(?P<appid>\S+)\s+exit=(?P<exit>-?\d+)"
    r"(?:\s+dur=(?P<dur>\d+))?\s+cmd=(?P<cmd>.*)$"
)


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


def parse_log(path: Path | str) -> list[Session]:
    """Parse global log lines; skips malformed ones. Old lines lack dur=."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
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
    return out


def _rewrite_log(path: Path, text: str) -> None:
    """Atomically rewrite the launcher log (temp file + replace)."""
    fd, tmp = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent if path.parent.exists() else None
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def clear_appid(path: Path | str, appid: str) -> int:
    """Drop one game's lines from the launcher log. Returns lines removed.

    Matches the exact `appid=` token (`8` never catches `80`). Atomic
    rewrite; missing file counts as zero.
    """
    log = Path(path)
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
