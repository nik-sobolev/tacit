"""Regression test for extracting tweet content from browser-extension-captured DOM.

Live incident: a user logged into X, saved a plain tweet via the Save to
Tacit extension, and got "Processing failed" anyway. extract_from_html() ran
the captured HTML through trafilatura, which is built for <article>/<p>
blog-shaped pages — a tweet's actual DOM (deeply nested, JS-driven, no
semantic article/paragraph tags) doesn't match that shape, so it found
nothing even with real, authenticated content in hand.
_extract_tweet_from_dom() reads X's own data-testid hooks directly instead.
"""

from app.services.ingestion_service import IngestionService

TWEET_HTML = """
<html><body>
<div>page chrome here, nav, sidebar, etc</div>
<main>
<article data-testid="tweet">
  <div data-testid="User-Name">EP <span>@eptwts</span></div>
  <div data-testid="tweetText"><span>the consensus on self-hosted agents is</span><span> that they're simply coding tools</span></div>
</article>
<article data-testid="tweet">
  <div data-testid="User-Name">Someone Else <span>@replyguy</span></div>
  <div data-testid="tweetText">this is a reply further down the thread, not the main tweet</div>
</article>
</main>
</body></html>
"""

NON_TWEET_HTML = """
<html><head><title>Some Article</title></head>
<body><article><p>A regular blog post with plenty of real paragraph content that
trafilatura should have no trouble finding on its own, since this is exactly the
shape it expects to see.</p></article></body></html>
"""


def _svc():
    return object.__new__(IngestionService)


def test_extract_from_html_pulls_tweet_text_via_dom_hooks():
    result = _svc().extract_from_html("https://x.com/eptwts/status/123", TWEET_HTML)

    assert "consensus on self-hosted agents" in result["content"]
    assert "reply further down the thread" not in result["content"], \
        "must use the first/primary tweet, not a reply further down the DOM"
    assert result["metadata"]["extracted_via"] == "extension_html_dom"
    assert result["metadata"]["handle"] == "eptwts"


def test_extract_from_html_falls_back_when_no_tweet_markup_found():
    # An X URL whose captured HTML has no data-testid="tweet" (e.g. an X
    # Article's reader-view layout) must still go through generic extraction
    # instead of coming back empty.
    result = _svc().extract_from_html("https://x.com/i/article/123", NON_TWEET_HTML)

    assert "regular blog post" in result["content"]
    assert result["metadata"]["extracted_via"] == "extension_html"


def test_extract_from_html_non_x_domain_skips_dom_extraction():
    result = _svc().extract_from_html("https://example.com/post", NON_TWEET_HTML)

    assert "regular blog post" in result["content"]
    assert result["metadata"]["extracted_via"] == "extension_html"
