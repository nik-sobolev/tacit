"""Tests for the agent pipeline (discover -> ingest -> synthesize -> publish ->
send to distribution bot, fully automatic end to end): dedup guard, framework
JSON parsing, email rendering/escaping, the agent_candidate canvas-visibility
filter, and the _process_one_candidate state machine's skip/send/fail paths.

Live, end-to-end verification (real YouTube transcript, real Claude synthesis,
real public page render, real Resend send) was done manually against the local
dev DB before this branch shipped -- see the session's rollout notes. These
tests cover the deterministic logic so regressions are caught automatically
going forward.
"""

from datetime import datetime
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from backend.app.db.database import NodeDB, WatchedCreatorDB, DiscoveredCandidateDB
from backend.app.services import agent_pipeline_service
from backend.app.services.email_service import render_framework_email
from backend.app.services.framework_service import FrameworkService
from backend.app.services.graph_service import GraphService


def _make_node(db, node_id, user_id="owner-1", status="done", node_meta=None, url=None):
    with db.session_scope() as s:
        s.add(NodeDB(
            id=node_id, user_id=user_id, type="youtube", title="Test Video",
            content="full transcript text", status=status, url=url,
            node_meta=node_meta or {}, created_at=datetime.utcnow(),
        ))


class TestDedup:
    def test_unique_constraint_blocks_duplicate_source_external_id(self, db):
        with db.session_scope() as s:
            s.add(DiscoveredCandidateDB(id="c1", source="curated", external_id="vid123", url="https://x"))
        with pytest.raises(IntegrityError):
            with db.session_scope() as s:
                s.add(DiscoveredCandidateDB(id="c2", source="curated", external_id="vid123", url="https://y"))

    def test_insert_new_candidates_skips_already_known(self, db):
        with db.session_scope() as s:
            s.add(DiscoveredCandidateDB(id="c1", source="curated", external_id="vid123", url="https://x"))

        inserted = agent_pipeline_service._insert_new_candidates("curated", [
            {"external_id": "vid123", "url": "https://x", "creator_name": "Someone"},
            {"external_id": "vid456", "url": "https://y", "creator_name": "Someone Else"},
        ])

        assert inserted == 1
        with db.session_scope() as s:
            assert s.query(DiscoveredCandidateDB).count() == 2

    def test_same_video_from_different_sources_is_not_duplicated(self, db):
        """Regression test for a real production bug: the same video surfacing
        via both curated and open_discovery got processed and emailed TWICE
        (Daniel Kokotajlo's framework went out to X/Substack twice in one
        day). Dedup must be global by external_id, not scoped by source."""
        n1 = agent_pipeline_service._insert_new_candidates("curated", [
            {"external_id": "vid123", "url": "https://x", "creator_name": "A"},
        ])
        n2 = agent_pipeline_service._insert_new_candidates("open_discovery", [
            {"external_id": "vid123", "url": "https://x", "creator_name": "A"},
        ])
        assert n1 == 1 and n2 == 0
        with db.session_scope() as s:
            assert s.query(DiscoveredCandidateDB).count() == 1


class TestFrameworkJsonParsing:
    def test_strips_fenced_code_block(self):
        raw = '```json\n{"framework_title": "X", "principles": []}\n```'
        result = FrameworkService._parse_json_response(raw)
        assert result == {"framework_title": "X", "principles": []}

    def test_parses_plain_json(self):
        result = FrameworkService._parse_json_response('{"sufficient_content": false}')
        assert result == {"sufficient_content": False}


class TestEmailRendering:
    def test_renders_title_principles_and_link(self):
        framework = {
            "framework_title": "Test Persona's Framework",
            "principles": [
                {"number": 1, "title": "First Principle", "explanation": "Why it matters.", "quote": "An exact quote."},
            ],
        }
        email = render_framework_email(framework, "https://www.trytacit.app/yt/abc123")

        assert email["subject"] == "Test Persona's Framework"
        assert "First Principle" in email["html_body"]
        assert "An exact quote." in email["html_body"]
        assert "https://www.trytacit.app/yt/abc123" in email["text_body"]

    def test_escapes_html_in_principle_fields(self):
        framework = {
            "framework_title": "Safe Title",
            "principles": [
                {"number": 1, "title": "<script>evil()</script>", "explanation": "fine", "quote": "a <b>quote</b>"},
            ],
        }
        email = render_framework_email(framework, "https://example.com")

        assert "<script>evil" not in email["html_body"]
        assert "&lt;script&gt;" in email["html_body"]
        assert "&lt;b&gt;quote&lt;/b&gt;" in email["html_body"]


class TestCanvasVisibilityFilter:
    def test_agent_candidate_nodes_hidden_from_owners_canvas(self, db):
        _make_node(db, "n-visible", status="done")
        _make_node(db, "n-hidden", status="agent_candidate")

        gs = GraphService.__new__(GraphService)
        gs.db = db
        result = gs.get_graph(user_id="owner-1")

        node_ids = {n["id"] for n in result["nodes"]}
        assert "n-visible" in node_ids
        assert "n-hidden" not in node_ids

    def test_agent_candidate_reappears_once_status_flips_to_done(self, db):
        _make_node(db, "n-now-ready", status="agent_candidate")
        with db.session_scope() as s:
            s.query(NodeDB).filter_by(id="n-now-ready").first().status = "done"

        gs = GraphService.__new__(GraphService)
        gs.db = db
        result = gs.get_graph(user_id="owner-1")

        assert "n-now-ready" in {n["id"] for n in result["nodes"]}


class _FakeIngestionService:
    def __init__(self, node_id):
        self.node_id = node_id

    def ingest_url(self, url, user_id):
        return SimpleNamespace(id=self.node_id, type="youtube", url=url)


class _FakeGraphService:
    def process_node(self, node_id):
        pass


class _FakeFrameworkService:
    def __init__(self, result):
        self._result = result

    def synthesize_framework(self, node):
        return self._result


class TestProcessOneCandidateStateMachine:
    def test_insufficient_content_marks_skipped_not_published(self, db):
        _make_node(db, "node-1", status="processing")
        with db.session_scope() as s:
            s.add(DiscoveredCandidateDB(id="cand-1", source="curated", external_id="vid1",
                                         url="https://x", status="discovered"))

        agent_pipeline_service._process_one_candidate(
            "cand-1", "owner-1",
            _FakeIngestionService("node-1"), _FakeGraphService(), _FakeFrameworkService(None),
        )

        with db.session_scope() as s:
            candidate = s.query(DiscoveredCandidateDB).filter_by(id="cand-1").first()
            node = s.query(NodeDB).filter_by(id="node-1").first()
            assert candidate.status == "skipped"
            assert node.shared is not True  # never published

    def test_successful_synthesis_publishes_and_sends_automatically(self, db, monkeypatch):
        """Fully automatic end to end (no approval gate, by explicit decision
        2026-12-13): a successful synthesis publishes to Tacit AND sends to
        the distribution bot in the same pipeline pass."""
        sent_calls = []
        monkeypatch.setattr(
            agent_pipeline_service, "send_to_distribution_inbox",
            lambda subject, html_body, text_body: sent_calls.append(subject) or True,
        )

        _make_node(db, "node-2", status="processing")
        with db.session_scope() as s:
            s.add(DiscoveredCandidateDB(id="cand-2", source="curated", external_id="vid2",
                                         url="https://x", status="discovered", creator_name="Podcast Host"))

        framework = {
            "framework_title": "Guest's Framework for Clarity",
            "principles": [{"number": 1, "title": "T", "explanation": "E", "quote": "Q"}],
            "persona_name": "The Real Guest",
        }
        agent_pipeline_service._process_one_candidate(
            "cand-2", "owner-1",
            _FakeIngestionService("node-2"), _FakeGraphService(), _FakeFrameworkService(framework),
        )

        with db.session_scope() as s:
            candidate = s.query(DiscoveredCandidateDB).filter_by(id="cand-2").first()
            node = s.query(NodeDB).filter_by(id="node-2").first()
            assert candidate.status == "emailed"
            # Framework-extracted persona (the actual interview guest) wins over
            # the discovery-time creator_name (the podcast host) -- see the fix
            # in _process_one_candidate for why this ordering matters.
            assert candidate.creator_name == "The Real Guest"
            assert node.shared is True
            assert node.status == "done"
            assert node.node_meta["framework"]["framework_title"] == "Guest's Framework for Clarity"
        assert sent_calls == ["Guest's Framework for Clarity"]

    def test_send_failure_keeps_node_published_marks_candidate_failed(self, db, monkeypatch):
        """A distribution-bot send failure must never unpublish an
        already-good Tacit page -- that's still a complete, valid outcome.
        The candidate lands in list_pending() as a manual-retry case."""
        monkeypatch.setattr(agent_pipeline_service, "send_to_distribution_inbox", lambda *a, **k: False)

        _make_node(db, "node-send-fail", status="processing")
        with db.session_scope() as s:
            s.add(DiscoveredCandidateDB(id="cand-send-fail", source="curated", external_id="vid-send-fail",
                                         url="https://x", status="discovered"))

        framework = {
            "framework_title": "A Real Framework",
            "principles": [{"number": 1, "title": "T", "explanation": "E", "quote": "Q"}],
            "persona_name": "Someone",
        }
        agent_pipeline_service._process_one_candidate(
            "cand-send-fail", "owner-1",
            _FakeIngestionService("node-send-fail"), _FakeGraphService(), _FakeFrameworkService(framework),
        )

        with db.session_scope() as s:
            candidate = s.query(DiscoveredCandidateDB).filter_by(id="cand-send-fail").first()
            node = s.query(NodeDB).filter_by(id="node-send-fail").first()
            assert candidate.status == "failed"
            assert "distribution-bot send failed" in candidate.error_message
            assert node.shared is True  # publish is NOT rolled back
            assert node.status == "done"

        pending = agent_pipeline_service.list_pending()
        assert any(p["candidate_id"] == "cand-send-fail" for p in pending)

    def test_ingestion_failure_marks_candidate_failed(self, db):
        with db.session_scope() as s:
            s.add(DiscoveredCandidateDB(id="cand-3", source="curated", external_id="vid3",
                                         url="https://x", status="discovered"))

        class _BrokenIngestionService:
            def ingest_url(self, url, user_id):
                raise RuntimeError("yt-dlp exploded")

        agent_pipeline_service._process_one_candidate(
            "cand-3", "owner-1", _BrokenIngestionService(), _FakeGraphService(), _FakeFrameworkService(None),
        )

        with db.session_scope() as s:
            candidate = s.query(DiscoveredCandidateDB).filter_by(id="cand-3").first()
            assert candidate.status == "failed"
            assert "yt-dlp exploded" in candidate.error_message


class TestDedupAgainstExistingCanvasNode:
    """Regression test for a real production bug: the same YouTube video
    (Melvin Johnson's Google Gemini interview) got ingested twice under the
    owner's account, producing two separate published cards. Root cause:
    _process_one_candidate calls ingestion_service.ingest_url() directly,
    bypassing /api/ingest.py's per-user duplicate-URL check (that check lives
    in the HTTP route handler, not in ingest_url() itself). The fix mirrors
    that endpoint's normalize_url comparison against the owner's existing
    nodes before ever calling ingest_url()."""

    def test_skips_ingestion_when_url_already_on_owners_canvas(self, db):
        _make_node(db, "node-existing", status="done",
                   url="https://www.youtube.com/watch?v=abc123")
        with db.session_scope() as s:
            s.add(DiscoveredCandidateDB(
                id="cand-dup", source="curated", external_id="vid-dup",
                url="https://youtu.be/abc123", status="discovered",
            ))

        class _ExplodingIngestionService:
            def ingest_url(self, url, user_id):
                raise AssertionError("ingest_url must not be called for a video already on the owner's canvas")

        agent_pipeline_service._process_one_candidate(
            "cand-dup", "owner-1",
            _ExplodingIngestionService(), _FakeGraphService(), _FakeFrameworkService(None),
        )

        with db.session_scope() as s:
            candidate = s.query(DiscoveredCandidateDB).filter_by(id="cand-dup").first()
            assert candidate.status == "skipped"
            assert candidate.node_id == "node-existing"
            assert "already on owner's canvas" in candidate.error_message
            assert s.query(NodeDB).count() == 1  # no duplicate node created

    def test_existing_node_owned_by_a_different_user_does_not_block_ingestion(self, db):
        _make_node(db, "node-other-user", user_id="owner-2", status="done",
                   url="https://www.youtube.com/watch?v=abc123")
        _make_node(db, "node-new", status="processing")
        with db.session_scope() as s:
            s.add(DiscoveredCandidateDB(
                id="cand-ok", source="curated", external_id="vid-ok",
                url="https://www.youtube.com/watch?v=abc123", status="discovered",
            ))

        agent_pipeline_service._process_one_candidate(
            "cand-ok", "owner-1",
            _FakeIngestionService("node-new"), _FakeGraphService(), _FakeFrameworkService(None),
        )

        with db.session_scope() as s:
            candidate = s.query(DiscoveredCandidateDB).filter_by(id="cand-ok").first()
            assert candidate.status == "skipped"  # from the no-sufficient-content path, not the dedup path
            assert candidate.node_id == "node-new"

    def test_existing_errored_node_does_not_block_reingestion(self, db):
        _make_node(db, "node-errored", status="error",
                   url="https://www.youtube.com/watch?v=abc123")
        _make_node(db, "node-new-2", status="processing")
        with db.session_scope() as s:
            s.add(DiscoveredCandidateDB(
                id="cand-retry", source="curated", external_id="vid-retry",
                url="https://www.youtube.com/watch?v=abc123", status="discovered",
            ))

        agent_pipeline_service._process_one_candidate(
            "cand-retry", "owner-1",
            _FakeIngestionService("node-new-2"), _FakeGraphService(), _FakeFrameworkService(None),
        )

        with db.session_scope() as s:
            candidate = s.query(DiscoveredCandidateDB).filter_by(id="cand-retry").first()
            assert candidate.node_id == "node-new-2"


class TestPerSourceBudget:
    """Regression test for a real production bug: curated discovery (inserted
    first every cycle, so always the oldest/first-processed rows) could starve
    out open discovery's "scan the web for cool content" finds entirely once
    enough curated creators were active. Each source must get its own
    guaranteed processing budget, not one shared pool."""

    def test_open_discovery_is_not_starved_by_curated_volume(self, db, monkeypatch):
        processed = []
        monkeypatch.setattr(agent_pipeline_service, "_process_one_candidate",
                             lambda candidate_id, *a, **k: processed.append(candidate_id))
        monkeypatch.setattr(agent_pipeline_service, "run_discovery", lambda client: {"curated_found": 0, "open_found": 0})
        monkeypatch.setattr(agent_pipeline_service, "MAX_CURATED_PER_CYCLE", 1)
        monkeypatch.setattr(agent_pipeline_service, "MAX_OPEN_DISCOVERY_PER_CYCLE", 1)
        monkeypatch.setattr(agent_pipeline_service, "CANDIDATE_PROCESSING_DELAY_SECONDS", 0)

        with db.session_scope() as s:
            # 3 curated candidates -- far more than curated's cap of 1 --
            # alongside just 1 open_discovery candidate.
            for i in range(3):
                s.add(DiscoveredCandidateDB(id=f"curated-{i}", source="curated",
                                             external_id=f"cvid{i}", url="https://x", status="discovered"))
            s.add(DiscoveredCandidateDB(id="open-0", source="open_discovery",
                                         external_id="ovid0", url="https://x", status="discovered"))

        result = agent_pipeline_service.run_pipeline_cycle(
            "owner-1", client=None, ingestion_service=None, graph_service=None, framework_service=None,
        )

        assert result["processed"] == 2  # 1 curated (capped) + 1 open_discovery (its own budget)
        assert "open-0" in processed, "open_discovery candidate must be processed even with a flood of curated ones"
        assert sum(1 for p in processed if p.startswith("curated-")) == 1
