# Hidden games in the library

Status: landed (2026-12-22).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

Players want completed, parked or otherwise unwanted games out of the
library without uninstalling them, deleting their config, prefix or art,
or losing the ability to launch them from Steam, a shortcut or the CLI.
Lutris offers a per-game hidden state and a way to show hidden games
again; the library needs the same non-destructive toggle for comparing
or temporarily revealing them.

## Decision

1. Per-game state is `[general] hidden = false/true` in the game config.
   It is additive and needs no `config_version` bump; old configs load
   as visible. Profiles and `defaults.toml` drop it, `diff_vs_defaults`
   ignores it, `clone_game` writes `hidden = false` at the destination,
   and Reset to Global Defaults preserves the live hidden flag. Export
   and import carry it with the game's config.
2. The global view choice is `[ui] hidden_games_mode` with three values:
   `hide` (default), `separate`, `only`. The hamburger menu's
   **Hidden Games** submenu offers **Don't Show**, **Show Hidden Last**
   and **Only Hidden** as mutually exclusive choices.
3. `GameListModel` filters configured games by the mode at refresh:
   - `hide`: hidden games are absent from the library views and from
     every GUI surface that reads the model rows or checks visibility:
     counts, Origins, filters/search, Ctrl+K, selection and context
     actions, Validate All, Remove Uninstalled, History and the tray's
     Recent Games.
   - `separate`: visible games sort first and hidden games sort at the
     end; sorting direction never mixes the two groups.
   - `only`: only hidden games appear, in the normal order and sorting;
     visible games leave every same GUI surface as in `hide`.
4. In `separate` mode a non-game **Hidden Games (N)** section header
   appears above the hidden group in both list and cards views when at
   least one hidden game matches the filters. It is a full-width tinted
   band with divider hairlines, an eye-off icon and the hidden count;
   list row numbers keep counting real games across the header. Hidden
   rows and cards in this mixed view are visually muted (row wash and
   dimmed content), with a eye-off badge (icon only) in the list and on each
   card so the state is readable without relying on color alone. A
   view-only `GameViewRowsModel` in `filter.py` exposes synthetic rows to
   QML: a non-selectable header row in the list, alignment fillers in the
   card grid and a full-width header band above the hidden cards.
   Synthetic rows never carry an AppID or enter `GameFilterModel`;
   selection, keyboard navigation and actions skip them. In `only` mode
   all games are hidden, so the header stays out and rows/cards keep full
   contrast with the badge; with no hidden games, the list and cards
   show the empty state **No Hidden Games** with a hint to hide a game
   from its context menu or Details. The Add Game and Import buttons stay
   out of that empty state.
5. Hidden rows carry the `gameHidden` role and show an eye-off marker in
   the list name cell, card and info-panel header. The game can still be
   played/edited normally when shown; launching never checks the flag.
6. A game is hidden or unhidden by right-click **Hide Game** / **Unhide
   Game** (singular/plural for the selection, both offered for mixed
   selections) or by the Details checkbox **Hidden from the Library** in
   the game settings window (draft state, Save writes it). The checkbox
   is hidden in Defaults/Profiles.
7. CLI, launch via Steam/desktop/`--game-id`, validation by CLI,
   export/import and config files keep seeing hidden games unchanged.
   Hiding never stops a running game, moves or deletes files; hidden
   global category/tag names may remain in their stores with zero counts
   as after a removal.

## Rejected alternatives

- **Deleting or moving hidden games to the trash.** Destructive and
  unrelated to visibility; the Removed Games workflow is separate.
- **A preferences tab checkbox only.** Hidden games are a per-game
  context action; the menu submenu is the quick view toggle.
- **Fake header rows in `GameFilterModel`.** They would leak placeholder
  AppIDs into filtering, selection, sorting and Python slot callers; the
  synthetic rows stay in the view-only adapter between the proxy and QML.
- **A mixed normal-order `Show Together` mode.** The maintainer asked
  the middle menu choice to match the old separate grouped view with its
  header; **Only Hidden** remains the hidden-only switch.
- **A separate window for hidden games.** The maintainer wanted the
  modes in the same library window.
