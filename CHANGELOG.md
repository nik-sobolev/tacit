# Changelog

All notable changes to Tacit are documented here.

## [1.6.1.0] - 2026-12-17

### Fixed
- **Agent pipeline no longer creates duplicate cards for the same video.**
  Real production bug: a Melvin Johnson / Google Gemini interview was
  ingested twice under the owner's account, 38 seconds apart, producing two
  published tiles for one interview. Root cause: `_process_one_candidate`
  calls `ingestion_service.ingest_url()` directly, which bypasses
  `/api/ingest.py`'s per-user duplicate-URL check entirely — that check only
  lives in the HTTP route handler, never in `ingest_url()` itself. The
  pipeline now mirrors that same `normalize_url` comparison against the
  owner's existing canvas nodes before ever calling `ingest_url()`; a video
  already present (saved manually, or by an earlier pipeline run) is marked
  `skipped` and pointed at the existing node instead of being re-ingested.
  The confirmed duplicate node was unpublished manually; three new
  regression tests cover the skip path, that another user's node never
  blocks ingestion, and that a previously-errored node never blocks a retry.

## [1.6.0.0] - 2026-12-17

### Added
- **Ask Tacit can now actually read a tile's full content.** Real user
  report: asking for specific quotes/exact details from a published
  transcript failed unless the transcript was manually pasted into chat.
  Root cause: `search_canvas_nodes` only ever returned titles/URLs, never
  content — there was no tool that could read a node's text at all. New
  `get_node_content` tool fetches a node's full, untruncated transcript
  straight from the database (not the vector DB's search-index copy, which
  is separately truncated to 3000 characters at embed time for similarity
  search — irrelevant here since this reads the real stored content).
  Verified end-to-end against a real ~194k-character transcript: the model
  now finds the right node via search, reads it in full, and returns
  accurate verbatim quotes with no manual pasting.

## [1.5.8.0] - 2026-12-16

### Fixed
- **Actually fixed the Ask Tacit chat failures this time** — the previous
  fix (pinning `anthropic==0.85.0`, v1.5.7.0) was real but incomplete: it
  surfaced a second, pre-existing incompatibility between that SDK version
  and the still-pinned `pydantic==2.5.0`. Reproduced the exact failure in an
  isolated venv built strictly from `requirements.txt` (not the author's
  polluted local environment, which had a much newer, accidentally-working
  pydantic already installed and never caught this): sending a prior
  response's tool-use content blocks back into a second `messages.create()`
  call — exactly what a multi-search chat conversation does — raised
  `argument 'by_alias': 'NoneType' object cannot be converted to 'PyBool'`,
  a `pydantic_core`-level `TypeError`. Pinned `pydantic==2.13.5`; confirmed
  the exact same reproduction succeeds with this version, and the full test
  suite passes, both inside that same clean venv.

## [1.5.7.0] - 2026-12-16

### Fixed
- **Found the real cause of the Ask Tacit chat failures** — not rate
  limiting after all. Production logs showed the actual error:
  `Messages.create() got an unexpected keyword argument 'temperature'`, a
  raw Python TypeError, not an API error. `requirements.txt` pinned
  `anthropic>=0.40.0` with no upper bound, so production and local dev could
  silently resolve to different SDK versions on a fresh `pip install` — a
  day of many redeploys was enough to trigger exactly that drift. Pinned
  `anthropic==0.85.0` exactly, and stopped passing `temperature` as a fixed
  parameter in `_call_claude_with_retry` (callers can still pass it via
  kwargs if ever needed). The earlier 429-retry and pipeline-pacing fixes
  this session were real improvements but were treating a symptom, not this
  root cause.

## [1.5.6.0] - 2026-12-16

### Changed
- **Lowered default daily agent pipeline volume from 10 to 4** (2 curated +
  2 open_discovery, down from 5+5). Production hit an OOM crash-loop (502s)
  and sustained API rate-limiting (breaking chat) after a day of heavy
  pipeline activity — this is a real resource/throughput tradeoff, not just
  the earlier pacing fix, and 4/day is a safer baseline until the underlying
  memory usage is profiled and hardened properly. Still overridable via
  `MAX_CURATED_PER_CYCLE`/`MAX_OPEN_DISCOVERY_PER_CYCLE`.

## [1.5.5.0] - 2026-12-16

### Fixed
- **Ask Tacit chat failed on every message with "I'm having a technical
  issue" for as long as the account was rate-limited.** Confirmed in
  production: the agent pipeline's bursty candidate processing (10 real
  Claude calls in ~5 minutes) shares the same Anthropic API key/account as
  user-facing chat, and a burst triggered a 429 (rate limited) response.
  `_call_claude_with_retry` only retried on 529 (overloaded) — 429 fell
  straight through on the first attempt, with no backoff, so chat broke
  completely until the rate limit cleared on its own. Now retries on both.
- **Paced the agent pipeline's own calls** to stop causing this in the first
  place — a 15-second gap between candidates within one cycle, instead of
  processing them back-to-back as fast as possible.

## [1.5.4.0] - 2026-12-15

### Added
- **`POST /api/agent/unpublish/{node_id}`** — operator cleanup tool, sets
  `shared=False` on a node. Added to clean up two confirmed duplicate
  publishes from the pre-dedup-fix window (same video discovered via both
  curated and open_discovery, producing two separate cards for one
  interview) without deleting the underlying content.

## [1.5.3.0] - 2026-12-15

### Fixed
- **Open discovery could be starved out entirely by curated creators.**
  Curated discovery ran first every cycle, so its candidates always had the
  oldest timestamps and filled the single shared daily processing cap first —
  with enough curated creators active, open discovery's "scan the web for
  cool content" finds could sit queued and never actually get processed.
  Replaced the one shared `MAX_CANDIDATES_PER_CYCLE` with two independent
  budgets, `MAX_CURATED_PER_CYCLE` and `MAX_OPEN_DISCOVERY_PER_CYCLE` (5 each
  by default — effectively doubling daily throughput, 10 vs 5), so neither
  source can crowd out the other.

## [1.5.2.0] - 2026-12-15

### Fixed
- **A video discovered by both curated and open discovery could be processed
  and emailed twice.** Confirmed in production: Daniel Kokotajlo's framework
  was sent to the distribution bot twice in one day. The dedup check was
  scoped to `(source, external_id)`; now checks `external_id` alone,
  globally, regardless of which discovery mode found it.
- **Framework synthesis and open discovery now exclude politics, war/
  geopolitics, and criminal-activity content.** With no human review before
  publishing, this content class shouldn't reach a public business/startup
  newsletter at all. Added as an explicit exclusion in both the synthesis
  prompt (treated like "insufficient content" — skipped, not published) and
  the open-discovery search prompt (excluded at the source).

### Added
- Three new curated creators: Lenny's Podcast, Founders Podcast (David
  Senra), The Diary Of A CEO — diversifies beyond the single test creator
  (Lex Fridman) that had been the only curated source so far.

## [1.5.1.0] - 2026-12-15

### Fixed
- **Agent pipeline's daily cadence no longer drifts on restart.** It was a
  plain `sleep(24h)` loop anchored to whenever the process last booted — a
  Render restart/redeploy mid-day reset that timer, so the automatic cycle
  could fire again within the hour instead of 24h later (observed in
  production). Replaced with a persisted `last_run_date` (UTC calendar day,
  `AgentPipelineStateDB`) checked every 30 minutes — a restart now correctly
  resumes "did today already run" instead of restarting the countdown.

## [1.5.0.0] - 2026-12-13

### Changed
- **Agent pipeline is now fully automatic, end to end.** Removed the manual
  approval gate between framework synthesis and the distribution-bot send —
  by explicit decision, after being shown the risk (a real case from this
  session, a well-made-but-off-brand framework, sat in the approval queue as
  exactly what the gate was built to catch). Publishing to Tacit and sending
  to the distribution bot (which fans content out to X and Substack itself)
  both now happen automatically once a framework clears synthesis.
- **Discovery cadence simplified to once a day.** Previously curated polling
  ran every 3 hours with open discovery throttled internally to once per 24h;
  both now run together on one daily schedule.
- `/api/agent/pending` and `/api/agent/approve/{id}` are repurposed as a
  manual-retry path for the one case that still needs human attention: a
  framework that published to Tacit successfully but whose automatic
  distribution-bot send failed.

## [1.4.2.0] - 2026-12-13

### Fixed
- **Sitemap no longer submits broken/thin pages to Google.** Found while
  diagnosing a 0-click, 690-impression Search Console report: 3 of 51
  sitemap entries were fallback-titled ("YouTube Video {id}") or explicitly
  failed ("Content Unavailable") ingestions — `status=="done"` alone isn't a
  quality signal. Excluded from `sitemap.xml` going forward.

## [1.4.1.0] - 2026-12-13

### Fixed
- **Homepage structured data.** Added `SoftwareApplication` JSON-LD and a
  canonical tag to the public homepage — Google's AI Overview for "trytacit"
  was conflating this site with an unrelated company and an unrelated parked
  domain, with no on-page signal to disambiguate.
- **Distribution naming corrected.** The agent pipeline's email step was
  built assuming it would email Substack's post-by-email address directly.
  It actually emails a distribution bot that fans content out to X and
  Substack itself. Renamed `SUBSTACK_INBOUND_EMAIL` →
  `DISTRIBUTION_INBOUND_EMAIL` and `send_substack_post()` →
  `send_to_distribution_inbox()` to match. Verified live against the real
  approval endpoint.

## [1.4.0.0] - 2026-12-13

### Added
- **Automated influencer-framework agent (operator-only, off by default).** Watches
  curated YouTube channels and runs open discovery to find interviews with notable
  people, transcribes and enriches them through the existing ingestion pipeline,
  then synthesizes each into a "Named Framework" — a titled mental model with
  numbered principles and verbatim supporting quotes. Finished frameworks publish
  automatically to the public `/yt/{video_id}` page, but the newsletter email
  (Substack, via post-by-email) holds for manual approval through two new
  protected endpoints before it ever reaches a real audience. Gated behind
  `FEATURE_AGENT_PIPELINE` (default off) until manually verified end-to-end.
- Outbound email delivery via Resend, used to push approved frameworks to
  Substack's post-by-email address.

### Changed
- **Paid plans and subscriptions are paused for all users, current and future.**
  Checkout and the billing portal are gated behind a new `FEATURE_BILLING` flag
  (default off); all upgrade/manage-subscription UI is hidden while it's off.
  Existing usage limits are unaffected. Flip the flag back on once the
  token-usage-driven agent above is ready to meter and bill real usage.

## [1.3.0.0] - 2026-08-04

### Added
- **"Fresh off the canvas" landing page board** — the public marketing page
  now shows a live, tabbed board (Latest / Creators / Topics) of real cards
  from the canvas: transcript, summary, tags, and all. Every card links to
  its public transcript page.
- **Explicit sharing control.** Nothing appears on the landing board unless
  you turn it on yourself — a new "Add to landing page" toggle in the card
  detail panel. Finishing processing never implies public.

## [1.2.1.0] - 2026-08-03

### Fixed
- **Clay palette migration, Pass 2** — the icon system promised in 1.2.0.0.
  Every emoji/symbol icon (header toolbar, mobile tab bar, delete/close
  buttons, the profile menu) is now a monoline SVG icon matching the rest of
  the Clay theme, instead of platform emoji rendering in its own colors next
  to the new palette.
- Mobile "Sign Out" text was unreadable — dark red on a dark red button.
  It now matches "My Profile" above it.
- Opening "My Profile" from inside the app showed Clerk's old dark theme
  (illegible dark text on a dark background) instead of the current
  light Clay theme.
- Icon-only close/clear buttons regained proper screen-reader labels, and
  the "My Profile"/"Sign Out" buttons no longer wrap onto two lines.

## [1.2.0.0] - 2026-08-03

### Changed
- **"Clay" palette migration, Pass 1 of 2** — replaces Deep Field, which read
  too cold. Light-first: rosy plaster grounds (`#F5EEEA`), aubergine ink,
  red-clay primary (`#BC4128`), with the canvas board staying dark so cream
  index cards still read as paper objects. Covers the web app, auth pages
  (including full Clerk "My Profile" theming), landing page, backend-rendered
  `/yt/`/`/s/` transcript pages, the browser extension popup, and PWA
  icons/manifest. Italic removed sitewide — emphasis is now carried by color
  and weight only. See `handoff 2/README.md` for the full spec.
  Pass 2 (a 27-glyph icon system replacing emoji/symbol icons, a bigger
  markup-restructuring change) is separate, later work.

## [1.1.0.0] - 2026-08-03

### Changed
- **"Deep Field" palette migration** — Tacit moves from *ink + copper* to
  *deep space + signal blue*. Grounds go near-black with a blue bias, the
  text ramp cools from cream to ice, and one electric blue (`#3E8EFF`)
  becomes the only primary action color across the landing page, canvas app,
  sign-in/sign-up, the read-only share view, `/yt/` transcript pages, and the
  browser extension popup. Copper is retired to a back-compat alias; a
  single warm ember tone survives as a source-type signal. Color only — no
  layout, copy, or component changes. See `handoff/DEEP-FIELD-BRIEF.md` for
  the full spec and value mapping.

## [1.0.0.2] - 2026-08-02

### Added
- YouTube transcript pages (`/yt/{id}/{slug}`) now emit `VideoObject` JSON-LD
  structured data (title, description, thumbnail, upload date, duration,
  embed/content URL, uploader) — this is what both Google's video rich
  results and AI answer engines parse most reliably, on top of the existing
  title/meta-description/OG/canonical tags.

### Fixed
- Stored XSS: the LinkedIn share button's clipboard-copy script interpolated
  the video/tweet title into a `<script>` block via `json.dumps()` without
  escaping `</` — a title containing `</script><script>...</script>` (fully
  attacker-controlled, since titles come from YouTube/X metadata) could break
  out of the script tag and run arbitrary JS for every visitor to that page.

## [1.0.0.1] - 2026-07-22

### Fixed
- X Articles shared via a `/status/{id}` link (not the canonical
  `/i/article/{id}` shape) were misreported as deleted tweets. The Tweet
  GraphQL API returns the same "not found" shape for a genuinely deleted
  tweet and for an Article (Articles aren't Tweet objects), so that
  verdict alone is no longer trusted — the page is rendered directly
  before concluding a post is gone, and an anonymous "not found" now
  retries with the configured X session before giving up.

## [1.0.0.0] - 2026-07-18

First tracked version. Tacit has been in production at trytacit.app without
a VERSION/CHANGELOG before this release — this entry covers what shipped
in this PR.

### Fixed
- Tweets stopped failing when oEmbed returned no body text and no video —
  the Playwright browser fallback is now on by default (it shipped off
  after a suspected OOM crash; the concurrency-safety fixes that landed
  since make it safe to re-enable).
- Pages behind a bot-challenge (Cloudflare, X's Article gate) get a
  longer render timeout (15s -> 30s) and a lighter headless fingerprint,
  cutting down false "processing failed" results on those sites.
- TikTok videos that can't be transcribed (bot-blocked audio download)
  now show a title/author/thumbnail card with a "transcript unavailable"
  notice instead of failing outright.
- URLs (tweets, webpages, TikTok, Instagram) added from chat now actually
  get their content extracted — previously they were silently stuck at
  "processing" forever with no content.
- Semantic search and auto-linking are now scoped to the current user at
  the database query level (previously relied entirely on a secondary
  ownership check), including the main chat search path. Closes a gap
  where another user's more-similar canvas nodes could crowd out your
  own in search results.
- A Playwright resource-contention fix: browser-based extraction now
  gives up cleanly after 45s instead of blocking indefinitely if the
  single shared browser slot is busy, preventing a burst of extractions
  from starving other background work.
- Canvas tools (link, search, focus) are now always available to chat,
  not just when a message contains specific keywords.
