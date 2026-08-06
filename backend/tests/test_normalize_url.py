"""Tests for normalize_url() -- the Python port of frontend/static/app.js's
normalizeUrl(), kept deliberately in sync so server-side duplicate detection
(ingest.py's /ingest endpoint, engine.py's chat ingest_url tool) catches the
same URL-shape variants the client already recognized as duplicates.
"""

from backend.app.services.ingestion_service import normalize_url


def test_youtube_watch_url_unchanged():
    assert normalize_url("https://www.youtube.com/watch?v=abc123") == "https://www.youtube.com/watch?v=abc123"


def test_youtu_be_short_link_matches_canonical_watch_url():
    assert normalize_url("https://youtu.be/abc123") == normalize_url("https://www.youtube.com/watch?v=abc123")


def test_youtube_extra_query_params_ignored():
    assert normalize_url("https://youtube.com/watch?v=abc123&t=30s") == normalize_url("https://www.youtube.com/watch?v=abc123")


def test_trailing_slash_stripped():
    assert normalize_url("https://example.com/page/") == normalize_url("https://example.com/page")


def test_case_insensitive():
    assert normalize_url("HTTPS://Example.com/Page") == normalize_url("https://example.com/page")


def test_different_videos_are_not_equal():
    assert normalize_url("https://youtu.be/abc123") != normalize_url("https://youtu.be/xyz789")


def test_malformed_url_does_not_raise():
    # best-effort fallback, never crashes the caller's duplicate check
    normalize_url("not a url at all")
