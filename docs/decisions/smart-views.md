# Smart views

Landing record (2026-12-18). Describes the state when this landed; current
behaviour lives in `GUIDE.md` and `CHANGELOG.md`.

## Decision

A **Views** popover sits beside the header filter, next to Tags. It
offers the built-in **Recent** view (games with sessions, sorted by last
played) and named saved filters stored in
`$XDG_CONFIG_HOME/tkarcade/views.toml`. A view stores origin, category,
tags and match mode, issues, status, runtime and history; it does not
store the search text. Applying a saved view is copying its criteria into
the filter, not a live link: editing a manual filter clears the active
view, and editing a view never changes a running filter.

The popover carries Save View…, Manage Views… (rename, apply, delete),
Clear and Filters… for the advanced criteria (origin, category, status,
runtime, issues and history). Ctrl+K lists `View: <name>`, Advanced
Filters, Save Current Filter… and Manage Views…. Tags, search and the
issues checkbox stay inline in the header as before.

## Sidebar

The sidebar stays **Origins** and **Categories** only. Smart views and
collections never add sidebar sections; Categories remain the curated
navigation list.

## Storage

`views.toml` is separate from `categories.toml` and `tags.toml`; names are
validated on save, duplicates match case-insensitively, invalid entries
are ignored on load and the file is carried by Export and Import. Clearing
all filters clears the active view; Recent remembers and restores the
previous sort when another view or Clear leaves it.
