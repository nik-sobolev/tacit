"""Discovery service — finds new interview candidates for the agent pipeline.

Two modes, both producing the same shape (list of {external_id, url, creator_name}):
  - discover_curated(): polls each active WatchedCreatorDB's YouTube channel RSS
    feed (free, no API key) for new uploads.
  - discover_open(): asks Claude (with the hosted web_search tool, same pattern
    as core/engine.py's _execute_search_web) to surface recent notable-person
    interviews, then filters to YouTube URLs.

Both dedupe against DiscoveredCandidateDB before returning anything new, and
the caller (agent_pipeline_service.py) is responsible for actually inserting
the returned candidates — this module only reads and proposes.
"""

import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List

import httpx
import structlog
from anthropic import Anthropic

from ..db.database import get_database, WatchedCreatorDB, DiscoveredCandidateDB
from .ingestion_service import detect_url_type

logger = structlog.get_logger()

YOUTUBE_RSS_URL = "https://www.youtube.com/feeds/videos.xml"
# Atom + YouTube's own namespace, both needed to read <yt:videoId>/<title>/<link>
_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


def _already_known(session, external_id: str) -> bool:
    """Checked globally by external_id alone -- NOT scoped by source. The DB's
    UniqueConstraint is on (source, external_id), which would otherwise let
    the same video be discovered and sent twice: once via curated, once via
    open_discovery (confirmed in production: Daniel Kokotajlo's framework was
    emailed twice this way before this fix)."""
    return (
        session.query(DiscoveredCandidateDB)
        .filter_by(external_id=external_id)
        .first()
        is not None
    )


def discover_curated() -> List[Dict[str, Any]]:
    """Poll every active WatchedCreatorDB's channel RSS feed for videos not yet
    in DiscoveredCandidateDB. Updates last_checked_at regardless of whether new
    videos were found."""
    db = get_database()
    candidates: List[Dict[str, Any]] = []

    with db.session_scope() as session:
        creators = session.query(WatchedCreatorDB).filter_by(active=True, platform="youtube").all()

        for creator in creators:
            creator.last_checked_at = datetime.utcnow()
            try:
                resp = httpx.get(YOUTUBE_RSS_URL, params={"channel_id": creator.channel_id}, timeout=15)
                resp.raise_for_status()
                root = ET.fromstring(resp.text)
            except Exception as e:
                logger.error("discover_curated_feed_failed", creator=creator.name, channel_id=creator.channel_id, error=str(e))
                continue

            for entry in root.findall("atom:entry", _ATOM_NS):
                video_id_el = entry.find("yt:videoId", _ATOM_NS)
                title_el = entry.find("atom:title", _ATOM_NS)
                if video_id_el is None or not (video_id_el.text or "").strip():
                    continue
                video_id = video_id_el.text.strip()
                if _already_known(session, video_id):
                    continue
                candidates.append({
                    "external_id": video_id,
                    "url": f"https://www.youtube.com/watch?v={video_id}",
                    "creator_name": creator.name,
                    "title_hint": (title_el.text or "").strip() if title_el is not None else "",
                })

    return candidates


_OPEN_DISCOVERY_PROMPT = """Search the web for notable interviews, podcast episodes, or long-form \
conversations published in the last few days, featuring a well-known founder, \
executive, researcher, author, or other public figure whose thinking would be \
worth extracting into a structured framework for a business/startup audience.

Do NOT include anything primarily about: partisan politics, war/military \
conflict/geopolitics, or criminal activity -- this feeds a publicly-published \
newsletter with no human review before posting, so err on the side of \
excluding borderline cases rather than including them.

Return ONLY a JSON array (no other text), each item shaped exactly like:
{"title": "...", "url": "https://www.youtube.com/watch?v=...", "persona_name": "..."}

Only include YouTube URLs. Only include real interviews you found via search \
— never invent a URL. Return at most 10 items, fewer if you found fewer \
genuinely strong candidates."""


def discover_open(client: Anthropic) -> List[Dict[str, Any]]:
    """Ask Claude (with the hosted web_search tool) for recent notable-person
    interview URLs, filter to ones that resolve as YouTube, dedupe against
    DiscoveredCandidateDB."""
    db = get_database()

    try:
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=2048,
            tools=[{"type": "web_search_20250305", "name": "web_search"}],
            messages=[{"role": "user", "content": _OPEN_DISCOVERY_PROMPT}],
        )
        text_blocks = [b.text for b in response.content if hasattr(b, "text")]
        raw_text = " ".join(text_blocks).strip()
    except Exception as e:
        logger.error("discover_open_search_failed", error=str(e))
        return []

    try:
        match = re.search(r"\[.*\]", raw_text, re.DOTALL)
        items = json.loads(match.group(0)) if match else []
    except Exception as e:
        logger.error("discover_open_parse_failed", error=str(e), raw_text=raw_text[:500])
        return []

    candidates: List[Dict[str, Any]] = []
    with db.session_scope() as session:
        for item in items:
            url = (item.get("url") or "").strip()
            if not url or detect_url_type(url) != "youtube":
                continue
            video_id_match = re.search(r"(?:v=|youtu\.be/)([\w-]{11})", url)
            if not video_id_match:
                continue
            video_id = video_id_match.group(1)
            if _already_known(session, video_id):
                continue
            candidates.append({
                "external_id": video_id,
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "creator_name": (item.get("persona_name") or "").strip(),
                "title_hint": (item.get("title") or "").strip(),
            })

    return candidates
