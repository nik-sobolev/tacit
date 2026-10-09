"""Tests for the keyword landing pages (backend/app/seo_pages.py).

Each test pins one rule from the playbook in that module's docstring, so an
edit that breaks a rule (thins a page below 500 words, drifts the h1 away from
the title, drops a cross-link) fails here instead of quietly in search rankings.

Routes are hit through TestClient(app) *without* a `with` block, which skips
the app's startup events (vector DB, LLM client init) -- these routes don't
need them, and it still exercises real routing, so a path collision with
another route would show up here.
"""

import asyncio
import json
import re

import pytest
from fastapi.testclient import TestClient

from backend.app import seo_pages
from backend.app.main import app, sitemap_xml, llms_txt, robots_txt

client = TestClient(app)

ALL_SLUGS = [p["slug"] for p in seo_pages.PAGES]
REQUIRED_TERMS = [
    "second brain",
    "knowledge management",
    "bookmark",
    "ai bookmarking solution",
    "copy and post",
    "publish",
    "newsletter",
]


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


def _h1s(out: str):
    return re.findall(r"<h1>(.*?)</h1>", out, re.S)


def _title(out: str):
    return re.search(r"<title>(.*?)</title>", out, re.S).group(1)


def test_every_target_term_has_its_own_page_title():
    titles = " ".join(p["h1"].lower() for p in seo_pages.PAGES)
    for term in REQUIRED_TERMS:
        assert term in titles, f"no page targets {term!r} in its title"


def test_slugs_are_unique():
    assert len(ALL_SLUGS) == len(set(ALL_SLUGS))


@pytest.mark.parametrize("slug", ALL_SLUGS)
def test_page_serves_with_one_h1_matching_title(slug):
    resp = client.get(f"/{slug}")
    assert resp.status_code == 200
    out = resp.text
    h1s = _h1s(out)
    assert len(h1s) == 1
    assert _title(out) == f"{h1s[0]} | Tacit"
    assert f'<link rel="canonical" href="{seo_pages.page_url(slug)}">' in out


@pytest.mark.parametrize("slug", ALL_SLUGS)
def test_page_has_at_least_500_words(slug):
    assert seo_pages.page_word_count(seo_pages.PAGES_BY_SLUG[slug]) >= 500


@pytest.mark.parametrize("slug", ALL_SLUGS)
def test_page_copy_has_no_em_dashes(slug):
    # House style for these pages: written like a person, no em-dash tics.
    assert "—" not in client.get(f"/{slug}").text.split("<body>")[1]


def test_topic_and_platform_pages_cross_link():
    for page in seo_pages.PAGES:
        out = client.get(f"/{page['slug']}").text
        targets = seo_pages.PLATFORM_PAGES if page["kind"] == "topic" else seo_pages.TOPIC_PAGES
        for other in targets:
            assert f'href="/{other["slug"]}"' in out, f"{page['slug']} missing link to {other['slug']}"
        assert f'href="/{seo_pages.GUIDES_SLUG}"' in out


def test_faq_jsonld_matches_visible_faqs():
    page = seo_pages.PAGES[0]
    out = seo_pages.build_seo_page_html(page)
    blocks = [
        json.loads(m)
        for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', out, re.S)
    ]
    faq = next(b for b in blocks if b["@type"] == "FAQPage")
    assert [q["name"] for q in faq["mainEntity"]] == [q for q, _ in page["faqs"]]


def test_guides_hub_links_every_page():
    resp = client.get("/guides")
    assert resp.status_code == 200
    for slug in ALL_SLUGS:
        assert f'href="/{slug}"' in resp.text


def test_head_request_supported():
    assert client.head("/second-brain-app").status_code == 200


def test_sitemap_lists_every_page(db):
    body = _run(sitemap_xml()).body.decode()
    assert f"<loc>{seo_pages.SITE}/guides</loc>" in body
    for slug in ALL_SLUGS:
        assert f"<loc>{seo_pages.page_url(slug)}</loc>" in body


def test_llms_txt_lists_every_page():
    body = _run(llms_txt()).body.decode()
    for slug in ALL_SLUGS:
        assert seo_pages.page_url(slug) in body


def test_robots_does_not_block_pages():
    body = _run(robots_txt()).body.decode()
    disallowed = [line.split(":", 1)[1].strip() for line in body.splitlines() if line.startswith("Disallow:")]
    for slug in ALL_SLUGS + ["guides"]:
        assert not any(f"/{slug}".startswith(d) for d in disallowed), slug


def test_landing_page_links_every_guide():
    from backend.app.main import frontend_path
    landing = (frontend_path / "landing.html").read_text()
    for slug in ALL_SLUGS + ["guides"]:
        assert f'href="/{slug}"' in landing
