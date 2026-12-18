"""Agent pipeline API — curated-creator management, a manual retry path for
candidates whose distribution-bot send failed after publishing successfully
(see agent_pipeline_service.py's module docstring -- the pipeline is fully
automatic end to end, no approval gate), and manual trigger/debug endpoints
used during rollout. All routes are protected by the same X-Recovery-Key
header pattern as /billing/set-plan (backend/app/api/billing.py) rather than
Clerk auth — this is an operator/admin surface, not an end-user one.
"""

import os
import uuid
from datetime import datetime

import structlog
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..core.usage import SUPERADMIN_USER_IDS
from ..db.database import get_database, WatchedCreatorDB, DiscoveredCandidateDB
from ..services import agent_pipeline_service, discovery_service

logger = structlog.get_logger()
router = APIRouter()


def _require_recovery_key(request: Request) -> None:
    key = request.headers.get("X-Recovery-Key", "")
    expected_key = os.getenv("RECOVERY_KEY")
    if not expected_key:
        raise HTTPException(status_code=500, detail="Recovery key not configured")
    if key != expected_key:
        raise HTTPException(status_code=403, detail="Invalid key")


def _owner_id() -> str:
    return sorted(SUPERADMIN_USER_IDS)[0]


class CreatorRequest(BaseModel):
    name: str
    channel_id: str


class CreatorActiveRequest(BaseModel):
    active: bool


@router.get("/agent/creators")
async def list_creators(request: Request):
    _require_recovery_key(request)
    db = get_database()
    with db.session_scope() as session:
        rows = session.query(WatchedCreatorDB).order_by(WatchedCreatorDB.created_at.desc()).all()
        return [{
            "id": c.id, "name": c.name, "channel_id": c.channel_id, "active": c.active,
            "last_checked_at": c.last_checked_at.isoformat() if c.last_checked_at else None,
        } for c in rows]


@router.post("/agent/creators")
async def add_creator(request: Request, body: CreatorRequest):
    _require_recovery_key(request)
    db = get_database()
    creator_id = uuid.uuid4().hex
    with db.session_scope() as session:
        session.add(WatchedCreatorDB(
            id=creator_id, user_id=_owner_id(), name=body.name,
            platform="youtube", channel_id=body.channel_id, active=True,
        ))
    return {"id": creator_id, "name": body.name, "channel_id": body.channel_id}


@router.patch("/agent/creators/{creator_id}")
async def set_creator_active(request: Request, creator_id: str, body: CreatorActiveRequest):
    _require_recovery_key(request)
    db = get_database()
    with db.session_scope() as session:
        creator = session.query(WatchedCreatorDB).filter_by(id=creator_id).first()
        if not creator:
            raise HTTPException(status_code=404, detail="Creator not found")
        creator.active = body.active
    return {"id": creator_id, "active": body.active}


@router.get("/agent/candidates")
async def list_candidates(request: Request):
    """Debug visibility into every candidate's pipeline state, not just the
    approval queue — used during rollout to confirm discovery/dedup/ingestion
    are behaving (see plan's rollout steps 2-4)."""
    _require_recovery_key(request)
    db = get_database()
    with db.session_scope() as session:
        rows = session.query(DiscoveredCandidateDB).order_by(DiscoveredCandidateDB.discovered_at.desc()).limit(200).all()
        return [{
            "id": c.id, "source": c.source, "external_id": c.external_id, "url": c.url,
            "creator_name": c.creator_name, "status": c.status, "node_id": c.node_id,
            "error_message": c.error_message,
            "discovered_at": c.discovered_at.isoformat() if c.discovered_at else None,
            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        } for c in rows]


@router.get("/agent/discover-preview")
async def discover_preview(request: Request):
    """Read-only: runs curated discovery only (cheap) and returns candidates
    WITHOUT writing anything to the DB — rollout step 2. Open discovery isn't
    included here since it costs a real LLM+web-search call; use
    /agent/run-cycle to exercise that path."""
    _require_recovery_key(request)
    try:
        return {"curated": discovery_service.discover_curated()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/agent/run-cycle")
async def run_cycle(request: Request):
    """Manually triggers one full pipeline cycle (discovery + up to
    MAX_CURATED_PER_CYCLE curated and MAX_OPEN_DISCOVERY_PER_CYCLE
    open_discovery candidates through ingest/synthesize/publish -- separate
    budgets, see agent_pipeline_service.py). Synchronous — can take a few
    minutes depending on how many new candidates are found and how long
    transcription takes. Used for rollout steps 3-8 before the automatic
    daemon thread is ever turned on."""
    _require_recovery_key(request)
    engine = request.app.state.engine
    ingestion_service = request.app.state.ingestion_service
    graph_service = request.app.state.graph_service
    framework_service = request.app.state.framework_service
    try:
        result = agent_pipeline_service.run_pipeline_cycle(
            owner_id=_owner_id(), client=engine.client,
            ingestion_service=ingestion_service, graph_service=graph_service,
            framework_service=framework_service,
        )
        return result
    except Exception as e:
        logger.error("run_cycle_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/agent/pending")
async def pending(request: Request):
    """Candidates that published to Tacit successfully but whose automatic
    distribution-bot send failed -- the manual-retry queue, not an approval
    gate (the pipeline is fully automatic end to end)."""
    _require_recovery_key(request)
    return agent_pipeline_service.list_pending()


@router.post("/agent/approve/{candidate_id}")
async def approve(request: Request, candidate_id: str):
    """Manually (re)sends one candidate's published framework to the
    distribution bot's inbound address -- for retrying a failed automatic send."""
    _require_recovery_key(request)
    result = agent_pipeline_service.approve_and_send(candidate_id)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "approval failed"))
    return result


@router.post("/agent/unpublish/{node_id}")
async def unpublish(request: Request, node_id: str):
    """Unpublishes a node (sets shared=False) -- cleanup tool for duplicate or
    bad publishes (e.g. the pre-dedup-fix window where the same video got
    discovered via both curated and open_discovery, producing two separate
    published cards for one interview). Does not delete the node or its
    content, just removes it from the public /yt page's "shared" surface and
    the Fresh off the canvas board."""
    _require_recovery_key(request)
    from ..db.database import NodeDB

    db = get_database()
    with db.session_scope() as session:
        node = session.query(NodeDB).filter_by(id=node_id).first()
        if not node:
            raise HTTPException(status_code=404, detail="Node not found")
        node.shared = False
    return {"ok": True, "node_id": node_id}


@router.get("/agent/debug/nodes-for-video/{video_id}")
async def debug_nodes_for_video(request: Request, video_id: str):
    """Diagnostic: lists every NodeDB row (any user) matching a given YouTube
    video_id, with enough detail to tell whether a canvas showing the same
    video twice is a genuine duplicate row or something else. Added after a
    real incident: a video appeared as two separate cards with different
    titles/tags on the owner's canvas despite only one DiscoveredCandidateDB
    row existing for it -- needed visibility into NodeDB directly to
    diagnose since this operator surface otherwise has no Clerk-authenticated
    access to /api/graph."""
    _require_recovery_key(request)
    from ..db.database import NodeDB

    db = get_database()
    with db.session_scope() as session:
        candidates = (
            session.query(NodeDB)
            .filter(NodeDB.type == "youtube", NodeDB.url.contains(video_id))
            .order_by(NodeDB.created_at.asc())
            .all()
        )
        matches = [n for n in candidates if (n.node_meta or {}).get("video_id") == video_id]
        return [
            {
                "node_id": n.id,
                "user_id": n.user_id,
                "title": n.title,
                "status": n.status,
                "shared": n.shared,
                "created_at": n.created_at.isoformat() if n.created_at else None,
                "processed_at": n.processed_at.isoformat() if n.processed_at else None,
                "shared_at": n.shared_at.isoformat() if n.shared_at else None,
                "tags": n.tags,
            }
            for n in matches
        ]
