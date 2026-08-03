# TACIT — "Deep Field" palette migration

**Scope: color only.** Do not change type, spacing, radii, shadow sizes, layout, copy, components, or motion. If a change is not a color value, it is out of scope for this task.

## The idea

TACIT moves from *ink + copper* to *deep space + signal blue*. Grounds go near-black with a blue bias, the text ramp cools from cream to ice, and **one electric blue `#3E8EFF` becomes the only primary action color**. Copper is retired; a single warm ember `#C4643C` survives as a source-type signal so the palette isn't monochrome.

Reference: a starburst on a black field — the light source is the only saturated thing in frame. Blue must be scarce enough to read as light.

## Scope of the migration

**Live, shipping code only.** Historical mockups and design docs stay as they are — they are a record of what the brand looked like at the time, and rewriting them destroys that record. Do not touch `design_handoff_tacit_brand/*.dc.html`, `design_handoff_tacit_brand/README.md`, `design_handoff_canvas_loading*/`, or `DESIGN.md` (which documents the older *ember* build and is already superseded).

## Files to change

**Tokens — do these first; most other files should end up referencing them rather than hexes.**
1. `design_handoff_tacit_brand/tacit-tokens.css` — replace the `:root` color block with `handoff/tacit-deep-field.css`.
2. `design_handoff_tacit_brand/clerk-appearance.ts` — auth surface, primary button, focus ring, input borders.

**Web app (frontend/static/)**
3. `styles.css` — replace hardcoded hexes with the matching token. Grep for `#c05621`, `#C26C33`, `#D17B3E`, `#15171C`, `#13151A`, `#1A2440`, `#ECE6D6`, `#F2ECDD`, `rgba(236,230,214`.
4. `app.js` — the inline Clerk appearance config (keep it in sync with `clerk-appearance.ts`; if they duplicate values, make `app.js` the one that reads tokens).
5. `index.html`, `sign-in.html`, `sign-up.html`, `landing.html`, `read_only.html` — inline styles and any `<meta name="theme-color">`.
6. `manifest.json` — `theme_color` / `background_color` → `#3E8EFF` / `#05070E`.
7. `tacit-mark.svg` + `icons/icon-192.png`, `icons/icon-512.png` — recolor the stroke to `#3E8EFF`; do not redraw the mark. Regenerate the PNGs from the SVG.

**Backend-rendered HTML**
8. `backend/app/main.py` — `build_transcript_html` (the `/yt/` pages) has its own embedded stylesheet; migrate it with the same mapping.

**Extension**
9. `browser-extension/popup.html`.

**Design-system components** (only where hexes are inline, not in tokens): `Button`, `Chip`, `Eyebrow`, `Input`, `Panel`, `ContentCard`, `AnswerCard`, `TacitMark`/`Logo`, and `design_handoff_tacit_brand/{,assets/}tacit-mark.svg`.

## Value mapping (old → new)

| Role | Old | New |
|---|---|---|
| ink | `#15171C` | `#05070E` |
| ink-2 | `#13151A` | `#080B14` |
| navy | `#1A2440` | `#0C1B38` |
| navy-hi | `#1B2748` | `#123059` |
| auth-bg | `#191C24` | `#0A0F1C` |
| **primary accent** | copper `#C26C33` | blue `#3E8EFF` |
| accent hover | `#D17B3E` | `#6BAEFF` |
| accent pressed / border | — | `#1B4FB8` |
| glow / emphasis | — | `#BFDCFF` |
| text hi | `#F2ECDD` | `#EEF4FF` |
| text base / paper | `#ECE6D6` | `#DCE6F5` (paper `#EEF4FF`) |
| text dim | `#C7C2B2` | `#B4C2D8` |
| muted | `#A8A395` | `#8C9AB2` |
| faint | `#857F70` | `#6A7689` |
| hairline base rgb | `236,230,214` | `191,220,255` (opacities unchanged: .12 / .16 / .24 / .035 / .30) |
| src video | brick `#A8442C` | ember `#E0704A` |
| src article | teal `#43707A` | cyan `#34C6D8` |
| src social | slate-blue `#7D96C8` | `#8FB4FF` |
| olive `#7C7A3F` | decorative | steel `#4A6EA0` |

## Rules

- **Blue is scarce.** Primary CTA, the mark, links, focus rings, active thread, step eyebrows. Nothing else. Never a blue background panel, never blue body text, never two blue buttons in one view.
- **Text on a blue fill is `--on-accent` `#04070E`**, not white — the accent is bright.
- **Content cards stay paper.** Ice-white `#EEF4FF`, ±1–2° rotation, existing shadow. On-paper source labels use the `*-on-paper` tokens (the on-dark values fail contrast on white).
- **Hairlines and grid keep their exact opacities**, only the base RGB changes. The graph-paper grid should stay barely perceptible.
- **Shadows stay black and deep** — do not tint them blue.
- **No gradients added.** The gradient in the palette exploration is illustrative of the source imagery, not a UI pattern. Grounds are flat.
- Keep the `--tacit-copper*` back-compat aliases until nothing references them, then delete the block in one commit.

## Accessibility checks before shipping

- `#3E8EFF` on `#05070E` — passes AA for UI/large text; do not use it for body copy under 16px.
- `#6A7689` (faint) on `#05070E` is intentionally low — mono metadata only, never sentences.
- Source-type colors are decorative signals; each card must still carry the source name as text, so color is never the sole carrier.

## Definition of done

- No copper hex remains in live code: `grep -ri 'c26c33\|d17b3e\|c05621\|15171c\|1a2440\|ece6d6\|f2ecdd'` returns hits only in the out-of-scope archive paths listed above.
- All of these render on the new grounds with no leftover warm hairlines: landing, canvas app, sign-in, sign-up, read-only share view, a `/yt/` transcript page, the extension popup, and the installed PWA (check the OS task-switcher color comes from the new `theme_color`).
- Screenshot diff on each: layout pixel-identical, only hue changed.
