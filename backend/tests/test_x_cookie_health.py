"""Tests for the hardened _x_cookie_health() live probe.

Regression coverage for an incident (2026-08-06) where two tweet ingests
failed with "Could not authenticate you" from X's GraphQL API while
/api/debug/tweet's x_account_health reported both configured accounts as
"ok". The old check only inspected the cookie file locally (present? has an
auth_token? not past its recorded expiry?) -- it never asked X whether the
session was still accepted. X had revoked the session server-side without
touching the cookie's own expiry field, so "ok" was wrong.

Fix: once the local checks pass, _x_cookie_health() makes one live GraphQL
request (via _x_cookie_session_rejected) against a permanent, real tweet
(@jack's first tweet, id 20) using those cookies. Only a specific "could not
authenticate you" response downgrades the verdict to "revoked" -- any other
failure (network blip, rate limit) must NOT be treated as revoked, since
that would send someone re-exporting cookies that were never the problem.
"""

import time
from unittest.mock import patch

import pytest

from backend.app.services.ingestion_service import IngestionService


@pytest.fixture
def svc():
    return IngestionService()


VALID_COOKIES = [
    {"name": "auth_token", "value": "abc123", "expires": -1},
]

EXPIRED_COOKIES = [
    {"name": "auth_token", "value": "abc123", "expires": time.time() - 3600},
]

NO_AUTH_COOKIE = [
    {"name": "ct0", "value": "xyz", "expires": -1},
]


def test_not_configured_short_circuits_before_any_live_check(svc):
    """No cookiefile at all -- must not even try the live probe."""
    with patch.object(svc, "_x_cookie_session_rejected") as mock_probe:
        status = svc._x_cookie_health({})
    assert status == "not_configured"
    mock_probe.assert_not_called()


def test_missing_auth_cookie_short_circuits_before_any_live_check(svc):
    with patch.object(svc, "_netscape_cookiefile_to_playwright", return_value=NO_AUTH_COOKIE), \
         patch.object(svc, "_x_cookie_session_rejected") as mock_probe:
        status = svc._x_cookie_health({"cookiefile": "/tmp/fake"})
    assert status == "missing_auth_cookie"
    mock_probe.assert_not_called()


def test_expired_cookie_short_circuits_before_any_live_check(svc):
    with patch.object(svc, "_netscape_cookiefile_to_playwright", return_value=EXPIRED_COOKIES), \
         patch.object(svc, "_x_cookie_session_rejected") as mock_probe:
        status = svc._x_cookie_health({"cookiefile": "/tmp/fake"})
    assert status == "expired"
    mock_probe.assert_not_called()


def test_valid_locally_but_live_probe_rejected_reports_revoked(svc):
    """The exact bug this fixes: local checks pass, but X actually rejects
    the session live -- must report "revoked", not "ok"."""
    with patch.object(svc, "_netscape_cookiefile_to_playwright", return_value=VALID_COOKIES), \
         patch.object(svc, "_x_cookie_session_rejected", return_value=True):
        status = svc._x_cookie_health({"cookiefile": "/tmp/fake"})
    assert status == "revoked"


def test_valid_locally_and_live_probe_accepted_reports_ok(svc):
    with patch.object(svc, "_netscape_cookiefile_to_playwright", return_value=VALID_COOKIES), \
         patch.object(svc, "_x_cookie_session_rejected", return_value=False):
        status = svc._x_cookie_health({"cookiefile": "/tmp/fake"})
    assert status == "ok"


def test_session_rejected_true_only_for_specific_auth_error(svc):
    """A genuinely revoked session must be detected from the real error text
    X's API returns -- not just any failure of the probe call."""
    with patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
        mock_ydl = mock_ydl_cls.return_value.__enter__.return_value
        with patch("yt_dlp.extractor.twitter.TwitterIE") as mock_ie_cls:
            mock_ie_cls.return_value._extract_status.side_effect = Exception(
                "ERROR: [twitter] 20: Could not authenticate you; please report this issue"
            )
            rejected = svc._x_cookie_session_rejected({"cookiefile": "/tmp/fake"})
    assert rejected is True


def test_session_rejected_false_for_unrelated_failure(svc):
    """A transient/unrelated error (network blip, rate limit) must NOT be
    misreported as a revoked session -- that would send someone chasing the
    wrong fix (re-exporting cookies that were never the problem)."""
    with patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
        mock_ydl = mock_ydl_cls.return_value.__enter__.return_value
        with patch("yt_dlp.extractor.twitter.TwitterIE") as mock_ie_cls:
            mock_ie_cls.return_value._extract_status.side_effect = Exception("Connection reset by peer")
            rejected = svc._x_cookie_session_rejected({"cookiefile": "/tmp/fake"})
    assert rejected is False


def test_session_rejected_false_when_probe_succeeds(svc):
    with patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
        mock_ydl = mock_ydl_cls.return_value.__enter__.return_value
        with patch("yt_dlp.extractor.twitter.TwitterIE") as mock_ie_cls:
            mock_ie_cls.return_value._extract_status.return_value = {"user": {"name": "jack"}}
            rejected = svc._x_cookie_session_rejected({"cookiefile": "/tmp/fake"})
    assert rejected is False
