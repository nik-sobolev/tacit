# Assets — Clay

Regenerated from `clay/tacit-mark.svg` (the labyrinth mark, unchanged geometry — recolored only).

| File | Size | Ground | Mark | Goes to |
|---|---|---|---|---|
| `icon-192.png` | 192 | clay `#BC4128` | paper `#F5EEEA` | `frontend/static/icons/icon-192.png` |
| `icon-512.png` | 512 | clay `#BC4128` | paper `#F5EEEA` | `frontend/static/icons/icon-512.png` |
| `apple-touch-icon.png` | 180 | paper `#F5EEEA` | clay `#BC4128` | `frontend/static/apple-touch-icon.png` |
| `favicon-32.png` | 32 | transparent | clay `#BC4128` | `frontend/static/favicon-32.png` |
| `favicon-16.png` | 16 | transparent | clay `#BC4128` | `frontend/static/favicon-16.png` |

The PWA icons carry a 24% safe-zone inset so they survive Android's maskable
crop. The Apple touch icon has no mask, so it uses the inverse treatment —
clay mark on paper — matching the light theme's status bar.

## Head tags

```html
<link rel="icon" type="image/png" sizes="32x32" href="/static/favicon-32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/static/favicon-16.png">
<link rel="apple-touch-icon" href="/static/apple-touch-icon.png">
<meta name="theme-color" content="#F5EEEA">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
```

`manifest.json` in `clay/` already points at the two PWA icons with
`"purpose": "any maskable"`. Bump the `sw.js` cache name or installed PWAs
keep the old dark icons.
