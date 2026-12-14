# TODOS

## Agent Pipeline

**Title:** Confirm Substack post-by-email exact behavior before relying on it
**Priority:** P1
**Context:** Substack has no public API/spec for post-by-email — subject-becomes-title, body-becomes-post, and whether it auto-publishes vs. saves a draft requiring manual approval are all assumptions based on common reported behavior, not confirmed. Also unconfirmed: whether Substack requires the sending address to be pre-registered as the account's associated email. Do one real test send (api/agent.py's /approve endpoint) and check the Substack dashboard before trusting this for real sends.

**Title:** No automated tests exercise the real LLM calls in discovery_service/framework_service
**Priority:** P2
**Context:** backend/tests/test_agent_pipeline.py covers the deterministic logic (dedup constraint, JSON parsing, email rendering/escaping, the agent_candidate canvas filter, and the pipeline's skip/fail state transitions via fakes) but nothing exercises discover_open()'s or synthesize_framework()'s actual Claude calls — those were verified manually (live, real API calls) during the session that shipped this, not via committed tests. If the prompt or output shape ever needs tuning, there's no regression safety net for quality, only for plumbing.

## Ingestion

**Title:** Add AssemblyAI diarized transcription fallback for TikTok / caption-less YouTube
**Priority:** P1
**Context:** yt-dlp's audio path stays bot-blocked for TikTok (and caption-less YouTube) even via residential proxy. Scoped in ROADMAP.md under "Next: AssemblyAI diarized fallback". Current mitigation (v1.0.0.0) degrades TikTok to an oEmbed title/author/thumbnail card instead of a hard failure, but doesn't produce a transcript.

**Title:** Refresh X_COOKIES_B64 in Render
**Priority:** P0
**Context:** The configured X session cookie has been logged out remotely (health check reports "ok" but X still rejects the session). Blocks X Article extraction for any account-gated content. Re-export per docs/x-cookies-setup.md and update the Render env var.

**Title:** Bare-t.co-link tweets that resolve to an X Article can produce a placeholder "Tweet Content Missing" summary
**Priority:** P2
**Context:** Found during post-deploy verification of v1.0.0.0 (2026-07-18), re-ingesting x.com/i/status/2076382497005281541. Traced the actual mechanism: this tweet's body is *only* a bare `t.co` link (no caption); `_extract_tweet()` detects that, resolves it, finds it points at `x.com/i/article/...`, and delegates to `_extract_x_article()`. That node landed on `status="done"` with a "Tweet Content Missing" LLM-generated title — real evidence content was blank when the summarizer ran, since that's not a title a real tweet would produce. Locally (no X_COOKIES_B64 configured), the same URL correctly raises `X_LOGIN_REQUIRED` — so the failure mode is specific to prod's cookie/session state, not a code path that's blindly broken. The node itself has since disappeared from `/api/graph` (128 nodes total either way) — likely deleted via the UI while testing, so there's nothing left to inspect further. Scope is narrower than first thought: only affects bare-link tweets that resolve to an Article, not tweets generally (3 other tweet re-tries checked in the same window all landed with real, substantive titles). Needs a fresh repro (or prod log/DB access) to actually pin down, rather than more guessing.

## Design

**Title:** Swap remaining emoji icons in `getTypeIcon()` (canvas card type icons) for the Clay icon sprite
**Priority:** P3
**Context:** Noticed during the v1.2.1.0 icon rollout (header, mobile tabs, close/delete buttons). `getTypeIcon()` in `frontend/static/app.js` still maps youtube/tiktok/instagram/webpage/note/text/image/podcast to Unicode glyphs — `document`/`image`/`podcast` are real color emoji (📄🖼🎙), the rest are plain monochrome symbols that already inherit theme color fine. `frontend/static/icons.svg` has 4 unused symbols (`tacit-video`/`article`/`social`/`pdf`) that look intended for this, but don't map 1:1 onto the 9 existing type keys — needs a grouping decision before swapping, not a straight substitution like the rest of the rollout.

## Backend

**Title:** No rate limiting on public, DB-backed routes (`/api/landing/recent-drops`, `/t/{id}`, `/s/{id}`, `/api/graph/public/{token}`)
**Priority:** P3
**Context:** Flagged by security review while shipping the "Fresh off the canvas" landing board (v1.3.0.0). `app.state.limiter` (slowapi) is configured at startup but never applied via `@limiter.limit(...)` to any route — pre-existing gap across all public unauthenticated routes, not introduced by this feature, but the new landing endpoint adds one more DB-query-per-request surface to it. Not urgent at current traffic; worth fixing app-wide in one pass rather than per-route.

## Completed
