"""Shared helpers for the kirigami model test files."""

import time

from tkarcade import config as C


def _model(qgui_app):
    from tkarcade.gui.model import GameListModel

    return GameListModel()


def _rows(model):
    return [
        (
            model.data(model.index(i, 0), model.IdRole),
            model.data(model.index(i, 0), model.NameRole),
            model.data(model.index(i, 0), model.OriginRole),
            model.data(model.index(i, 0), model.PlayedRole),
            model.data(model.index(i, 0), model.TierRole),
        )
        for i in range(model.rowCount())
    ]


def _filtered(qgui_app, appids=("steam-213", "local-doom")):
    from tkarcade.gui.filter import GameFilterModel
    from tkarcade.gui.model import GameListModel

    for appid in appids:
        cfg = C.GameConfig()
        cfg.general.appid = appid
        if appid == "local-doom":
            cfg.general.name = "Doom"
        C.save(cfg)
    source = GameListModel()
    proxy = GameFilterModel()
    proxy.setSourceModel(source)
    return proxy


def _png_payload(width=4, height=4):
    """A real PNG the Qt decoder accepts, for the artwork pipeline."""
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage

    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(0xFF3366AA)
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(out, "PNG")
    return bytes(out.data())


def _artwork_events(model):
    """Collect `artworkStored` outcomes; connect before starting the work."""
    seen = []
    model.artworkStored.connect(lambda appid, kind, error: seen.append((appid, kind, error)))
    return seen


def _wait_events(app, seen, expected=1):
    for _ in range(200):
        if len(seen) >= expected:
            break
        app.processEvents()
        time.sleep(0.02)
    return seen


def _ico_payload(sizes=(16, 64)):
    """A multi-size ICO whose frames are PNGs, like Windows icons."""
    import struct

    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage

    frames = []
    for size in sizes:
        image = QImage(size, size, QImage.Format.Format_ARGB32)
        image.fill(0xFFAA3366)
        out = QBuffer()
        out.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(out, "PNG")
        frames.append((size, bytes(out.data())))
    head = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = b""
    blobs = b""
    for size, data in frames:
        side = 0 if size == 256 else size
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    return head + entries + blobs


def _fake_threads(monkeypatch):
    from tkarcade.gui import model as M

    class FakeThread:
        def __init__(self, target=None, args=(), **kwargs):
            self._target = target
            self._args = args

        def start(self):
            self._target(*self._args)

    monkeypatch.setattr(M.threading, "Thread", FakeThread)
