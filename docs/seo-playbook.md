# SEO playbook

Based on a local-SEO playbook that took a cleaning business from #100 to #3
for "maid service" and #14 to #2 for "house cleaning service near me." Seven
steps, nothing clever. Here's how each one maps to Tacit and what's done.

| # | Step | Tacit version | Status |
|---|------|---------------|--------|
| 1 | One page per service, each with its own URL | One page per search term, in `backend/app/seo_pages.py` | Done |
| 2 | Title tag = service in city, state | Title = the search term, said plainly, then `\| Tacit` | Done |
| 3 | H1 matches the title | Enforced by `tests/test_seo_pages.py` | Done |
| 4 | 500+ words, written like a human, answering real questions | Every page is 500+ words (enforced in tests) and ends in an FAQ, mirrored as FAQPage JSON-LD | Done |
| 5 | Link pages together: services to cities, cities to services | Topic pages link all platform pages (LinkedIn, X, Substack) and vice versa; `/guides` hub links everything; homepage footer links every page | Done |
| 6 | Google Business Profile filled out 100% | The SaaS version is your listings. See below | Manual |
| 7 | Ask every happy customer for a review | See below. This is half the work | Manual |

## Pages

| Search term | URL |
|---|---|
| second brain | `/second-brain-app` |
| knowledge management | `/knowledge-management` |
| bookmark | `/bookmark-manager` |
| AI bookmarking solution | `/ai-bookmarking` |
| copy and post | `/copy-and-post` |
| publish | `/publish` |
| newsletter | `/newsletter-research` |
| (platform) LinkedIn | `/for/linkedin` |
| (platform) X | `/for/x` |
| (platform) Substack | `/for/substack` |
| hub | `/guides` |

All of them are in `/sitemap.xml` and `/llms.txt`.

Adding a page: add an entry to `PAGES` in `seo_pages.py`. Routes, sitemap,
llms.txt, hub, and cross-links pick it up automatically. Add the link to the
footer `<nav aria-label="Guides">` in `frontend/static/landing.html` too (a
test checks this). Only describe features that exist; Tacit doesn't post to
social networks or newsletter platforms, and the pages say so.

## Step 6: profiles, filled out completely

There's no Google Business Profile for a web app, but the same idea applies:
every place that describes Tacit should be complete and consistent (same name,
same one-line description, same URL, real screenshots).

- [ ] Google Search Console: verify `trytacit.app`, submit `/sitemap.xml`, request indexing for each page in the table above
- [ ] Bing Webmaster Tools: same (also feeds ChatGPT search and Copilot)
- [ ] Chrome Web Store listing: replace the stale description (see `browser-extension/STORE_LISTING.md`), add all screenshots
- [ ] Product Hunt product page
- [ ] G2, Capterra, AlternativeTo, SaaSHub: claim/create listings, list under "knowledge management", "bookmark manager", "note-taking"
- [ ] Add every profile URL you create to `sameAs` in `_org_ld()` in `seo_pages.py`

## Step 7: ask for reviews

The playbook's line: "this is half of local seo and everyone skips it."

- [ ] Ask every user who's saved 20+ items, or emailed something nice, for a review on the Chrome Web Store, Product Hunt, or G2. One direct ask, with the link
- [ ] Put the ask in onboarding emails after the first week of use
- [ ] Don't write reviews yourself, and don't add review/rating schema to the site unless the reviews are real and shown on the page. Google penalizes both
