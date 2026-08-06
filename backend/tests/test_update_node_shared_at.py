"""Tests for PUT /api/nodes/{id} setting shared_at when a node is (re-)shared.

Regression coverage for a bug reported 2026-08-06: the "Fresh off the canvas"
landing board sorted by NodeDB.created_at, so sharing an old node didn't move
it to the front -- only a node's original ingest date mattered, never when it
was actually shared. Fix (see backend/app/main.py's landing query) sorts by
shared_at instead; this file covers the other half, that update_node() in
graph.py actually stamps shared_at whenever `shared` is set True.
"""

import asyncio
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.app.api.graph import update_node, NodeUpdateRequest
from backend.app.db.database import NodeDB, get_database

USER_ID = "user-1"


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


def _fake_request():
    graph_service = MagicMock()
    graph_service._node_to_dict.side_effect = lambda n: {"id": n.id, "shared": n.shared}
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(graph_service=graph_service)))


def _make_node(db, **overrides):
    defaults = dict(
        id=str(uuid.uuid4()), user_id=USER_ID, type="webpage", title="A node",
        url="https://example.com/a", status="done", tags=[], node_meta={},
        created_at=datetime.utcnow(),
    )
    defaults.update(overrides)
    with db.session_scope() as session:
        session.add(NodeDB(**defaults))
    return defaults["id"]


def test_sharing_a_node_stamps_shared_at(db):
    node_id = _make_node(db, shared=False, shared_at=None)

    _run(update_node(_fake_request(), node_id, NodeUpdateRequest(shared=True), {"id": USER_ID}))

    with get_database().session_scope() as session:
        node = session.query(NodeDB).filter_by(id=node_id).first()
        assert node.shared is True
        assert node.shared_at is not None
        assert node.shared_at > datetime.utcnow() - timedelta(seconds=10)


def test_reshare_refreshes_shared_at(db):
    """Toggling shared back on (even if it was already on) is how a user
    deliberately bumps a node back to the front -- must always refresh, not
    just set-once."""
    stale = datetime.utcnow() - timedelta(days=30)
    node_id = _make_node(db, shared=True, shared_at=stale)

    _run(update_node(_fake_request(), node_id, NodeUpdateRequest(shared=True), {"id": USER_ID}))

    with get_database().session_scope() as session:
        node = session.query(NodeDB).filter_by(id=node_id).first()
        assert node.shared_at > stale + timedelta(days=29)


def test_unsharing_leaves_shared_at_untouched(db):
    """A hidden node's shared_at is never read by the landing query, so
    there's no need to clear it -- and clearing it would lose the timestamp
    if the same share is toggled back on immediately after by mistake."""
    original = datetime.utcnow() - timedelta(days=1)
    node_id = _make_node(db, shared=True, shared_at=original)

    _run(update_node(_fake_request(), node_id, NodeUpdateRequest(shared=False), {"id": USER_ID}))

    with get_database().session_scope() as session:
        node = session.query(NodeDB).filter_by(id=node_id).first()
        assert node.shared is False
        assert node.shared_at == original


def test_updating_other_fields_does_not_touch_shared_at(db):
    node_id = _make_node(db, shared=False, shared_at=None)

    _run(update_node(_fake_request(), node_id, NodeUpdateRequest(title="Renamed"), {"id": USER_ID}))

    with get_database().session_scope() as session:
        node = session.query(NodeDB).filter_by(id=node_id).first()
        assert node.title == "Renamed"
        assert node.shared_at is None
