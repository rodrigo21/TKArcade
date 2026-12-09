# pyright: strict
"""Native file picker via xdg-desktop-portal (one per desktop, no QtWidgets).

Uses the desktop's own file dialog (portal-kde, portal-gtk, ...) over
D-Bus with jeepney blocking I/O. Anything failing (no bus, no portal,
cancel) yields "" so callers fall back to typed paths.
"""

from __future__ import annotations

import logging
import os
import random
import time
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import unquote, urlparse

if TYPE_CHECKING:
    from collections.abc import Callable

log = logging.getLogger("tkarcade.portal")

_DESKTOP = ("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop")
_REQUEST_IFACE = "org.freedesktop.portal.Request"


def _unwrap(value: object) -> Any:
    """Unwrap a jeepney variant (sig, value) pair, else pass through."""
    if not isinstance(value, tuple):
        return value
    items: list[object] = list(cast("tuple[object, ...]", value))
    if len(items) == 2 and isinstance(items[0], str):
        return items[1]
    return cast("Any", value)


def _file_from_uris(uris: object) -> str:
    items: list[object] = cast("list[object]", uris) if isinstance(uris, list) else []
    for uri in items:
        parsed = urlparse(str(uri))
        if parsed.scheme == "file" and parsed.path:
            return unquote(parsed.path)
    return ""


def pick_file(
    title: str = "Pick a file",
    accept_label: str = "Open",
    timeout: float = 600.0,
    start_dir: str = "",
    _open: Callable[..., Any] | None = None,
) -> str:
    """Show the desktop-native file dialog. Returns a path, or ''."""
    options: dict[str, object] = {}
    if start_dir:
        options["current_folder"] = ("ay", os.fsencode(start_dir))
    return _run_pick("OpenFile", title, accept_label, options, timeout, _open)


def pick_dir(
    title: str = "Pick a folder",
    accept_label: str = "Select",
    timeout: float = 600.0,
    _open: Callable[..., Any] | None = None,
) -> str:
    """Show the desktop-native folder dialog. Returns a path, or ''."""
    return _run_pick("OpenFile", title, accept_label, {"directory": ("b", True)}, timeout, _open)


def pick_save_file(
    title: str = "Save file",
    accept_label: str = "Save",
    filename: str = "",
    timeout: float = 600.0,
    _open: Callable[..., Any] | None = None,
) -> str:
    """Show the desktop-native save dialog. Returns a path, or ''."""
    extra: dict[str, object] = {"current_name": ("s", filename)} if filename else {}
    return _run_pick("SaveFile", title, accept_label, extra, timeout, _open)


def _run_pick(
    method: str,
    title: str,
    accept_label: str,
    extra_options: dict[str, object],
    timeout: float,
    _open: Callable[..., Any] | None,
) -> str:
    from jeepney.io.blocking import open_dbus_connection  # pyright: ignore[reportMissingTypeStubs]

    opener: Callable[..., Any] = _open or cast("Callable[..., Any]", open_dbus_connection)
    try:
        conn = opener()
    except Exception as e:
        log.debug("portal: no bus: %s", e)
        return ""
    try:
        return _pick_via(conn, method, title, accept_label, extra_options, timeout)
    except Exception as e:
        log.debug("portal: pick failed: %s", e)
        return ""
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _unique_bus_name(conn: Any, bus: Any, new_method_call: Callable[..., Any]) -> str:
    """The connection's unique name (asking the bus for it when absent)."""
    # open_dbus_connection already said Hello: the name is on the conn.
    unique = (getattr(conn, "unique_name", "") or "").lstrip(":").replace(".", "_")
    if unique:
        return unique
    log.debug("portal: saying Hello")
    hello = conn.send_and_get_reply(new_method_call(bus, "Hello"), timeout=10)
    return (hello.body[0] if hello.body else "").lstrip(":").replace(".", "_")


def _request_handle(
    conn: Any,
    portal: Any,
    method: str,
    title: str,
    options: dict[str, object],
    new_method_call: Callable[..., Any],
    message_type: Any,
) -> str:
    """Send the FileChooser call; return its request handle ("" on error)."""
    reply = conn.send_and_get_reply(
        new_method_call(portal, method, "ssa{sv}", ("", title, options)),
        timeout=30,
    )
    if reply.header.message_type == message_type.error:
        log.warning("portal: %s failed: %s", method, reply.body)
        return ""
    handle = reply.body[0] if reply.body else ""
    if not handle or not str(handle).startswith("/"):
        log.warning("portal: bad %s handle: %r", method, handle)
        return ""
    return handle


def _await_response(conn: Any, req_path: str, timeout: float, message_type: Any) -> str:
    """Wait for the portal Response signal; return the picked path or ""."""
    deadline = time.monotonic() + max(timeout, 1.0)
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return ""
        msg = conn.receive(timeout=remaining)
        if msg is None:
            return ""
        fields = msg.header.fields
        if (
            msg.header.message_type == message_type.signal
            and fields.get(1, "") == req_path
            and fields.get(3, "") == "Response"
            and msg.body
        ):
            response = msg.body[0]
            results_obj: object = msg.body[1] if len(msg.body) > 1 else {}
            results = (
                cast("dict[str, object]", results_obj) if isinstance(results_obj, dict) else {}
            )
            if int(response) != 0:
                return ""  # user cancelled (or portal gave up)
            return _file_from_uris(_unwrap(results.get("uris")))


def _pick_via(
    conn: Any,
    method: str,
    title: str,
    accept_label: str,
    extra_options: dict[str, object],
    timeout: float,
) -> str:
    from jeepney import DBusAddress, MessageType, new_method_call  # pyright: ignore[reportMissingTypeStubs,reportUnknownVariableType]

    new_method_call: Callable[..., Any] = new_method_call  # pyright: ignore[reportUnknownVariableType]

    bus = DBusAddress("/org/freedesktop/DBus", "org.freedesktop.DBus", "org.freedesktop.DBus")
    unique = _unique_bus_name(conn, bus, new_method_call)
    if not unique:
        return ""
    token = f"tkarcade{random.randrange(1 << 30)}"
    req_path = f"/org/freedesktop/portal/desktop/request/{unique}/{token}"
    match = f"type='signal',interface='{_REQUEST_IFACE}',member='Response',path='{req_path}'"
    log.debug("portal: AddMatch %s", req_path)
    conn.send_and_get_reply(new_method_call(bus, "AddMatch", "s", (match,)), timeout=10)

    # NB: the bus NAME is ...portal.Desktop, but OpenFile/SaveFile live on
    # the FileChooser interface of the same object (wrong interface yields
    # a D-Bus error whose text must never be mistaken for a handle).
    portal = DBusAddress(_DESKTOP[1], _DESKTOP[0], "org.freedesktop.portal.FileChooser")
    options: dict[str, object] = {
        "handle_token": ("s", token),
        "accept_label": ("s", accept_label),
        "modal": ("b", True),
    }
    options.update(extra_options)
    log.debug("portal: %s %r", method, title)
    handle = _request_handle(conn, portal, method, title, options, new_method_call, MessageType)
    if not handle:
        return ""
    # The reply handle is the request path (spec); trust it over our guess.
    log.debug("portal: waiting for Response on %s", handle)
    return _await_response(conn, handle, timeout, MessageType)
