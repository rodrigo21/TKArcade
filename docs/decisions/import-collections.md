# Import Collections

Landing record (2026-12-18). Describes the state when this landed; current
behaviour lives in `GUIDE.md` and `CHANGELOG.md`.

## Decision

**Import Collections…** in the hamburger menu, Views popover and Ctrl+K
adds Steam and itch.io collections as **Views filters**, stored in
`$XDG_CONFIG_HOME/tkarcade/collections.toml`. Both sources are read-only:
Steam reads legacy tags and collection records from every profile's
`userdata/<id>/7/remote/sharedconfig.vdf` (also the older
`config/sharedconfig.vdf`); itch.io reads `collections` and
`collection_games` from `butler.db`. Only source collections with a
configured matching game that are not imported yet are listed; Import
only adds or refreshes the checked ones.

The store keeps the source AppIDs / itch game IDs; configured games are
resolved dynamically against `steam-<appid>` and `[store] kind/id`, so a
game added or renamed later still matches without reimporting. Opening
the Views popover syncs imported entries from the sources (a missing or
locked source keeps the saved snapshot); each row also has a ↻ refresh
button and a × remove button. Imported collections never become
categories or tags, never appear in the sidebar and never edit game
configs. Views applies one collection as a filter; saved smart views can
store the active collection key, and Ctrl+K lists `Collection: <name>`.
