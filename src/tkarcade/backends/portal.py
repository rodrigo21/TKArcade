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
from urllib.parse import unquote, urlparse

log = logging.getLogger("tkarcade.portal")

_DESKTOP = ("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop")
_REQUEST_IFACE = "org.freedesktop.portal.Request"


def _unwrap(value):
    """Unwrap a jeepney variant (sig, value) pair, else pass through."""
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[0], str):
        return value[1]
    return value


def _file_from_uris(uris) -> str:
    for uri in uris or []:
        parsed = urlparse(str(uri))
        if parsed.scheme == "file" and parsed.path:
            return unquote(parsed.path)
    return ""


def pick_file(
    title: str = "Pick a file",
    accept_label: str = "Open",
    timeout: float = 600.0,
    start_dir: str = "",
    _open=None,
) -> str:
    """Show the desktop-native file dialog. Returns a path, or ''."""
    options = {}
    if start_dir:
        options["current_folder"] = ("ay", os.fsencode(start_dir))
    return _run_pick("OpenFile", title, accept_label, options, timeout, _open)


def pick_dir(
    title: str = "Pick a folder",
    accept_label: str = "Select",
    timeout: float = 600.0,
    _open=None,
) -> str:
    """Show the desktop-native folder dialog. Returns a path, or ''."""
    return _run_pick("OpenFile", title, accept_label, {"directory": ("b", True)}, timeout, _open)


def pick_save_file(
    title: str = "Save file",
    accept_label: str = "Save",
    filename: str = "",
    timeout: float = 600.0,
    _open=None,
) -> str:
    """Show the desktop-native save dialog. Returns a path, or ''."""
    extra = {"current_name": ("s", filename)} if filename else {}
    return _run_pick("SaveFile", title, accept_label, extra, timeout, _open)


def _run_pick(method, title, accept_label, extra_options, timeout, _open) -> str:
    from jeepney.io.blocking import open_dbus_connection

    opener = _open or open_dbus_connection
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


def _unique_bus_name(conn, bus, new_method_call) -> str:
    """The connection's unique name (asking the bus for it when absent)."""
    # open_dbus_connection already said Hello: the name is on the conn.
    unique = (getattr(conn, "unique_name", "") or "").lstrip(":").replace(".", "_")
    if unique:
        return unique
    log.debug("portal: saying Hello")
    hello = conn.send_and_get_reply(new_method_call(bus, "Hello"), timeout=10)
    return (hello.body[0] if hello.body else "").lstrip(":").replace(".", "_")


def _request_handle(conn, portal, method, title, options, new_method_call, message_type) -> str:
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


def _await_response(conn, req_path, timeout, message_type) -> str:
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
            response, results = msg.body[0], msg.body[1] if len(msg.body) > 1 else {}
            if int(response) != 0:
                return ""  # user cancelled (or portal gave up)
            return _file_from_uris(_unwrap(results.get("uris")))


def _pick_via(conn, method, title, accept_label, extra_options, timeout) -> str:
    from jeepney import DBusAddress, MessageType, new_method_call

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
    options = {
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
