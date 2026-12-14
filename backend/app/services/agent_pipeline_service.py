"""Agent pipeline orchestrator — ties discovery, ingestion, framework
synthesis, and publishing together. See db/database.py's DiscoveredCandidateDB
for the state machine this walks through:

    discovered -> ingested -> awaiting_approval -> emailed
                           \-> skipped (no coherent framework)
    any stage -> failed

Every candidate is processed in its own try/except so one bad video can never
take down the cycle or block the rest. Each stage checks the candidate's
current status first, so a process restart mid-pipeline resumes from exactly
where it left off rather than re-doing finished work.

The email send is deliberately NOT part of the automatic cycle -- see
approve_and_send() below and api/agent.py's /pending + /approve endpoints.
Publishing to Tacit is fully automatic; reaching the real audience (the
distribution bot fans content out to X and Substack from there) requires a
human (Nik) to approve each framework first.
"""

import os
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import List, Optional

import structlog
from anthropic import Anthropic

from ..db.database import get_database, NodeDB, DiscoveredCandidateDB
from . import discovery_service
from .email_service import render_framework_email, send_to_distribution_inbox
from .framework_service import FrameworkService
from .graph_service import GraphService
from .ingestion_service import IngestionService

logger = structlog.get_logger()

MAX_CANDIDATES_PER_CYCLE = int(os.getenv("MAX_CANDIDATES_PER_CYCLE", "5"))
OPEN_DISCOVERY_INTERVAL = timedelta(hours=24)

_last_open_discovery_at: Optional[datetime] = None


def _insert_new_candidates(source: str, found: List[dict]) -> int:
    db = get_database()
    inserted = 0
    with db.session_scope() as session:
        for item in found:
            exists = session.query(DiscoveredCandidateDB).filter_by(
                source=source, external_id=item["external_id"]
            ).first()
            if exists:
                continue
            session.add(DiscoveredCandidateDB(
                id=uuid.uuid4().hex,
                source=source,
                external_id=item["external_id"],
                url=item["url"],
                creator_name=(item.get("creator_name") or item.get("title_hint") or "")[:200],
                status="discovered",
            ))
            inserted += 1
    return inserted


def run_discovery(client: Anthropic) -> dict:
    """Runs curated discovery every call, open discovery at most once per
    OPEN_DISCOVERY_INTERVAL. Returns counts for logging/debug visibility."""
    global _last_open_discovery_at
    counts = {"curated_found": 0, "open_found": 0}

    try:
        curated = discovery_service.discover_curated()
        counts["curated_found"] = _insert_new_candidates("curated", curated)
    except Exception as e:
        logger.error("discovery_curated_cycle_failed", error=str(e))

    now = datetime.utcnow()
    if _last_open_discovery_at is None or (now - _last_open_discovery_at) >= OPEN_DISCOVERY_INTERVAL:
        _last_open_discovery_at = now
        try:
            found = discovery_service.discover_open(client)
            counts["open_found"] = _insert_new_candidates("open_discovery", found)
        except Exception as e:
            logger.error("discovery_open_cycle_failed", error=str(e))

    return counts


def _process_one_candidate(
    candidate_id: str,
    owner_id: str,
    ingestion_service: IngestionService,
    graph_service: GraphService,
    framework_service: FrameworkService,
) -> None:
    db = get_database()

    with db.session_scope() as session:
        candidate = session.query(DiscoveredCandidateDB).filter_by(id=candidate_id).first()
        if not candidate:
            return
        status, url, node_id = candidate.status, candidate.url, candidate.node_id

    try:
        if status == "discovered":
            node = ingestion_service.ingest_url(url=url, user_id=owner_id)
            graph_service.process_node(node.id)

            with db.session_scope() as session:
                n = session.query(NodeDB).filter_by(id=node.id).first()
                candidate = session.query(DiscoveredCandidateDB).filter_by(id=candidate_id).first()
                candidate.node_id = node.id
                candidate.updated_at = datetime.utcnow()
                if not n or n.status == "error":
                    candidate.status = "failed"
                    candidate.error_message = (n.error_message if n and n.error_message else "ingestion produced no usable content")[:500]
                    return
                # Hide from the owner's real canvas until synthesis clears —
                # see graph_service.get_graph()'s matching filter.
                n.status = "agent_candidate"
                candidate.status = "ingested"
            status, node_id = "ingested", node.id

        if status == "ingested":
            with db.session_scope() as session:
                n = session.query(NodeDB).filter_by(id=node_id).first()
                if not n:
                    candidate = session.query(DiscoveredCandidateDB).filter_by(id=candidate_id).first()
                    candidate.status = "failed"
                    candidate.error_message = "node disappeared before synthesis"
                    candidate.updated_at = datetime.utcnow()
                    return
                # Snapshot plain values -- framework_service duck-types a NodeDB,
                # but the real ORM object would be detached once this session
                # commits/closes (see graph_service.process_node's identical
                # extract-before-close pattern).
                node_snapshot = SimpleNamespace(
                    id=n.id, content=n.content, title=n.title,
                    node_meta=dict(n.node_meta or {}), user_id=n.user_id,
                )

            framework = framework_service.synthesize_framework(node_snapshot)

            with db.session_scope() as session:
                candidate = session.query(DiscoveredCandidateDB).filter_by(id=candidate_id).first()
                candidate.updated_at = datetime.utcnow()
                if framework is None:
                    candidate.status = "skipped"
                    return
                n = session.query(NodeDB).filter_by(id=node_id).first()
                meta = dict(n.node_meta or {})
                meta["framework"] = framework
                n.node_meta = meta
                n.status = "done"
                n.shared = True
                n.shared_at = datetime.utcnow()
                candidate.status = "awaiting_approval"
                # Prefer the framework's own persona_name -- it's extracted from
                # the actual transcript (the interview GUEST), whereas
                # candidate.creator_name from curated discovery is often just the
                # channel/podcast HOST's name (see discovery_service.discover_curated,
                # which fills it from WatchedCreatorDB.name). Fall back to the
                # discovery-time guess only if synthesis didn't produce one.
                candidate.creator_name = framework.get("persona_name") or candidate.creator_name or ""
    except Exception as e:
        logger.error("agent_candidate_failed", candidate_id=candidate_id, error=str(e))
        try:
            with db.session_scope() as session:
                candidate = session.query(DiscoveredCandidateDB).filter_by(id=candidate_id).first()
                if candidate:
                    candidate.status = "failed"
                    candidate.error_message = str(e)[:500]
                    candidate.updated_at = datetime.utcnow()
        except Exception as e2:
            logger.error("agent_candidate_status_update_failed", candidate_id=candidate_id, error=str(e2))


def run_pipeline_cycle(
    owner_id: str,
    client: Anthropic,
    ingestion_service: IngestionService,
    graph_service: GraphService,
    framework_service: FrameworkService,
) -> dict:
    """One full cycle: discover, then process up to MAX_CANDIDATES_PER_CYCLE
    pending candidates. Never raises -- every failure mode is caught and
    recorded per-candidate (see _process_one_candidate) or logged (discovery)."""
    discovery_counts = run_discovery(client)

    db = get_database()
    with db.session_scope() as session:
        pending_ids = [
            c.id for c in session.query(DiscoveredCandidateDB)
            .filter(DiscoveredCandidateDB.status.in_(["discovered", "ingested"]))
            .order_by(DiscoveredCandidateDB.discovered_at.asc())
            .limit(MAX_CANDIDATES_PER_CYCLE)
            .all()
        ]

    for candidate_id in pending_ids:
        _process_one_candidate(candidate_id, owner_id, ingestion_service, graph_service, framework_service)

    return {**discovery_counts, "processed": len(pending_ids)}


def list_pending() -> List[dict]:
    """Candidates whose framework is published to Tacit and waiting on a
    human to approve sending it to the distribution bot — see api/agent.py's
    GET /pending."""
    db = get_database()
    with db.session_scope() as session:
        rows = (
            session.query(DiscoveredCandidateDB)
            .filter_by(status="awaiting_approval")
            .order_by(DiscoveredCandidateDB.updated_at.desc())
            .all()
        )
        result = []
        for c in rows:
            node = session.query(NodeDB).filter_by(id=c.node_id).first()
            framework = (node.node_meta or {}).get("framework") if node else None
            result.append({
                "candidate_id": c.id,
                "node_id": c.node_id,
                "creator_name": c.creator_name,
                "framework_title": framework.get("framework_title") if framework else None,
                "principle_count": len((framework or {}).get("principles") or []),
                "public_url": f"https://www.trytacit.app/yt/{c.external_id}",
                "discovered_at": c.discovered_at.isoformat() if c.discovered_at else None,
            })
        return result


def approve_and_send(candidate_id: str) -> dict:
    """Sends the distribution-bot email for an awaiting_approval candidate —
    see api/agent.py's POST /approve/{candidate_id}. Never raises; callers
    turn a False 'ok' into an HTTP error."""
    db = get_database()

    with db.session_scope() as session:
        candidate = session.query(DiscoveredCandidateDB).filter_by(id=candidate_id).first()
        if not candidate:
            return {"ok": False, "error": "candidate not found"}
        if candidate.status != "awaiting_approval":
            return {"ok": False, "error": f"candidate status is '{candidate.status}', not awaiting_approval"}
        node = session.query(NodeDB).filter_by(id=candidate.node_id).first()
        framework = (node.node_meta or {}).get("framework") if node else None
        if not framework:
            return {"ok": False, "error": "node has no framework"}
        public_url = f"https://www.trytacit.app/yt/{candidate.external_id}"

    email = render_framework_email(framework, public_url)
    sent = send_to_distribution_inbox(email["subject"], email["html_body"], email["text_body"])

    with db.session_scope() as session:
        candidate = session.query(DiscoveredCandidateDB).filter_by(id=candidate_id).first()
        if not candidate:
            return {"ok": False, "error": "candidate disappeared"}
        candidate.updated_at = datetime.utcnow()
        if sent:
            candidate.status = "emailed"
        else:
            candidate.status = "failed"
            candidate.error_message = "email send failed — see logs"

    return {"ok": sent}
