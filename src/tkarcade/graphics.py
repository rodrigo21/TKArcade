"""Graphics layers (DXVK / vkd3d-proton) for local Wine prefixes.

Installing copies the version's DLLs into the prefix and records exactly
what was copied in ``<prefix>/tkarcade-graphics.json``; removing only
deletes those recorded files. Switching layers never deletes anything:
each layer is selected per launch through ``WINEDLLOVERRIDES`` ("n,b"
prefers the copied DLL, "b" forces Wine's own implementation). DXVK and
vkd3d-proton cover different Direct3D versions, so both can be enabled.

Stdlib only: the launcher installs the layer at launch.
"""

# pyright: strict

from __future__ import annotations

import filecmp
import json
import shutil
from pathlib import Path
from typing import cast

from . import runtimes

MARKER = "tkarcade-graphics.json"
MARKER_VERSION = 1

#: WINEDLLOVERRIDES fragments. DXVK and vkd3d-proton cover different
#: Direct3D versions, so a prefix can run both; anything not enabled is
#: forced to the builtin DLL so a layer copied earlier stops winning.
_BUILTIN = "d3d9,d3d10core,d3d11,d3d12,dxgi=b"
_DXVK = "d3d9,d3d10core,d3d11,dxgi=n,b"
_VKD3D = "d3d12=n,b"


def overrides(dxvk: bool = False, vkd3d: str = "") -> str:
    """WINEDLLOVERRIDES value for the enabled layers.

    ``vkd3d`` is "" (Wine builtin), "proton" (vkd3d-proton) or "wine"
    (forced builtin, same effect as "" but explicit).
    """
    if not dxvk and vkd3d != "proton":
        return _BUILTIN
    parts = [_DXVK if dxvk else "d3d9,d3d10core,d3d11,dxgi=b"]
    parts.append(_VKD3D if vkd3d == "proton" else "d3d12=b")
    return ";".join(parts)


def enabled_kinds(dxvk: bool, vkd3d: str) -> list[str]:
    """Layer kinds that must be copied into the prefix for this setting."""
    kinds: list[str] = []
    if dxvk:
        kinds.append("dxvk")
    if vkd3d == "proton":
        kinds.append("vkd3d")
    return kinds


def marker_path(prefix: Path) -> Path:
    return Path(prefix) / MARKER


def read_marker(prefix: Path) -> dict[str, object]:
    """Marker document, or {} when missing/unreadable (never raises)."""
    try:
        data = json.loads(marker_path(prefix).read_text(encoding="utf-8"))
    except Exception:
        return {}
    return cast("dict[str, object]", data) if isinstance(data, dict) else {}


def _write_marker(prefix: Path, data: dict[str, object]) -> None:
    marker_path(prefix).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _safe_dest(prefix: Path, rel: str) -> Path | None:
    """Only accept recorded DLLs inside drive_c/windows/{system32,syswow64}."""
    parts = Path(rel).parts
    if len(parts) != 4 or parts[0] != "drive_c" or parts[1] != "windows":
        return None
    if parts[2] not in ("system32", "syswow64") or not parts[3].lower().endswith(".dll"):
        return None
    if any(p in ("", ".", "..") for p in parts):
        return None
    return Path(prefix) / rel


def selected_version(layer: str, prefs: object, version: str = "") -> str:
    """The game's version, else the layer default ("" = newest installed)."""
    text = str(version or "").strip()
    if text:
        return text
    return str(getattr(prefs, f"{layer}_default", "") or "").strip()


def installed(prefix: Path) -> dict[str, str]:
    """Layer key -> installed version name, from the marker."""
    layers_obj = read_marker(prefix).get("layers", {})
    layers = cast("dict[str, object]", layers_obj) if isinstance(layers_obj, dict) else {}
    out: dict[str, str] = {}
    for key, entry in layers.items():
        if isinstance(entry, dict):
            out[str(key)] = str(cast("dict[str, object]", entry).get("version", ""))
    return out


def _find_version(
    kind: str, prefs: object, version: str
) -> tuple[str, runtimes.GraphicsVersion | None]:
    """(name tried, version found); only the layer default falls back."""
    game = str(version or "").strip()
    selected = game or selected_version(kind, prefs)
    found = runtimes.pick_graphics(kind, selected)
    if found is None and not game and selected:
        # The layer default vanished: fall back to the newest installed. A
        # version the game pinned stays missing and warns.
        selected = ""
        found = runtimes.pick_graphics(kind)
    return selected, found


def install(prefix: Path, layer: str, prefs: object, version: str = "") -> tuple[bool, list[str]]:
    """Copy the selected version of `layer` into the prefix (idempotent).

    Empty `version` picks the newest installed one. Returns (ok, warnings).
    Failure never aborts the launch: the launcher falls back to the builtin
    DLLs and reports the warning.
    """
    kind = layer if layer in runtimes.GRAPHICS_DLLS else ""
    if not kind:
        return True, []
    selected, found = _find_version(kind, prefs, version)
    if found is None:
        label = "DXVK" if kind == "dxvk" else "vkd3d-proton"
        if selected:
            return False, [
                f"{label} version {selected!r} not found; check the {label} versions in Preferences"
            ]
        return False, [
            f"{label} layer enabled but no version found; manage the {label} versions in Preferences"
        ]
    files = found.files()
    if not files:
        return False, [f"{kind}: version {found.name} has no DLLs for this prefix"]
    copied: list[str] = []
    for src, target in files:
        dest_dir = Path(prefix) / "drive_c" / "windows" / target
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        try:
            # Size first: an unchanged DLL is the usual case. The compare
            # streams both files instead of holding them in memory.
            same = (
                dest.is_file()
                and dest.stat().st_size == src.stat().st_size
                and filecmp.cmp(src, dest, shallow=False)
            )
            if not same:
                shutil.copyfile(src, dest)
        except OSError as e:
            return False, [f"{kind}: could not install {src.name}: {e}"]
        copied.append(dest.relative_to(prefix).as_posix())
    marker: dict[str, object] = read_marker(prefix)
    raw_layers = marker.get("layers")
    layers: dict[str, object] = (
        cast("dict[str, object]", raw_layers) if isinstance(raw_layers, dict) else {}
    )
    raw_previous = layers.get(kind)
    previous: dict[str, object] = (
        cast("dict[str, object]", raw_previous) if isinstance(raw_previous, dict) else {}
    )
    old_files: set[str] = {
        str(rel) for rel in cast("list[object]", previous.get("files", []) or [])
    }
    layers[kind] = {"version": found.name, "files": sorted(old_files | set(copied))}
    marker: dict[str, object] = {"version": MARKER_VERSION, "layers": layers}
    try:
        _write_marker(prefix, marker)
    except OSError as e:
        return False, [f"{kind}: layer installed but the marker could not be written: {e}"]
    return True, []


def uninstall(prefix: Path, kind: str = "") -> tuple[int, list[str]]:
    """Remove the files TKArcade copied for one layer ("" = every layer).

    Only paths recorded in the marker and inside drive_c/windows are
    touched; anything else in the prefix is left alone.
    """
    marker: dict[str, object] = read_marker(prefix)
    raw_layers = marker.get("layers")
    layers: dict[str, object] = (
        cast("dict[str, object]", raw_layers) if isinstance(raw_layers, dict) else {}
    )
    keys = [kind] if kind else list(layers)
    removed = 0
    warnings: list[str] = []
    for key in keys:
        raw_entry = layers.get(key)
        entry: dict[str, object] = (
            cast("dict[str, object]", raw_entry) if isinstance(raw_entry, dict) else {}
        )
        for rel in cast("list[object]", entry.get("files", []) or []):
            dest = _safe_dest(prefix, str(rel))
            if dest is None:
                warnings.append(f"ignored unsafe marker path: {rel!r}")
                continue
            try:
                if dest.is_file():
                    dest.unlink()
                    removed += 1
            except OSError as e:
                warnings.append(f"could not remove {dest}: {e}")
        layers.pop(key, None)
    try:
        if layers:
            _write_marker(prefix, {"version": MARKER_VERSION, "layers": layers})
        else:
            marker_path(prefix).unlink(missing_ok=True)
    except OSError as e:
        warnings.append(f"could not update the graphics marker: {e}")
    return removed, warnings


def _preview_layer(kind: str, prefs: object, version: str) -> tuple[bool, list[str]]:
    """Whether a layer would install and its warning, without writing."""
    selected, found = _find_version(kind, prefs, version)
    if found is not None and found.files():
        return True, []
    label = "DXVK" if kind == "dxvk" else "vkd3d-proton"
    if found is not None:
        return False, [f"{kind}: version {found.name} has no DLLs for this prefix"]
    if selected:
        return False, [
            f"{label} version {selected!r} not found; check the {label} versions in Preferences"
        ]
    return False, [
        f"{label} layer enabled but no version found; manage the {label} versions in Preferences"
    ]


def launch_env(
    prefix: Path,
    dxvk: bool,
    vkd3d: str,
    prefs: object,
    dxvk_version: str = "",
    vkd3d_version: str = "",
    prepare: bool = True,
) -> tuple[dict[str, str], list[str]]:
    """Environment for the enabled layers, installing them first.

    With ``prepare=False`` the same env/warnings are computed without
    writing anything into the prefix (Preview Launch / --dry-run).
    All layers off: no overrides unless a previous install left a marker
    (then force the builtin DLLs so the old layer stops winning). A layer
    whose version is missing falls back for its own Direct3D versions.
    """
    prefix = Path(prefix)
    effective_dxvk = bool(dxvk)
    effective_vkd3d = vkd3d if vkd3d in ("proton", "wine") else ""
    attempted = effective_dxvk or effective_vkd3d == "proton"
    warnings: list[str] = []
    for kind, wanted, version in (
        ("dxvk", effective_dxvk, dxvk_version),
        ("vkd3d", effective_vkd3d == "proton", vkd3d_version),
    ):
        if not wanted:
            continue
        if prepare:
            ok, w = install(prefix, kind, prefs, version)
        else:
            ok, w = _preview_layer(kind, prefs, version)
        warnings += w
        if kind == "dxvk":
            effective_dxvk = ok
        elif not ok:
            effective_vkd3d = ""
    if effective_vkd3d != "wine" and not attempted and not marker_path(prefix).is_file():
        return {}, warnings
    return {"WINEDLLOVERRIDES": overrides(effective_dxvk, effective_vkd3d)}, warnings
