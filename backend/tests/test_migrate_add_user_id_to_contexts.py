"""Regression test for a production incident (2026-08-05): the startup schema
migration used ONE connection shared across every ALTER TABLE in its list.
On Postgres, a failed ALTER TABLE ("column already exists" -- true for every
already-migrated column on every deploy after the one that added it) leaves
that connection's transaction aborted. The bare `except: pass` swallowed the
error but never rolled back, so every later statement on the same connection
failed too -- with "current transaction is aborted", not "already exists" --
regardless of whether its own column already existed. The newest column in
the list (added in this deploy) was never previously present, so it was
always the one silently killed by an earlier column's poisoned transaction.
It never got created in production; every query touching NodeDB.shared then
failed with psycopg2.errors.UndefinedColumn, breaking POST /api/ingest.

Reproduced and the fix verified against a real local Postgres instance
during the incident. This test can't easily do the same (no Postgres in
this suite), so it instead pins the actual fix: one fresh connection per
ALTER TABLE attempt, not one connection shared across the whole loop. A
regression back to a shared connection is exactly the bug that shipped.
"""

from unittest.mock import MagicMock, patch

from backend.app.main import _migrate_add_user_id_to_contexts


def test_migration_uses_a_fresh_connection_per_alter_table():
    connect_call_count = 0
    made_connections = []

    def fake_connect():
        nonlocal connect_call_count
        connect_call_count += 1
        conn = MagicMock()
        made_connections.append(conn)
        return conn

    fake_engine = MagicMock()
    fake_engine.connect.side_effect = fake_connect
    fake_db = MagicMock()
    fake_db.engine = fake_engine

    with patch("backend.app.db.database.get_database", return_value=fake_db):
        _migrate_add_user_id_to_contexts()

    # 5 ALTER TABLE attempts in the real function -> 5 independent
    # connections. If this ever regresses to one `with db.engine.connect()`
    # wrapping the whole loop, this count collapses to 1 and the test fails.
    assert connect_call_count == 5, (
        "migration must open a fresh connection per ALTER TABLE attempt -- "
        "sharing one connection across the loop is the exact bug that broke "
        "production ingestion on 2026-08-05 (see module docstring)"
    )

    # Each connection is used as its own context manager (`with ... as conn`),
    # so each must be entered/exited independently -- proof they're separate
    # transactions, not slices of one shared connection's lifecycle.
    for conn in made_connections:
        conn.__enter__.assert_called_once()
        conn.__exit__.assert_called_once()
