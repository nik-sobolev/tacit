# TACIT — Clay rollout

**Clay is the theme.** Light-first: rosy plaster grounds, aubergine ink, red-clay primary, with the canvas board staying dark so the cream index cards still read as paper objects. The package in `clay/` is the source of truth for colour; this file adds the two things that were still outstanding.

## What's here

| Path | Purpose |
|---|---|
| `INSTALL.md` | how to install the theme (files, links, service worker, deploy) |
| `clay/README.md` | palette table + the per-file colour edits |
| `clay/tacit-clay.css` | token re-values + dark-assumption patches (app) |
| `clay/auth-pages-clay.css` | sign-in / sign-up inline style block |
| `clay/clerk-appearance-clay.js` | Clerk appearance — **now includes My Profile** (UserButton popover, profile page, navbar, badges, avatar upload) |
| `clay/profile-modal-clay.css` | **new** — the profile parts that are ours: avatar trigger + the two setup buttons injected into Clerk's modal |
| `clay/transcript-clay.css` | **new** — the backend-rendered `/yt/` pages (`build_transcript_html`) |
| `clay/popup-clay.css` | **new** — browser extension popup |
| `clay/manifest.json` | PWA theme + background colour |
| `clay/tacit-mark.svg` | mark with the clay stroke |
| `assets/` | **new** — PWA icons, Apple touch icon, favicons, + head tags |
| `icons/icons.svg` | **updated** — 27 monoline glyphs (was 9) |
| `ICON-ROLLOUT.md` | the complete icon swap, desktop + mobile + My Profile |
| `NO-ITALIC.md` | remove italic from the type system |

Every surface now has a file. `landing.html` is the one exception — its colours are inline styles, so it stays a find-and-replace table in `clay/README.md` §3.

## Order of work — two passes

**Pass 1 — palette (low risk, no markup restructuring).** `INSTALL.md`, then `clay/README.md` for the per-file colour edits, then copy `profile-modal-clay.css`, `transcript-clay.css`, `popup-clay.css` and everything in `assets/`. Add each new static file to the `sw.js` bypass list and bump the cache name — a stale theme survives hard refreshes. Also sweep the leftover pre-Clay copper literals in `app.js` (`#bf4d28`, two spots → `#8C1D18`).

**Also in pass 1: italic removal** (`NO-ITALIC.md`). It's two spots in `landing.html` plus `fontStyle: 'normal'` in the Clerk object — colour-adjacent, no restructuring, and leaving it makes the CTA block look half-migrated. Note it *overrides* two instructions in `clay/README.md` §3, which still describe styling an italic accent span: keep the colour changes there, drop the slant.

**Pass 2 — the icon system** (`ICON-ROLLOUT.md`), as its own PR. This one restructures markup (emoji spans → `<svg><use>`), touches the Clerk profile-modal injection in `app.js`, and adds CSS classes, so it wants its own review and screenshot diff. It is the part that didn't land last time — the mobile tab bar is still showing platform emoji next to a monoline glyph.

## Coverage

Every surface, not just the app:

- Web app — `index.html`, `read_only.html`, `styles.css`, `app.js`
- Auth — `sign-in.html`, `sign-up.html`, Clerk appearance
- **My Profile** — your trigger, Clerk's popover and profile page, and the two setup modals injected into it
- Marketing — `landing.html`
- Backend-rendered — `backend/app/main.py`, `build_transcript_html` (the `/yt/` pages carry their own embedded stylesheet and font link)
- Extension — `browser-extension/popup.html`
- PWA — `manifest.json`, `sw.js`, app icons, `tacit-mark.svg`
- Mobile — the 768px breakpoint: list view, tab bar, add sheet, status bar

Leave the archives alone: `design_handoff_tacit_brand/*.dc.html`, its `README.md`, `design_handoff_canvas_loading*/`, and `DESIGN.md` (the superseded ember build). They're a record of what the brand used to look like.

## Definition of done

- Three distinct planes: dark board, clay chrome, cream cards.
- Clay fills carry cream labels (`#FDF4EE`); clay links use the darker text tone (`#A5341F`).
- No emoji or unicode symbol left acting as an icon; one stroke weight throughout.
- No italic in live code, and no `ital` axis in any font request.
- My Profile is fully themed in all four of its parts.
- Installed PWA shows the clay splash (requires the `sw.js` bump).
- Screenshot diff per surface: layout unchanged; only colour, slant, and glyphs move.
