# Exporting artwork

Status: landed (2026-12-04).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

The Export tarball carried games, profiles, defaults, preferences, the
category store and the tag store, but no artwork. Moving to another
machine or restoring a backup meant re-downloading every cover, icon,
banner and background, and the picked manual images were lost.

## Decision

1. `export_configs(dest, include_artwork=False)` gains an optional
   artwork pass. The GUI's Export asks with an **Include Artwork**
   checkbox, off by default; the CLI `--export` stays configs-only.
2. The artwork pass writes everything `artwork.cache_files(appid)`
   already returns for every configured game: the cached grids, the
   sidecar manifest (provider and resolved provider ids), the icon
   extracted from the executable and the manual artwork slots. Files go
   under `cache/grids/…` and `cache/artwork/<game>/…`.
3. Import restores `cache/` members into the artwork cache directory,
   not the config directory. Only `cache/grids/<file>` and
   `cache/artwork/<game>/<file>` are accepted; absolute paths, `..` and
   extra directory levels are ignored, and `tarfile` extracts with
   `filter="data"`.
4. A game removed from the library takes no art into the archive (the
   file list comes from the configured AppIDs), and an existing cache
   file is overwritten on import.
5. The archive grows with the number of games and their image sizes;
   the dialog says so, and the default keeps a quick configs-only
   backup.

## Why

- A backup that silently drops the user's picked artwork is not a
  backup; the option is explicit because the archive can be large and
  most config restores do not need the images.
- Reusing `cache_files()` keeps Clear, the re-encode pass and Export
  agreeing on what belongs to a game.
- Writing `cache/` entries to the cache root keeps the config directory
  free of image files and lets the normal artwork resolution pick them
  up after the refresh.

## Rejected alternatives

- **Always include artwork.** Turns a small config backup into a large
  transfer without asking.
- **A second tarball inside the first.** Adds a format the importer
  would have to detect; one flat `cache/` prefix is enough.
- **A CLI flag for artwork.** The GUI asks the question; the CLI keeps
  its documented configs-only contract until a real need appears.
