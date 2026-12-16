"""pre/post hook execution (option B: executable + args, optional shell)."""

# pyright: strict

from __future__ import annotations

import logging
import os
import shlex
import signal
import subprocess

log = logging.getLogger("tkarcade.prepost")


def _stop_group(proc: subprocess.Popen[bytes]) -> None:
    """Stop a timed-out hook and every child in its process group."""
    for sig, wait_s in ((signal.SIGTERM, 2.0), (signal.SIGKILL, 1.0)):
        try:
            os.killpg(proc.pid, sig)
        except OSError:
            pass
        try:
            proc.wait(timeout=wait_s)
            return
        except subprocess.TimeoutExpired:
            continue


def build_cmd(command: str, args: list[str], run_in_shell: bool) -> list[str] | str:
    if not command:
        return [] if not run_in_shell else ""
    if run_in_shell:
        extra = " ".join(shlex.quote(a) for a in (args or []))
        return f"{command} {extra}".strip()
    return [os.path.expanduser(command), *(args or [])]


def run_hook(
    name: str,
    command: str,
    args: list[str],
    timeout: int = 60,
    run_in_shell: bool = False,
    extra_env: dict[str, str] | None = None,
) -> int:
    """Run a hook blocking. Returns exit code, -1 if skipped, -2 on timeout/error."""
    if not (command or "").strip():
        return -1
    cmd = build_cmd(command, args or [], run_in_shell)
    log.info("%s hook: %r", name, cmd)
    env = dict(os.environ)
    if extra_env:
        env.update({k: str(v) for k, v in extra_env.items()})
    try:
        proc = subprocess.Popen(
            cmd,
            shell=isinstance(cmd, str),
            env=env,
            start_new_session=True,
        )
    except FileNotFoundError:
        log.error("%s hook not found: %r", name, cmd)
        return -2
    except Exception as e:
        log.error("%s hook failed: %s", name, e)
        return -2
    try:
        code = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        log.error("%s hook timed out after %ss", name, timeout)
        _stop_group(proc)
        return -2
    except Exception as e:
        log.error("%s hook failed: %s", name, e)
        _stop_group(proc)
        return -2
    except BaseException:
        _stop_group(proc)
        raise
    log.info("%s hook exit=%s", name, code)
    return code
