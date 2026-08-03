# No italic

The brand used an italic serif for emphasis in headlines — the accent span in the hero h1, "connected.", "Let it connect the rest." **Remove it.** Emphasis is carried by colour and weight from now on, never by slant. This overrides the two lines in `clay/README.md` §3 that describe styling an italic span: keep the colour change, drop the italic.

## Edits

**1. Kill the slant, keep the words.** Where an `<em>`/`<i>` carried emphasis, keep the element and style it:

```css
em, i, cite, address, blockquote { font-style: normal; }
```

Add that to the base layer so nothing reintroduces it. For the hero and CTA accent spans, emphasis becomes colour: `var(--tacit-clay-ink)` `#A5341F` on paper, `#E0674A` inside the dark CTA block. Bump to weight 600 if a span needs more separation than colour gives it.

**2. Drop the italic axis from every font request.** Newsreader 500/600, IBM Plex Mono 400/500, Hanken Grotesk 400–700 — upright only. Also a payload win.

Files with a Google Fonts URL or `@import`: `tokens/fonts.css`, `frontend/static/index.html`, `landing.html`, `sign-in.html`, `sign-up.html`, `read_only.html`, and the embedded `<style>` in `backend/app/main.py`'s `build_transcript_html`.

**3. Clerk.** `clay/clerk-appearance-clay.js` — add `fontStyle: 'normal'` to `headerTitle`, `profileSectionTitleText`, and `footerActionLink` so Clerk's own defaults can't slip an italic in.

**4. Markdown rendering in chat.** Assistant messages render markdown, so `*text*` becomes an `<em>`. The base rule above already catches it — just confirm `.message.assistant .message-bubble em` isn't separately styled italic anywhere.

## Done when

```
grep -rn 'font-style:\s*italic\|ital,wght\|:ital@\|<i>' frontend/static backend/app browser-extension
```

returns nothing, and the hero headline still reads with clear emphasis on the accent word — in clay, upright.
