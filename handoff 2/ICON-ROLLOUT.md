# Icon rollout — every location, desktop + mobile

The Clay palette shipped but **the icon swap did not** — the mobile tab bar still shows platform emoji (clipboard, speech balloon, bust), which is why it reads as three different drawing styles next to a monoline `⊙`. This document is the complete swap list. Nothing here is optional; when it's done, no emoji or unicode symbol remains as an icon anywhere in the product.

`icons/icons.svg` ships at `/static/icons.svg`. It now carries **27 glyphs** — the original nine plus a profile/account group, a detail-panel group, and source types.

## Base CSS

Add once to `frontend/static/styles.css`:

```css
.tacit-icon {
    color: currentColor;
    flex-shrink: 0;
    display: block;
}
```

Stroke inherits `color`, so the existing state rules (`.mobile-tab`, `.mobile-tab.active`, `.icon-btn:hover`, `.chat-hdr-btn--primary`) already drive every hover and active colour. **Never hardcode a stroke.**

Sizes: **20px** in the tab bar, **18px** in the header, **16px** in dense rows (detail panel, popover items, card actions).

Markup pattern — the icon is decorative, the button carries the label:

```html
<button class="icon-btn" aria-label="Search">
  <svg class="tacit-icon" width="18" height="18" aria-hidden="true">
    <use href="/static/icons.svg#tacit-search"></use>
  </svg>
</button>
```

---

## 1. Mobile tab bar — the one in the screenshot

`.mobile-tab-icon` is currently `font-size: 18px` holding an emoji character. Replace the character with an `<svg>` and change the rule so it sizes the SVG instead of a glyph:

```css
.mobile-tab-icon {
    width: 20px;
    height: 20px;
    line-height: 1;
}
```

| Tab | Was | Now |
|---|---|---|
| Canvas | `⊙` | `#tacit-canvas` |
| Add | `📋` | `#tacit-add` |
| Chat | `💬` | `#tacit-chat` |
| You | `👤` | `#tacit-you` |

```html
<button class="mobile-tab" data-tab="chat" aria-label="Chat">
  <span class="mobile-tab-icon">
    <svg class="tacit-icon" width="20" height="20" aria-hidden="true">
      <use href="/static/icons.svg#tacit-chat"></use>
    </svg>
  </span>
  <span class="mobile-tab-label">Chat</span>
</button>
```

Keep the labels — Canvas / Add / Chat / You. The 56px bar height keeps the hit target above 44px; do not shrink it. The active tab's clay colour comes from `.mobile-tab.active { color: var(--tacit-clay-ink) }`, already in `tacit-clay.css`.

## 2. Desktop app header

| Control | Was | Now | Size |
|---|---|---|---|
| URL bar ingest | `↓` | `#tacit-ingest` | 18 |
| Search | `⌕` | `#tacit-search` | 18 |
| Reset view | `⊙` | `#tacit-reset` | 18 |
| Bulk add | `📋` | `#tacit-add` | 18 |
| Chat toggle | `💬` | `#tacit-chat` | 18 |
| Profile trigger (`.user-avatar-btn`) | `👤` | `#tacit-you` | 18 |
| Close (modals, sheets, panels) | `✕` | `#tacit-close` | 16 |
| Chat send | `↑` | `#tacit-send` | 18 |

`.user-avatar-btn` is `border-radius: 50%` today. Change it to `2px` — nothing else in the system is round — and keep the 36px box so the target stays large enough.

## 3. My Profile — both halves

This is the one most likely to be missed, because half of it is Clerk's markup.

**a. Your trigger.** `.user-avatar-btn` on desktop, the *You* tab on mobile → `#tacit-you`, 18/20px, `var(--tacit-muted)` at rest, `var(--tacit-clay-ink)` on hover or active.

**b. Clerk's `UserButton` popover and `UserProfile` modal.** Colour comes from `clay/clerk-appearance-clay.js` — confirm it carries `userButtonAvatarBox`, `userButtonPopoverCard`, `userButtonPopoverActionButton`, `userButtonPopoverActionButtonIcon`, `navbar`, `navbarButton`, `navbarButtonIcon`, `profileSectionTitleText`, `badge`, and that `userButtonPopoverFooter` is hidden ("Secured by Clerk" belongs on the auth pages only). Where Clerk accepts an icon override, pass ours: `#tacit-account` (Account), `#tacit-shield` (Security), `#tacit-settings` (Settings), `#tacit-sign-out` (Sign out). Where it doesn't, leave Clerk's glyph but make sure it inherits `navbarButtonIcon` / `userButtonPopoverActionButtonIcon` colour so it reads clay rather than default blue-grey.

**c. Our buttons injected into the profile modal.** `styles.css` notes that the iOS Shortcut and Browser Extension setup modals are launched from buttons injected into Clerk's `UserProfile`. Give those buttons icons too — `#tacit-mobile` and `#tacit-extension` — at 16px, and check they still clear Clerk's portal z-index after the markup change.

## 4. Detail panel, cards, popovers

Anywhere a text arrow or symbol is doing an icon's job: `.detail-action-btn` (`#tacit-expand`), `.share-popover-item` (`#tacit-share`, `#tacit-copy`, `#tacit-link`), `.related-icon` (`#tacit-thread`), delete buttons — `.person-delete-btn`, `.note-delete-btn` (`#tacit-trash`), tag chips (`#tacit-tag`, only where a chip needs a leading mark).

**Source types stay text-first.** The mono label coloured by type is the signal and must remain — video `#8E3A2B`, article `#3D6560`, social `#4C57A0`. `#tacit-video` / `#tacit-article` / `#tacit-social` / `#tacit-pdf` are available as a 16px leading mark *in addition to* the label, never as a replacement for it.

## 5. Service worker

`icons.svg` is a new static file, so add it to the `sw.js` bypass list and bump the cache name — otherwise a stale response can pin the old markup. `INSTALL.md` §3 has the exact edit.

## Done when

- `grep -rn '📋\|💬\|👤\|↓\|⌕\|⊙\|↑\|✕' frontend/static backend/app browser-extension` returns nothing where the character was acting as an icon.
- Mobile tab bar: four monoline glyphs, one stroke weight, active tab clay.
- Desktop header: eight controls, all monoline, all inheriting hover colour.
- My Profile: trigger, Clerk popover, full profile page, and both injected setup modals all read clay — no blue-grey Clerk defaults, no emoji.
- Every icon-only button has an `aria-label`; every `<svg>` has `aria-hidden="true"`.
