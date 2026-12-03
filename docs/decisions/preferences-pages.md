# Preferences pages

Status: landed (2026-12-03).

Landing record: describes the state when it landed; current behaviour
lives in `README.md`/`CHANGELOG.md` (see `docs/README.md`).

## Problem

The three tabs (Interface, Artwork, Runtime) had grown into mixed
pages: Interface held the launch preview, the library appearance, the
language and the tray rows; Artwork hid the provider keys below the
stored-image settings; Runtime was one untitled section with the prefix
base, Wine, Proton, DXVK, vkd3d-proton and the download mirror. Every
setting was found by scrolling, and the tab labels no longer described
their contents.

## Decision

1. The window has five tabs with a shared Save/Cancel footer:
   **General** (Language and Game Dialogs sections), **Library**
   (hover preview, backdrop, its visibility, bold text), **Artwork**
   (source and explicit-art filter, API Keys, stored images),
   **Runtime** (sections Prefix, Wine & Proton, Graphics Layers,
   Downloads) and **Tray** (the tray switch and its dependent rows).
2. General is the first tab; the selected tab stays while the window
   is open, as before.
3. The window keeps its 30-grid-unit minimum width and 34-grid-unit
   default (30 grid units tall, 24 minimum), so the forms do not
   reflow and the five labels fit the bar.
4. API Keys follows the artwork source on the same tab, so the
   provider that needs a credential shows its key next to it.
5. No config key, save path or value changes: the dialog still loads
   and saves the whole `[ui]` preference set at once.

## Why

- One home per concern: the language is not a library-appearance
  setting, and the tray rows only matter once the tray is enabled.
- The Runtime split keeps each decision next to its action: the prefix
  base near its concept, each build list near its Manage button, and
  the download mirror under the archive downloads it serves.
- Five short pages fit without scrolling on the default window, and
  the grouping survives translated labels better than one long page.

## Behaviour today

- The window is a `Window` with a `TabBar` (`prefsTabs`) driving a
  `StackLayout`; each tab is a `ScrollView`, and its controls sit in
  section forms with one label column where forms have labels. General
  uses two unlabelled sections: Language (the combo) and Game Dialogs
  (the preview checkbox).
- The tray tab disables its rows while the tray switch is off, as the
  Interface tab did.
- The optional managers (Wine Versions, Proton Versions, Manage
  Versions, the re-encode confirmation) are unchanged and open from
  their rows.

## Rejected alternatives

- **Keep three tabs and split Runtime into sections only.** Cheapest,
  but it leaves the unsorted Interface page and the long scrolling
  pages untouched.
- **A sidebar of pages.** Built first (2026-12-03), then replaced by
  the five tabs: the sidebar widened the window and the maintainer
  preferred the tabs' single row.
- **A separate Downloads tab.** It would hold one field; the runtime
  archives it serves belong to the Runtime tab.
- **A search field in the window.** Twenty-odd settings read faster by
  group than by typing; it adds a state and a result list for no gain.
