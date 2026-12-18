"""Tests for the "get_node_content" chat tool -- added after a real user
report: Ask Tacit could find a published transcript via search_canvas_nodes
(titles/URLs only) but had no way to actually READ it, so any question
needing specific quotes or exact details silently failed unless the user
manually pasted the transcript into chat. search_canvas_nodes's vector
search also only ever embeds the first 3000 chars of a node (see
graph_service.process_node's embed_text) -- irrelevant here since this tool
reads straight from NodeDB.content, not the vector DB's truncated copy.

TacitEngine is built via object.__new__ to skip __init__ (real Anthropic/
ChromaDB clients aren't needed) -- same pattern as
test_engine_deferred_extraction.py. Only the attributes _execute_tool's
"get_node_content" branch touches are set: db, _current_user_id.
"""

from backend.app.core.engine import TacitEngine
from backend.app.db.database import NodeDB


def _make_engine(db, user_id):
    e = object.__new__(TacitEngine)
    e.db = db
    e._current_user_id = user_id
    return e


def _make_node(db, node_id, user_id, content, title="A Title", summary="A summary"):
    with db.session_scope() as s:
        s.add(NodeDB(id=node_id, user_id=user_id, type="youtube", title=title,
                     content=content, summary=summary, status="done"))


class TestGetNodeContent:
    def test_returns_full_content_not_truncated(self, db):
        long_content = "word " * 20000  # ~100k chars, far past the 3000-char embed truncation
        _make_node(db, "node-1", "user-a", long_content)
        engine = _make_engine(db, "user-a")

        result = engine._execute_tool("get_node_content", {"node_id": "node-1"}, [])

        assert result["content"] == long_content
        assert result["truncated"] is False
        assert result["title"] == "A Title"
        assert result["summary"] == "A summary"

    def test_missing_node_id_errors(self, db):
        engine = _make_engine(db, "user-a")
        result = engine._execute_tool("get_node_content", {}, [])
        assert "error" in result

    def test_nonexistent_node_errors(self, db):
        engine = _make_engine(db, "user-a")
        result = engine._execute_tool("get_node_content", {"node_id": "does-not-exist"}, [])
        assert "error" in result

    def test_cannot_read_another_users_node(self, db):
        """Ownership check -- a node_id the model somehow has (e.g. a stale
        reference) must never leak another user's content."""
        _make_node(db, "node-2", "user-a", "secret content")
        engine = _make_engine(db, "user-b")

        result = engine._execute_tool("get_node_content", {"node_id": "node-2"}, [])
        assert "error" in result
        assert "content" not in result

    def test_extremely_long_content_is_capped_with_flag_set(self, db):
        huge_content = "x" * 500_000
        _make_node(db, "node-3", "user-a", huge_content)
        engine = _make_engine(db, "user-a")

        result = engine._execute_tool("get_node_content", {"node_id": "node-3"}, [])
        assert len(result["content"]) == 400_000
        assert result["truncated"] is True
