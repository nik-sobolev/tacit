# Tacit — Clay theme, production rollout

Light-first palette. Rosy plaster grounds, aubergine ink, red-clay primary. The
canvas board stays dark so cream index cards still read as paper objects.
Type, spacing, radii, shadows-as-structure: unchanged.

## Palette

| Role | Hex | Notes |
|---|---|---|
| page ground | `#F5EEEA` | rosy plaster |
| recessed (panels, header, sheets) | `#EDE4DE` | |
| canvas board | `#2B2426` | stays dark |
| index-card paper | `#FAF3E8` | |
| accent fill (buttons, mark) | `#BC4128` | label `#FDF4EE` → 5.0:1 |
| accent fill hover | `#D2543A` | |
| accent text / links on paper | `#A5341F` | 5.8:1 |
| accent on the dark board | `#E0674A` | loader, active thread |
| headline | `#1F1A1B` | 14.9:1 |
| body | `#2E2627` | 13.3:1 |
| lead | `#453B3C` | 9.6:1 |
| secondary | `#6B5F60` | 5.1:1 |
| meta | `#8A7C7D` | 3.3:1 — ≥14px or non-text only |
| hairline | `rgba(31,26,27,0.14)` | |
| source · video | `#8E3A2B` | |
| source · article | `#3D6560` | |
| source · social | `#4C57A0` | |

The accent ships as three values on purpose: one fill, one text tone, one
board tone. Using a single clay for all three fails AA in at least one of
those contexts.

## 1. Web app — `frontend/static/`

**Add one file, one link.** Copy `tacit-clay.css` to `frontend/static/` and
load it after `styles.css` in `index.html` and `read_only.html`:

```html
<link rel="stylesheet" href="/static/styles.css">
<link rel="stylesheet" href="/static/tacit-clay.css">
```

That file re-values the existing `--tacit-*` tokens (no renames) and then
patches the ~40 rules in `styles.css` that hard-code a dark assumption:
board grounds, index-card paper + type, empty state and loader (which sit
on the dark board), copper alphas, dark-mode status neons, overlays, and
the mobile list view. `styles.css` itself is untouched. Rollback = remove
the link.

**Then three edits outside CSS:**

1. `index.html` — `<meta name="theme-color" content="#0f0f1a">` → `#F5EEEA`,
   and `apple-mobile-web-app-status-bar-style` `black-translucent` →
   `default` (dark status-bar glyphs over the clay header).
2. `index.html` — the canvas-loader mark is stroked inline; change
   `#C26C33` → `#E0674A` (it sits on the dark board).
3. `manifest.json` — replace with the one here: `background_color` and
   `theme_color` → `#F5EEEA`. Bump the service-worker cache version in
   `sw.js` so installed PWAs pick the new manifest up.

**`app.js`** has four inline color literals (error screen and sign-out):

| line | old | new |
|---|---|---|
| 98 | `#e6edf3` / `#0f1419` | `#2E2627` / `#F5EEEA` |
| 99 | `#c05621` | `#A5341F` |
| 100–101 | `#8b949e` / `#6e7681` | `#6B5F60` / `#8A7C7D` |
| 180, 1822 | `#bf4d28` | `#8C1D18` |

## 2. Auth — `sign-in.html`, `sign-up.html`

- Replace the inline `<style>` block with `auth-pages-clay.css`.
- Replace the `tacitAppearance` object with `clerk-appearance-clay.js`.
- In the inline brand lockup SVG, `stroke="#C26C33"` → `stroke="#BC4128"`.
- Replace `frontend/static/tacit-mark.svg` with the one here (same path,
  clay stroke) — it is also Clerk's `logoImageUrl`.

## 3. Marketing — `landing.html`

All colors are inline styles from a fixed set. Run this find-and-replace
over the file (whole-file, case-insensitive):

| old | new | role |
|---|---|---|
| `#15171C` | `#F5EEEA` | page ground **and** label-on-accent — both correct after the swap |
| `#13151A` | `#EDE4DE` | recessed sections, feature cards |
| `#1A2440` | `#2B2426` | CTA block ground (stays dark) |
| `#C26C33` | `#BC4128` | fills: CTA buttons, nav button |
| `#F2ECDD` | `#1F1A1B` | h1 / h2 |
| `#ECE6D6` | `#2E2627` | wordmark, h3, body |
| `#C7C2B2` | `#453B3C` | lead paragraphs, chips |
| `#A8A395` | `#6B5F60` | nav links, card body |
| `#857F70` | `#6B5F60` | eyebrows, footer (was too light to keep) |
| `#3a3d44` | `#B3A9A3` | hairline separators in the meta row |
| `#43707A` | `#3D6560` | 02 / CONNECT label |
| `#A8442C` | `#8E3A2B` | 03 / ASK label |
| `rgba(236,230,214,` | `rgba(31,26,27,` | all hairlines and grid lines |
| `rgba(194,108,51,0.4)` | `rgba(188,65,40,0.45)` | CTA border |

Two manual fixes after the swap, both inside the CTA block (`#2B2426`,
still dark) — it needs light type, so within that block only:

- heading `#1F1A1B` → `#F5EEEA`, lead `#453B3C` → `#B3A9A3`
- the italic accent span and the `trytacit.app` eyebrow → `#E0674A`
- the CTA button keeps `#BC4128` with `#FDF4EE` label

Italic emphasis in the hero h1 → `#A5341F` (text tone, not fill).

## 4. Check before shipping

- Board is dark, header/chat/panels are clay, cards are cream — three
  distinct planes.
- Clay buttons have cream labels, clay links are the darker `#A5341F`.
- Empty state and canvas loader are legible (they sit on the dark board).
- Mobile: list view ground is `#EDE4DE`, cards `#FAF3E8`, tab bar active
  state clay, status bar dark-on-light.
- Installed PWA shows the clay splash (needs the `sw.js` cache bump).
