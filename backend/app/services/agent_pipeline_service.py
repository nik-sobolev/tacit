"""Agent pipeline orchestrator — ties discovery, ingestion, framework
synthesis, and publishing together. See db/database.py's DiscoveredCandidateDB
for the state machine this walks through:

    discovered -> ingested -> emailed
                           \-> skipped (no coherent framework)
    any stage -> failed (includes: publish succeeded but the distribution-bot
                 send failed -- see api/agent.py's /pending + /approve, kept
                 as a manual retry path for exactly that case)

Every candidate is processed in its own try/except so one bad video can never
take down the cycle or block the rest. Each stage checks the candidate's
current status first, so a process restart mid-pipeline resumes from exactly
where it left off rather than re-doing finished work.

Fully automatic end to end, by explicit decision (2026-12-13): publishing to
Tacit and sending to the distribution bot (which fans content out to X and
Substack itself) both happen with no human review. This was changed from an
earlier design with a manual approval gate -- Nik confirmed removing it
after being shown the risk (a real case, Larry Lawton's "Framework for
Planning and Executing a Robbery," sat in the approval queue as the kind of
thing the gate was built to catch).
"""

import os
import time
import uuid
from datetime import datetime
from types import SimpleNamespace
from typing import List

import structlog
from anthropic import Anthropic

from ..db.database import get_database, NodeDB, DiscoveredCandidateDB
from . import discovery_service
from .email_service import render_framework_email, send_to_distribution_inbox
from .framework_service import FrameworkService
from .graph_service import GraphService
from .ingestion_service import IngestionService, normalize_url

logger = structlog.get_logger()

# Per-source budgets, NOT one shared pool -- a shared cap meant curated
# discovery (inserted first every cycle, so always the oldest/first-processed
# rows) could starve out open discovery entirely once enough curated
# creators were active. Each source gets its own guaranteed room.
MAX_CURATED_PER_CYCLE = int(os.getenv("MAX_CURATED_PER_CYCLE", "2"))
MAX_OPEN_DISCOVERY_PER_CYCLE = int(os.getenv("MAX_OPEN_DISCOVERY_PER_CYCLE", "2"))

# Gap between candidates within one cycle -- shares the Claude API key/account
# with user-facing chat; a tight burst of candidates (each 2+ real calls) can
# trigger rate limiting that breaks chat for every message until it clears.
# See run_pipeline_cycle's comment at the call site.
CANDIDATE_PROCESSING_DELAY_SECONDS = int(os.getenv("AGENT_PIPELINE_CANDIDATE_DELAY_SECONDS", "15"))


def _insert_new_candidates(source: str, found: List[dict]) -> int:
    db = get_database()
    inserted = 0
    with db.session_scope() as session:
        for item in found:
            # Deliberately NOT scoped by source -- the same video surfacing via
            # both curated and open_discovery must only ever be processed/sent
            # once. See discovery_service._already_known's matching fix.
            exists = session.query(DiscoveredCandidateDB).filter_by(
                external_id=item["external_id"]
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
    """Runs both curated and open discovery every call. The caller (main.py's
    daemon loop) controls cadence by how often it calls run_pipeline_cycle --
    both discovery modes run together on that one schedule (daily), rather
    than each keeping its own internal throttle."""
    counts = {"curated_found": 0, "open_found": 0}

    try:
        curated = discovery_service.discover_curated()
        counts["curated_found"] = _insert_new_candidates("curated", curated)
    except Exception as e:
        logger.error("discovery_curated_cycle_failed", error=str(e))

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
            # Confirmed in production: this call bypassed /api/ingest.py's
            # per-user duplicate-URL check entirely (that check lives in the
            # HTTP route handler, not in ingestion_service.ingest_url() itself,
            # and the pipeline calls the latter directly) -- the exact same
            # video got ingested a second time under the same owner account,
            # producing two separate published cards for one interview.
            # Mirrors that endpoint's normalize_url comparison so a video
            # already on the owner's canvas (saved manually, or by an earlier
            # pipeline run) is never re-ingested.
            target = normalize_url(url)
            with db.session_scope() as session:
                existing = next(
                    (n for n in session.query(NodeDB).filter_by(user_id=owner_id).filter(NodeDB.url.isnot(None))
                     if normalize_url(n.url) == target and n.status != "error"),
                    None,
                )
                existing_id = existing.id if existing else None
            if existing_id:
                with db.session_scope() as session:
                    candidate = session.query(DiscoveredCandidateDB).filter_by(id=candidate_id).first()
                    candidate.status = "skipped"
                    candidate.node_id = existing_id
                    candidate.error_message = f"already on owner's canvas as node {existing_id} -- not re-ingested"
                    candidate.updated_at = datetime.utcnow()
                return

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
                # Prefer the framework's own persona_name -- it's extracted from
                # the actual transcript (the interview GUEST), whereas
                # candidate.creator_name from curated discovery is often just the
                # channel/podcast HOST's name (see discovery_service.discover_curated,
                # which fills it from WatchedCreatorDB.name). Fall back to the
                # discovery-time guess only if synthesis didn't produce one.
                candidate.creator_name = framework.get("persona_name") or candidate.creator_name or ""
                external_id = candidate.external_id

            # Publishing to Tacit (above) is unconditional; the distribution-bot
            # send is a separate step so a send failure never unpublishes an
            # already-good page -- that's still a complete, valid outcome.
            public_url = f"https://www.trytacit.app/yt/{external_id}"
            email = render_framework_email(framework, public_url)
            sent = send_to_distribution_inbox(email["subject"], email["html_body"], email["text_body"])

            with db.session_scope() as session:
                candidate = session.query(DiscoveredCandidateDB).filter_by(id=candidate_id).first()
                candidate.updated_at = datetime.utcnow()
                if sent:
                    candidate.status = "emailed"
                else:
                    candidate.status = "failed"
                    candidate.error_message = "published to Tacit, but distribution-bot send failed — see logs; retry via POST /api/agent/approve/{id}"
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
    """One full cycle: discover, then process up to MAX_CURATED_PER_CYCLE
    curated candidates AND up to MAX_OPEN_DISCOVERY_PER_CYCLE open_discovery
    candidates -- separate budgets, not one shared pool (see those constants'
    comment for why). Never raises -- every failure mode is caught and
    recorded per-candidate (see _process_one_candidate) or logged (discovery)."""
    discovery_counts = run_discovery(client)

    db = get_database()
    with db.session_scope() as session:
        pending_ids = []
        for source, cap in (("curated", MAX_CURATED_PER_CYCLE), ("open_discovery", MAX_OPEN_DISCOVERY_PER_CYCLE)):
            pending_ids.extend(
                c.id for c in session.query(DiscoveredCandidateDB)
                .filter(DiscoveredCandidateDB.source == source, DiscoveredCandidateDB.status.in_(["discovered", "ingested"]))
                .order_by(DiscoveredCandidateDB.discovered_at.asc())
                .limit(cap)
                .all()
            )

    for i, candidate_id in enumerate(pending_ids):
        _process_one_candidate(candidate_id, owner_id, ingestion_service, graph_service, framework_service)
        # Pace the calls -- each candidate costs 2+ real Claude calls (node
        # enrichment + framework synthesis), and this shares the same API
        # key/account as user-facing chat. Confirmed in production: a burst
        # of 10 candidates in ~5 minutes triggered rate limiting that broke
        # chat for every message until it cleared. A small gap between
        # candidates keeps the pipeline's own usage from bursting, independent
        # of _call_claude_with_retry's 429 retry (that's the safety net;
        # this is the actual fix for not needing the net in the first place).
        if i < len(pending_ids) - 1:
            time.sleep(CANDIDATE_PROCESSING_DELAY_SECONDS)

    return {**discovery_counts, "processed": len(pending_ids)}


def list_pending() -> List[dict]:
    """Candidates that published to Tacit successfully but whose
    distribution-bot send failed -- the manual-retry queue, not an approval
    gate (the pipeline is fully automatic; see module docstring). See
    api/agent.py's GET /pending."""
    db = get_database()
    with db.session_scope() as session:
        rows = (
            session.query(DiscoveredCandidateDB)
            .filter_by(status="failed")
            .order_by(DiscoveredCandidateDB.updated_at.desc())
            .all()
        )
        result = []
        for c in rows:
            node = session.query(NodeDB).filter_by(id=c.node_id).first() if c.node_id else None
            framework = (node.node_meta or {}).get("framework") if node else None
            if not framework:
                continue  # failed before publish -- nothing to retry-send
            result.append({
                "candidate_id": c.id,
                "node_id": c.node_id,
                "creator_name": c.creator_name,
                "framework_title": framework.get("framework_title") if framework else None,
                "principle_count": len((framework or {}).get("principles") or []),
                "public_url": f"https://www.trytacit.app/yt/{c.external_id}",
                "discovered_at": c.discovered_at.isoformat() if c.discovered_at else None,
                "error_message": c.error_message,
            })
        return result


def approve_and_send(candidate_id: str) -> dict:
    """Manually (re)sends the distribution-bot email for a candidate whose
    node already has a published framework -- the retry path for a candidate
    that published to Tacit but whose automatic send failed. See
    api/agent.py's POST /approve/{candidate_id}. Never raises; callers turn a
    False 'ok' into an HTTP error."""
    db = get_database()

    with db.session_scope() as session:
        candidate = session.query(DiscoveredCandidateDB).filter_by(id=candidate_id).first()
        if not candidate:
            return {"ok": False, "error": "candidate not found"}
        node = session.query(NodeDB).filter_by(id=candidate.node_id).first() if candidate.node_id else None
        framework = (node.node_meta or {}).get("framework") if node else None
        if not framework:
            return {"ok": False, "error": "node has no published framework to send"}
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
