"""Tests for the "Fresh off the canvas" landing-page board: the pure
formatter/transform helpers in backend/app/main.py, and the public
GET /api/landing/recent-drops endpoint.

The endpoint is exercised by calling the route function directly (via the
_run() helper below) rather than spinning up TestClient(app) — the handler
does no actual awaiting (db.run_with_retry is sync), and this repo's app has
real startup-event side effects (vector DB, LLM client init) that a full
TestClient(app) lifespan would trigger unnecessarily for what is otherwise a
plain function call. This matches the existing suite's style of calling
handlers/services directly against the `db` fixture rather than through HTTP.

_run() uses asyncio.get_event_loop().run_until_complete(), matching
test_webhook.py's own helper -- NOT asyncio.run(), which closes the default
event loop on exit and breaks that older-style helper for any test file that
runs afterward in the same pytest session.
"""

import asyncio
import uuid
from datetime import datetime, timedelta

from backend.app.core.usage import SUPERADMIN_USER_IDS
from backend.app.db.database import NodeDB
from backend.app.main import (
    _format_duration_seconds,
    _format_word_count_minutes,
    _format_relative_time,
    _landing_drop_length,
    _landing_drop_url,
    _landing_drop_creator,
    _node_to_landing_drop,
    landing_recent_drops,
)

OWNER_ID = next(iter(SUPERADMIN_USER_IDS))


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Pure formatters
# ---------------------------------------------------------------------------

def test_format_duration_seconds():
    assert _format_duration_seconds(1074) == "17m"
    assert _format_duration_seconds(6120) == "1h 42m"
    assert _format_duration_seconds(3600) == "1h"
    assert _format_duration_seconds(30) == "<1m"
    assert _format_duration_seconds(None) == ""
    assert _format_duration_seconds(0) == ""
    assert _format_duration_seconds("not a number") == ""


def test_format_word_count_minutes():
    assert _format_word_count_minutes(1800) == "9 min read"
    assert _format_word_count_minutes(50) == "1 min read"  # rounds up to a minimum of 1
    assert _format_word_count_minutes(None) == ""
    assert _format_word_count_minutes(0) == ""


def test_format_relative_time():
    now = datetime.utcnow()
    assert _format_relative_time(None) == ""
    assert _format_relative_time(now - timedelta(seconds=30)) == "just now"
    assert _format_relative_time(now - timedelta(minutes=45)) == "45m ago"
    assert _format_relative_time(now - timedelta(hours=2)) == "2h ago"
    assert _format_relative_time(now - timedelta(days=1)) == "Yesterday"
    assert _format_relative_time(now - timedelta(days=3)) == "3d ago"
    assert _format_relative_time(now - timedelta(days=10)) == "1w ago"


def test_landing_drop_length_per_type():
    assert _landing_drop_length("youtube", {"duration": 1074}) == "17m"
    assert _landing_drop_length("youtube", {}) == "Video"  # missing duration falls back
    assert _landing_drop_length("tiktok", {"duration": 90}) == "1m"
    assert _landing_drop_length("webpage", {"word_count": 1800}) == "9 min read"
    assert _landing_drop_length("webpage", {}) == "Article"
    assert _landing_drop_length("tweet", {}) == "1 post"
    assert _landing_drop_length("instagram", {}) == "1 post"
    assert _landing_drop_length("podcast", {"duration": 9999}) == "Episode"  # no real data, always static
    assert _landing_drop_length("note", {}) == "Note"


def test_landing_drop_url():
    node = NodeDB(id="node-1", type="youtube", node_meta={"video_id": "abc123"})
    assert _landing_drop_url(node) == "/yt/abc123"

    node_no_video_id = NodeDB(id="node-2", type="youtube", node_meta={})
    assert _landing_drop_url(node_no_video_id) == "/s/node-2"

    node_webpage = NodeDB(id="node-3", type="webpage", node_meta={})
    assert _landing_drop_url(node_webpage) == "/s/node-3"


def test_landing_drop_creator_per_type():
    assert _landing_drop_creator("youtube", {"uploader": "3Blue1Brown"}, "https://youtube.com/x") == "3Blue1Brown"
    assert _landing_drop_creator("youtube", {}, "https://youtube.com/x") == "Unknown"

    assert _landing_drop_creator("tweet", {"author": "Alex Kantrowitz", "handle": "kantrowitz"}, "https://x.com/x") == "Alex Kantrowitz"
    assert _landing_drop_creator("tweet", {"handle": "kantrowitz"}, "https://x.com/x") == "@kantrowitz"
    assert _landing_drop_creator("tweet", {}, "https://x.com/x") == "Unknown"

    # tiktok/instagram: primary yt-dlp+whisper path writes "uploader" (same key
    # as youtube); TikTok's oEmbed *fallback* path (tiktok.com only, never
    # instagram) writes "author" instead -- both must resolve correctly.
    assert _landing_drop_creator("tiktok", {"uploader": "someone"}, "https://tiktok.com/x") == "someone"
    assert _landing_drop_creator("tiktok", {"author": "someone"}, "https://tiktok.com/x") == "someone"
    assert _landing_drop_creator("instagram", {"uploader": "someone"}, "https://instagram.com/x") == "someone"
    assert _landing_drop_creator("instagram", {}, "https://instagram.com/x") == "Unknown"

    assert _landing_drop_creator("podcast", {"show": "Latent Space"}, "https://open.spotify.com/x") == "Latent Space"
    assert _landing_drop_creator("podcast", {}, "https://open.spotify.com/x") == "Unknown"

    assert _landing_drop_creator("webpage", {}, "https://www.stratechery.com/2024/post") == "stratechery.com"
    assert _landing_drop_creator("webpage", {}, "https://stratechery.com/2024/post") == "stratechery.com"
    assert _landing_drop_creator("webpage", {}, "") == "Unknown"

    assert _landing_drop_creator("note", {}, "") == "Your notes"


def test_node_to_landing_drop_topic_uses_first_tag_or_untagged():
    node = NodeDB(
        id="n-1", type="webpage", title="A post", url="https://example.com",
        tags=["agents", "llm"], created_at=datetime.utcnow(), node_meta={},
    )
    assert _node_to_landing_drop(node)["topic"] == "agents"

    node_no_tags = NodeDB(
        id="n-2", type="webpage", title="Another post", url="https://example.com",
        tags=[], created_at=datetime.utcnow(), node_meta={},
    )
    assert _node_to_landing_drop(node_no_tags)["topic"] == "Untagged"


def test_node_to_landing_drop_skips_degenerate_node():
    node = NodeDB(id="empty-1", type="webpage", title="", url="", tags=[], node_meta={})
    assert _node_to_landing_drop(node) is None


def test_node_to_landing_drop_prefers_processed_at_over_created_at():
    node = NodeDB(
        id="n-4", type="webpage", title="A post", url="https://example.com", tags=[],
        node_meta={}, created_at=datetime.utcnow() - timedelta(days=5),
        processed_at=datetime.utcnow() - timedelta(minutes=10),
    )
    assert _node_to_landing_drop(node)["when"] == "10m ago"


def test_node_to_landing_drop_filters_non_string_tags():
    node = NodeDB(
        id="n-5", type="webpage", title="A post", url="https://example.com",
        tags=["agents", None, 42, ["nested"]], created_at=datetime.utcnow(), node_meta={},
    )
    assert _node_to_landing_drop(node)["topic"] == "agents"


def test_node_to_landing_drop_unmapped_type_falls_back_to_article_category():
    # No live ingest path produces a type outside _LANDING_TYPE_CATEGORY's
    # keys today, but the schema comment on NodeDB.type lists historical
    # values (document/text) that aren't in the map -- confirm the default
    # doesn't crash or return an unexpected category.
    node = NodeDB(
        id="n-6", type="document", title="A post", url="https://example.com",
        tags=[], created_at=datetime.utcnow(), node_meta={},
    )
    assert _node_to_landing_drop(node)["category"] == "article"


def test_node_to_landing_drop_instagram_is_social_not_video():
    """Design spec's own color table groups Instagram under 'social' (with X),
    not 'video', even though NodeDB.type sits it next to youtube/tiktok."""
    node = NodeDB(
        id="ig-1", type="instagram", title="Reel", url="https://instagram.com/x",
        tags=[], created_at=datetime.utcnow(), node_meta={},
    )
    drop = _node_to_landing_drop(node)
    assert drop["category"] == "social"


def test_node_to_landing_drop_includes_thumbnail_and_no_summary_field():
    node = NodeDB(
        id="n-3", type="youtube", title="A video", url="https://youtube.com/x",
        thumbnail_url="https://i.ytimg.com/vi/x/hq.jpg", tags=[],
        created_at=datetime.utcnow(), node_meta={"uploader": "Someone", "video_id": "x"},
    )
    drop = _node_to_landing_drop(node)
    assert drop["thumbnail_url"] == "https://i.ytimg.com/vi/x/hq.jpg"
    assert drop["creator"] == "Someone"
    assert "summary" not in drop
    assert "tags" not in drop


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

def _make_node(db, **overrides):
    defaults = dict(
        id=str(uuid.uuid4()),
        user_id=OWNER_ID,
        type="webpage",
        title="A test article",
        content="Full article text.",
        url="https://example.com/a",
        status="done",
        shared=True,  # the endpoint requires explicit opt-in; see test_endpoint_excludes_unshared_nodes
        tags=["tag1"],
        node_meta={},
        created_at=datetime.utcnow(),
    )
    defaults.update(overrides)
    with db.session_scope() as session:
        session.add(NodeDB(**defaults))
    return defaults["id"]


def test_endpoint_excludes_unshared_nodes(db):
    """status=="done" means "finished processing," not "safe to publish" --
    a done-but-unshared node must never appear, even though it would have
    passed the pre-share-flag filter."""
    _make_node(db, title="Shared node", shared=True)
    _make_node(db, title="Explicitly unshared node", shared=False)
    # Omit `shared` entirely (not even in overrides) to exercise the actual
    # NodeDB column default, not just an explicit False -- a real new node
    # created by ingest never sets `shared` at insert time.
    with db.session_scope() as session:
        session.add(NodeDB(
            id=str(uuid.uuid4()), user_id=OWNER_ID, type="webpage",
            title="Default node", url="https://example.com/b", status="done",
            tags=[], node_meta={}, created_at=datetime.utcnow(),
        ))

    result = _run(landing_recent_drops())
    import json
    drops = json.loads(result.body)["drops"]

    assert len(drops) == 1
    assert drops[0]["title"] == "Shared node"


def test_endpoint_orders_newest_first_and_respects_limit(db):
    now = datetime.utcnow()
    ids_oldest_to_newest = []
    for i in range(20):
        node_id = _make_node(db, title=f"Article {i}", created_at=now - timedelta(hours=20 - i))
        ids_oldest_to_newest.append(node_id)

    result = _run(landing_recent_drops())
    import json
    drops = json.loads(result.body)["drops"]

    assert len(drops) == 16  # RECENT_DROPS_LIMIT
    # Newest node (last created) must be first.
    assert drops[0]["id"] == ids_oldest_to_newest[-1]
    assert drops[-1]["id"] == ids_oldest_to_newest[4]  # 20 nodes, newest 16 kept


def test_endpoint_orders_by_shared_at_not_created_at(db):
    """Regression: an old node marked shared today must jump to the front,
    ahead of a node ingested more recently but shared earlier. Ordering by
    created_at alone (the bug reported 2026-08-06 -- sharing a node with
    Garry Tan didn't move it to the top) would get this backwards."""
    now = datetime.utcnow()
    old_but_just_shared = _make_node(
        db, title="Old content, just shared",
        created_at=now - timedelta(days=30), shared_at=now,
    )
    newer_but_shared_earlier = _make_node(
        db, title="Newer content, shared a while ago",
        created_at=now - timedelta(days=5), shared_at=now - timedelta(days=10),
    )

    result = _run(landing_recent_drops())
    import json
    drops = json.loads(result.body)["drops"]

    assert [d["id"] for d in drops] == [old_but_just_shared, newer_but_shared_earlier]


def test_endpoint_falls_back_to_created_at_when_shared_at_is_null(db):
    """Nodes shared before shared_at existed (2026-08-06) have shared_at=NULL
    forever unless re-toggled -- they must still sort sensibly via
    created_at, not all tie together at the back."""
    now = datetime.utcnow()
    older = _make_node(db, title="Older, never re-shared", created_at=now - timedelta(days=2), shared_at=None)
    newer = _make_node(db, title="Newer, never re-shared", created_at=now - timedelta(days=1), shared_at=None)

    result = _run(landing_recent_drops())
    import json
    drops = json.loads(result.body)["drops"]

    assert [d["id"] for d in drops] == [newer, older]


def test_when_field_reflects_shared_at_not_processed_at(db):
    """The displayed "when" must match the sort key -- otherwise a node
    bumped to the front by a fresh share would still show a stale "weeks
    ago" from its original processing time, contradicting its own position."""
    now = datetime.utcnow()
    node = NodeDB(
        id=str(uuid.uuid4()), user_id=OWNER_ID, type="webpage",
        title="Old article, freshly shared", url="https://example.com/x",
        status="done", shared=True, tags=[], node_meta={},
        created_at=now - timedelta(days=60),
        processed_at=now - timedelta(days=60),
        shared_at=now - timedelta(minutes=5),
    )
    drop = _node_to_landing_drop(node)
    assert drop["when"] == "5m ago"


def test_endpoint_returns_empty_drops_on_empty_table(db):
    """Distinct from the DB-error-degrade case -- an empty (but healthy)
    table must also return {"drops": []}, not error."""
    result = _run(landing_recent_drops())
    import json
    body = json.loads(result.body)

    assert body == {"drops": []}
    assert result.status_code == 200


def test_endpoint_excludes_non_done_and_other_users(db):
    _make_node(db, title="Done node", status="done")
    _make_node(db, title="Pending node", status="pending")
    _make_node(db, title="Someone else's node", user_id="a-different-user")

    result = _run(landing_recent_drops())
    import json
    drops = json.loads(result.body)["drops"]

    assert len(drops) == 1
    assert drops[0]["title"] == "Done node"


def test_endpoint_does_not_hide_or_error_below_minimum(db):
    """The endpoint always returns what it has -- hiding below 4 items is
    frontend-only behavior, not an API contract."""
    _make_node(db, title="Only one node")

    result = _run(landing_recent_drops())
    import json
    drops = json.loads(result.body)["drops"]

    assert len(drops) == 1


def test_endpoint_degrades_to_empty_on_db_error(db, monkeypatch):
    monkeypatch.setattr(db, "run_with_retry", lambda fn: (_ for _ in ()).throw(RuntimeError("boom")))

    result = _run(landing_recent_drops())
    import json
    body = json.loads(result.body)

    assert body == {"drops": []}
    assert result.status_code == 200
