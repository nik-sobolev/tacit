"""Tests for build_transcript_html's JSON-LD structured data (added for SEO/AEO --
Google and AI answer engines parse schema.org VideoObject far more reliably than
prose) and a stored-XSS fix found while testing it.

The XSS bug predates the JSON-LD work: the LinkedIn-share clipboard script
interpolated a video/tweet title into a <script> block via json.dumps() without
escaping "</" -- a title containing "</script><script>...</script>" (fully
attacker-controlled: titles come from YouTube/X metadata) would break out of the
script tag and run arbitrary JS for every visitor. Fixed alongside the new
JSON-LD block, which needed the same escaping.
"""

import json

from backend.app.main import build_transcript_html, _is_low_quality_title


def _extract_jsonld(html_out: str):
    start = html_out.find("application/ld+json")
    assert start != -1, "no JSON-LD script tag found"
    ld_start = html_out.find(">", start) + 1
    ld_end = html_out.find("</script>", ld_start)
    return json.loads(html_out[ld_start:ld_end])


def test_video_page_emits_valid_video_object_jsonld():
    data = {
        "title": "But what is a neural network? (3Blue1Brown)",
        "summary": "This video explains neural networks in an intuitive way.",
        "content": "full transcript text",
        "url": "https://www.youtube.com/watch?v=aircAruvnKk",
        "thumbnail_url": "https://i.ytimg.com/vi/aircAruvnKk/maxresdefault.jpg",
        "meta": {
            "video_id": "aircAruvnKk",
            "uploader": "3Blue1Brown",
            "upload_date": "20171005",
            "duration": 1074,
        },
    }
    out = build_transcript_html(
        data,
        "https://www.trytacit.app/yt/aircAruvnKk/but-what-is-a-neural-network-3blue1brown",
        "https://www.trytacit.app/yt/aircAruvnKk?format=md",
    )
    ld = _extract_jsonld(out)
    assert ld["@type"] == "VideoObject"
    assert ld["name"] == data["title"]
    assert ld["uploadDate"] == "2017-10-05"
    assert ld["duration"] == "PT17M54S"
    assert ld["embedUrl"] == "https://www.youtube.com/embed/aircAruvnKk"
    assert ld["creator"] == {"@type": "Person", "name": "3Blue1Brown"}


def test_non_video_page_omits_jsonld_entirely():
    """A /s/ article-type node (no video_id) shouldn't emit VideoObject markup --
    there's no video to describe, and a bad/empty schema block is worse than none."""
    data = {
        "title": "Some article", "summary": "summary text", "content": "body",
        "url": "https://example.com/a", "thumbnail_url": None,
        "meta": {},
    }
    out = build_transcript_html(
        data, "https://www.trytacit.app/s/n1/some-article", "https://www.trytacit.app/s/n1?format=md",
    )
    assert "application/ld+json" not in out


def test_missing_optional_fields_omitted_not_null():
    """duration/upload_date/uploader are all optional on a node -- schema.org
    (and consumers) prefer an absent key over an explicit null/empty value."""
    data = {
        "title": "A video", "summary": "sum", "content": "",
        "url": "https://www.youtube.com/watch?v=XXXXXXXXXXX", "thumbnail_url": "",
        "meta": {"video_id": "XXXXXXXXXXX"},
    }
    out = build_transcript_html(
        data, "https://www.trytacit.app/yt/XXXXXXXXXXX/a-video", "https://www.trytacit.app/yt/XXXXXXXXXXX?format=md",
    )
    ld = _extract_jsonld(out)
    assert "duration" not in ld
    assert "uploadDate" not in ld
    assert "creator" not in ld


def test_malicious_title_cannot_break_out_of_script_tags():
    """Regression test for the stored-XSS bug: a title/uploader containing
    "</script><script>...</script>" must not produce a raw, executable script
    tag anywhere in the page -- neither in the new JSON-LD block nor in the
    pre-existing LinkedIn clipboard-copy script."""
    data = {
        "title": 'Evil</script><script>alert(1)</script>"title',
        "summary": "sum", "content": "",
        "url": "https://www.youtube.com/watch?v=YYYYYYYYYYY",
        "thumbnail_url": "https://img/y.jpg",
        "meta": {
            "video_id": "YYYYYYYYYYY", "duration": 60, "upload_date": "20200101",
            "uploader": 'Evil</script><script>pwn()</script>Corp',
        },
    }
    out = build_transcript_html(
        data, "https://www.trytacit.app/yt/YYYYYYYYYYY/evil", "https://www.trytacit.app/yt/YYYYYYYYYYY?format=md",
    )
    assert "<script>alert(1)</script>" not in out
    assert "<script>pwn()</script>" not in out
    ld = _extract_jsonld(out)
    assert ld["name"] == data["title"]
    assert ld["creator"]["name"] == data["meta"]["uploader"]


class TestSitemapQualityFilter:
    """_is_low_quality_title keeps thin/broken ingestions out of sitemap.xml --
    found while diagnosing a 0-click, 690-impression Search Console report:
    3 of 51 sitemap entries were fallback-titled or explicitly-failed nodes,
    diluting the site's quality signal for every real transcript alongside them."""

    def test_fallback_title_is_low_quality(self):
        assert _is_low_quality_title("YouTube Video abc123", "abc123") is True

    def test_content_unavailable_is_low_quality(self):
        assert _is_low_quality_title("Some Video (Content Unavailable)", "abc123") is True
        assert _is_low_quality_title("content unavailable", "abc123") is True

    def test_empty_or_missing_title_is_low_quality(self):
        assert _is_low_quality_title("", "abc123") is True
        assert _is_low_quality_title("   ", "abc123") is True
        assert _is_low_quality_title(None, "abc123") is True

    def test_real_title_is_not_low_quality(self):
        assert _is_low_quality_title("Naval on Founders and AI Scaling", "abc123") is False
        # Coincidentally containing "video" or the id shouldn't false-positive
        assert _is_low_quality_title("My YouTube Video Strategy for abc123", "abc123") is False
