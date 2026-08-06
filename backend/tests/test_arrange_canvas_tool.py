"""Tests for the "arrange_canvas" chat tool's `mode` parameter.

Added so the chat assistant can arrange the canvas by date or by category
when asked (e.g. "order these by date", "sort by category") -- previously
arrange_canvas was a single undifferentiated action always handled as
"by category" on the frontend, with no way to request date ordering at all.

Per explicit product decision: if the user's request doesn't specify how to
arrange (a bare "arrange" or "clean up"), the mode defaults to "date", not
"category" -- this is a behavior change from the old hardcoded-to-category
default, so it's pinned here explicitly.

_execute_tool's arrange_canvas branch touches no instance state (no self.db,
no self.graph_service, etc.) -- it just reads `inputs` and appends to the
`actions` list -- so this doesn't need the object.__new__ engine-construction
pattern from test_engine_deferred_extraction.py; a bare instance is enough.
"""

from backend.app.core.engine import TacitEngine


def _engine():
    return object.__new__(TacitEngine)


def test_arrange_canvas_defaults_to_date_mode_when_unspecified():
    actions = []
    result = _engine()._execute_tool("arrange_canvas", {}, actions)

    assert actions == [{"type": "arrange_canvas", "mode": "date"}]
    assert result["success"] is True
    assert "date" in result["message"]


def test_arrange_canvas_respects_explicit_category_mode():
    actions = []
    result = _engine()._execute_tool("arrange_canvas", {"mode": "category"}, actions)

    assert actions == [{"type": "arrange_canvas", "mode": "category"}]
    assert "category" in result["message"]


def test_arrange_canvas_respects_explicit_date_mode():
    actions = []
    _engine()._execute_tool("arrange_canvas", {"mode": "date"}, actions)

    assert actions == [{"type": "arrange_canvas", "mode": "date"}]
