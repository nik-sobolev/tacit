"""Tests for GraphService.get_graph()'s node ordering.

Regression coverage for a bug reported 2026-08-06: the canvas (desktop and
mobile) had no reliable chronological order. get_graph() had no ORDER BY at
all, so node order was whatever the DB happened to return -- undefined by SQL
semantics, not a guarantee. The mobile view (a real DOM-ordered flex list,
unlike desktop's free-form canvas) depended on this incidental order looking
newest-first, which could silently break the moment the DB returned rows in
a different order.

Fix: get_graph() now explicitly orders by created_at descending, with
nullslast() since the column has no NOT NULL constraint and Postgres's
default NULLS FIRST on DESC would otherwise put a null-timestamp row first.
"""

import uuid
from datetime import datetime, timedelta
from unittest.mock import MagicMock

from backend.app.db.database import NodeDB
from backend.app.services.graph_service import GraphService

USER_ID = "user-1"


def _service():
    return GraphService(vector_service=MagicMock(), client=MagicMock(), model="test-model")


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


def test_get_graph_returns_nodes_newest_first(db):
    now = datetime.utcnow()
    old_id = _make_node(db, created_at=now - timedelta(days=5))
    new_id = _make_node(db, created_at=now)
    mid_id = _make_node(db, created_at=now - timedelta(days=1))

    result = _service().get_graph(user_id=USER_ID)

    assert [n["id"] for n in result["nodes"]] == [new_id, mid_id, old_id]


def test_get_graph_sorts_null_created_at_last(db):
    """A node with no created_at must not jump to the front -- Postgres's
    default NULLS FIRST on DESC would do exactly that without nullslast().

    NodeDB.created_at has a Python-side `default=datetime.utcnow`, which
    SQLAlchemy applies any time the value is None at flush -- including if
    you pass created_at=None explicitly, since ORM inserts can't otherwise
    distinguish "unset" from "None". A genuine NULL row (the only way this
    can happen for real: a pre-ORM row, a raw SQL insert, a future migration)
    has to bypass that default via a bulk UPDATE instead of the constructor.
    """
    now = datetime.utcnow()
    newest_id = _make_node(db, created_at=now)
    null_id = _make_node(db, created_at=now)  # placeholder value, overwritten below
    oldest_id = _make_node(db, created_at=now - timedelta(days=10))

    with db.session_scope() as session:
        session.query(NodeDB).filter_by(id=null_id).update({NodeDB.created_at: None})

    result = _service().get_graph(user_id=USER_ID)

    assert [n["id"] for n in result["nodes"]] == [newest_id, oldest_id, null_id]


def test_get_graph_still_filters_by_user_and_type(db):
    """The new order_by must not disturb the existing filters."""
    mine_id = _make_node(db, user_id=USER_ID, type="webpage")
    _make_node(db, user_id="someone-else", type="webpage")
    _make_node(db, user_id=USER_ID, type="youtube")

    result = _service().get_graph(user_id=USER_ID, types=["webpage"])

    assert [n["id"] for n in result["nodes"]] == [mine_id]
