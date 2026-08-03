# Installing a theme in production

Steps are identical for either theme — swap `clay` for `bone` throughout.
Everything is additive: one new stylesheet plus small edits. No build step,
no dependency changes.

## 1. Copy files into the repo

```
production/clay/tacit-clay.css   →  frontend/static/tacit-clay.css
production/clay/tacit-mark.svg   →  frontend/static/tacit-mark.svg   (overwrite)
production/clay/manifest.json    →  frontend/static/manifest.json    (overwrite)
production/icons/icons.svg       →  frontend/static/icons.svg
```

## 2. Load the theme

In `frontend/static/index.html` and `read_only.html`, immediately after the
existing stylesheet link:

```html
<link rel="stylesheet" href="/static/styles.css">
<link rel="stylesheet" href="/static/tacit-clay.css">
```

## 3. Let the service worker through — do this one, it bites

`sw.js` bypasses the cache for `app.js` and `styles.css` but not for a new
file, so a stale theme can get stuck in Cache Storage and survive hard
refreshes. Add it to the bypass list and bump the cache name:

```js
const CACHE = 'tacit-v3';                       // was tacit-v2
...
if (url.includes('/api/') || url.includes('/static/app.js')
    || url.includes('/static/styles.css') || url.includes('/static/tacit-clay.css')
    || url.includes('/static/icons.svg')) {
    return;
}
```

## 4. The remaining edits

All spelled out in `production/clay/README.md`:

- `index.html` — `theme-color` → `#F5EEEA`, `apple-mobile-web-app-status-bar-style`
  → `default`, canvas-loader mark stroke → `#E0674A`
- `sign-in.html` + `sign-up.html` — swap the inline `<style>` block and the
  `tacitAppearance` object, mark stroke → `#BC4128`
- `landing.html` — run the find-and-replace table (§3), then the two manual
  fixes inside the dark CTA block
- `app.js` — four inline color literals (§1)
- swap the emoji glyphs for `<use href="/static/icons.svg#tacit-…">`
  (`production/icons/README.md` maps each one)

## 5. Check it locally

```bash
docker compose up --build      # or: ./start.sh, then open http://127.0.0.1:8000
```

Then, in a private window (so no service worker is registered):
`/` landing, `/sign-in`, `/app` desktop, `/app` at 390px wide, and the
canvas loader on a cold load. Walk the checklist at the bottom of the
theme README.

## 6. Ship

```bash
git checkout -b theme/clay
git add frontend/static
git commit -m "Clay theme: light-first palette + monoline icon set"
git push -u origin theme/clay
```

Merge to `main`. CodeBuild runs `buildspec.yml` → builds the image → pushes
`tacit/api:latest` to ECR (`us-west-2`); the Copilot service picks it up on
its next deploy. The static files are served by the same container, so
there is no separate frontend deploy and nothing to invalidate beyond the
service worker bump in step 3.

## Rolling back

Remove the one `<link>` in step 2 and redeploy. Everything else (icons,
manifest, mark, auth appearance) is theme-neutral enough to leave in place,
except the auth `tacitAppearance` object and the landing hexes — revert
those two files if you want the dark theme back exactly.
