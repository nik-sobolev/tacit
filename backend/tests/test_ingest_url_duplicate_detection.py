"""Tests for chat's "ingest_url" tool detecting duplicates and telling the canvas.

Regression coverage for a reported gap (2026-08-06): adding a URL already on
the canvas via the URL bar already highlights the existing card (toast +
pan + pulse, see submitUrl() in app.js). Doing the same via chat only
returned {"duplicate": True, ...} as tool output for the LLM to describe in
text -- nothing was appended to `actions`, so nothing happened visually.

Also covers the accompanying fix: the duplicate check used to be an exact
string match on NodeDB.url, so youtu.be/X and youtube.com/watch?v=X (the
same video, different URL shape) wouldn't be caught as duplicates of each
other -- now both go through normalize_url() first, matching what
submitUrl()'s own client-side check already did in JS.

Uses the object.__new__(TacitEngine) pattern from
test_engine_deferred_extraction.py to skip the real __init__ (Anthropic
client, ChromaDB) -- ingest_url's duplicate-check branch only touches
self.db and self._current_user_id before returning early.
"""

import uuid
from datetime import datetime

from backend.app.core.engine import TacitEngine
from backend.app.db.database import NodeDB

USER_ID = "user-1"


def _engine(db):
    engine = object.__new__(TacitEngine)
    engine.db = db
    engine._current_user_id = USER_ID
    return engine


def _make_node(db, **overrides):
    defaults = dict(
        id=str(uuid.uuid4()), user_id=USER_ID, type="youtube", title="A video",
        status="done", tags=[], node_meta={}, created_at=datetime.utcnow(),
    )
    defaults.update(overrides)
    with db.session_scope() as session:
        session.add(NodeDB(**defaults))
    return defaults["id"]


def test_exact_duplicate_url_emits_duplicate_found_action(db):
    existing_id = _make_node(db, url="https://www.youtube.com/watch?v=abc123")
    actions = []

    result = _engine(db)._execute_tool("ingest_url", {"url": "https://www.youtube.com/watch?v=abc123"}, actions)

    assert result["duplicate"] is True
    assert result["node_id"] == existing_id
    assert actions == [{"type": "duplicate_found", "node_id": existing_id}]


def test_youtu_be_variant_is_caught_as_duplicate_of_youtube_com_watch_url(db):
    """The exact bug this fixes: youtu.be and youtube.com/watch?v= are the
    same video but different strings -- a bare exact match would miss this."""
    existing_id = _make_node(db, url="https://www.youtube.com/watch?v=abc123")
    actions = []

    result = _engine(db)._execute_tool("ingest_url", {"url": "https://youtu.be/abc123"}, actions)

    assert result["duplicate"] is True
    assert result["node_id"] == existing_id
    assert actions == [{"type": "duplicate_found", "node_id": existing_id}]


def test_no_duplicate_action_when_url_is_genuinely_new(db):
    _make_node(db, url="https://www.youtube.com/watch?v=abc123")
    actions = []

    result = _engine(db)._execute_tool("ingest_url", {"url": "https://www.youtube.com/watch?v=totally-different"}, actions)

    assert "duplicate" not in result
    assert actions == []
