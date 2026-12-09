# Per-game links

Status: landed (2026-12-09).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

A game had nowhere to keep its web pages: the Steam store page, the
VNDB or IGDB entry, or the user's own wiki and homepage links. Playnite
keeps a dedicated Links list per game, filled from metadata and edited
by hand; TKArcade's metadata had no URL field at all.

## Decision

`[metadata] links` holds rows of `{name, url}` inline tables, cleaned
on load and save by `clean_links` (url-less rows dropped, duplicate
urls dropped keeping the first, an empty name falls back to the host).

A provider download proposes its page as a candidate link — the Steam
store page from the resolved AppID, `vndb.org/<id>` and
`igdb.com/games/<slug>` — and the fill appends only urls the game does
not carry yet. Manual rows are never removed or rewritten, which is
why links take no lock and no preview row in v1: the merge is additive
and deduplicated by url, unlike the fill-empty list fields of
`decisions/metadata-merge.md` §5. SteamGridDB proposes none (it has no
canonical per-game page url).

The game dialog's Details tab carries a Links section (below
Information): name/url rows with add and remove, and an open button
per row that only fires for `http`/`https` urls through the default
browser. The template (defaults editor) never carries links, like the
notes.
