"""Tacit Twin Engine - Combines coaching, context, and document intelligence"""

import json
import re
import time
import structlog
import uuid
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from anthropic import Anthropic, APIStatusError

from .config import TacitConfig
from ..services.vector_service import VectorService
from ..services.ingestion_service import DEFERRED_EXTRACTION_TYPES, normalize_url
from ..models.chat import ChatMode
from ..db.database import get_database, ConversationDB, MessageDB, NodeDB, EdgeDB, PersonDB, ContextDB, DocumentDB, filter_owned_ids

logger = structlog.get_logger()


class TacitEngine:
    """
    Main Tacit engine that orchestrates:
    - Executive coaching
    - Context retrieval
    - Document search
    - Unified intelligent responses
    """

    def __init__(self, config: Optional[TacitConfig] = None, graph_service=None):
        """Initialize the Tacit engine"""

        self.config = config or TacitConfig.load()
        self.client = Anthropic(api_key=self.config.anthropic_api_key)
        self.vector_service = VectorService(self.config.chroma_persist_dir)
        self.db = get_database()
        self.graph_service = graph_service

        # In-memory cache: session_id -> list of message dicts
        # Populated lazily from DB on first access
        self.conversations: Dict[str, List[Dict[str, Any]]] = {}

        logger.info(
            "tacit_engine_initialized",
            model=self.config.default_model,
            user=self.config.user_name
        )

    # ==================== DB HELPERS ====================

    def _ensure_conversation(self, session_id: str, user_id: str = None) -> None:
        """Create a ConversationDB record if one doesn't exist yet."""
        session = self.db.get_session()
        try:
            existing = session.query(ConversationDB).filter_by(id=session_id).first()
            if not existing:
                session.add(ConversationDB(id=session_id, user_id=user_id))
                session.commit()
            elif user_id and not existing.user_id:
                existing.user_id = user_id
                session.commit()
        finally:
            session.close()

    def _load_from_db(self, session_id: str, user_id: str = None) -> List[Dict[str, Any]]:
        """Load all messages for a session from the DB. Validates user_id if provided."""
        session = self.db.get_session()
        try:
            # Verify user owns this conversation if user_id provided
            if user_id:
                conv = session.query(ConversationDB).filter_by(id=session_id, user_id=user_id).first()
                if not conv:
                    logger.warning("unauthorized_conversation_access", session_id=session_id, user_id=user_id)
                    return []

            rows = (
                session.query(MessageDB)
                .filter_by(conversation_id=session_id)
                .order_by(MessageDB.timestamp)
                .all()
            )
            result = []
            for m in rows:
                entry: Dict[str, Any] = {
                    "role": m.role,
                    "content": m.content,
                    "timestamp": m.timestamp,
                }
                if m.mode:
                    entry["mode"] = m.mode
                if m.sources:
                    entry["sources"] = m.sources
                result.append(entry)
            return result
        finally:
            session.close()

    def _persist_message(
        self,
        session_id: str,
        role: str,
        content: str,
        mode: Optional[str] = None,
        sources: Optional[List] = None,
    ) -> None:
        """Write a single message to DB and bump conversation metadata."""
        session = self.db.get_session()
        try:
            session.add(MessageDB(
                id=str(uuid.uuid4()),
                conversation_id=session_id,
                role=role,
                content=content,
                timestamp=datetime.utcnow(),
                mode=mode,
                sources=sources or [],
            ))
            conv = session.query(ConversationDB).filter_by(id=session_id).first()
            if conv:
                conv.last_activity = datetime.utcnow()
                conv.message_count = (conv.message_count or 0) + 1
            session.commit()
        finally:
            session.close()

    # ==================== PUBLIC API ====================

    def process_message(
        self,
        session_id: str,
        user_message: str,
        mode: Optional[ChatMode] = None,
        user_id: Optional[str] = None,
        user_email: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Process a user message and generate twin response.

        Args:
            session_id: Session identifier
            user_message: Message from user
            mode: Optional chat mode (general, coaching, query)
            user_id: Optional Clerk user ID for usage tracking

        Returns:
            Dict with response, sources, and metadata
        """
        # Check token limit before processing (usage v1 — remains the real enforcer
        # until FEATURE_USAGE_V2 is on; see core/entitlements.py's module docstring)
        message_id = str(uuid.uuid4())
        if user_id:
            from .usage import check_limit
            check_limit(user_id, email=user_email)

            from .entitlements import check_and_reserve
            check_and_reserve(user_id, "query", email=user_email)

        # Ensure a DB record exists for this session, tagged with user_id from the start
        self._ensure_conversation(session_id, user_id=user_id)

        # Populate in-memory cache from DB if this is the first access
        if session_id not in self.conversations:
            self.conversations[session_id] = self._load_from_db(session_id, user_id=user_id)

        # Persist + cache the user message
        self._persist_message(session_id, "user", user_message)
        self.conversations[session_id].append({
            "role": "user",
            "content": user_message,
            "timestamp": datetime.utcnow(),
        })

        # Determine mode if not specified
        if mode is None:
            mode = self._determine_mode(user_message)

        # Retrieve relevant context and documents
        is_temporal = self._is_temporal_query(user_message)
        knowledge = self._retrieve_knowledge(user_message, user_id=user_id)

        # For temporal queries, also add a chronologically sorted node list
        if is_temporal:
            knowledge["recent_nodes"] = self._get_recent_nodes(limit=10, user_id=user_id)

        # Always inject complete canvas inventory so chat sees all nodes in real-time
        knowledge["canvas_nodes"] = self._get_all_canvas_nodes(user_id=user_id)

        # Inject note content so Claude can read saved text notes
        knowledge["notes"] = self._get_notes_for_context(user_id=user_id)

        # Inject all people for context
        knowledge["people"] = self._get_all_people(user_id=user_id)

        # Inject recent chat history (previous convos in this session)
        conversation_history = self.conversations.get(session_id, [])
        recent_messages = []
        for msg in conversation_history[-10:]:  # Last 10 messages
            if msg["role"] in ["user", "assistant"]:
                recent_messages.append({
                    "role": msg["role"],
                    "content": msg["content"][:500] if msg.get("content") else ""
                })
        if recent_messages:
            knowledge["chat_history"] = recent_messages

        # Add orphan nodes context
        knowledge["orphan_nodes"] = self._get_orphan_nodes(user_id=user_id)

        # Build enhanced prompt with knowledge
        system_prompt = self._build_prompt(mode, knowledge)

        # All tool categories always available; Claude decides when to call each
        # (previously canvas tools were gated per-message on a linking-intent keyword
        # check, which caused the model to see a different tool list turn-to-turn and
        # incorrectly deny having canvas capabilities when the gate was closed)
        enable_canvas_tools = True
        enable_ingest_tool = True

        # Stash user_id so chaos_canvas tool can scope to the right user
        self._current_user_id = user_id

        # Generate response
        response_text, actions, usage = self._generate_response(
            system_prompt,
            self.conversations[session_id],
            enable_canvas_tools=enable_canvas_tools,
            enable_ingest_tool=enable_ingest_tool,
        )

        # Record token usage (usage v1 — kept running through the shadow period)
        if user_id and usage:
            from .usage import record_usage
            record_usage(user_id, usage.input_tokens, usage.output_tokens)

            from .entitlements import record_action
            record_action(
                user_id, "query", dedupe_key=f"query:{session_id}:{message_id}",
                input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
            )

        # Persist + cache the assistant response
        mode_str = mode.value if hasattr(mode, "value") else str(mode)
        self._persist_message(
            session_id, "assistant", response_text,
            mode=mode_str, sources=knowledge.get("sources", [])
        )
        self.conversations[session_id].append({
            "role": "assistant",
            "content": response_text,
            "timestamp": datetime.utcnow(),
            "mode": mode,
            "sources": knowledge.get("sources", []),
        })

        logger.info(
            "message_processed",
            session_id=session_id,
            mode=mode,
            sources_count=len(knowledge.get("sources", [])),
            actions_count=len(actions)
        )

        return {
            "response": response_text,
            "mode": mode,
            "sources": knowledge.get("sources", []),
            "actions": actions,
            "metadata": {
                "contexts_found": len(knowledge.get("contexts", [])),
                "documents_found": len(knowledge.get("documents", [])),
            },
        }

    def get_conversation(self, session_id: str, user_id: str = None) -> List[Dict[str, Any]]:
        """Get conversation history for a session (from cache or DB). Validates user_id if provided."""
        if session_id not in self.conversations:
            self.conversations[session_id] = self._load_from_db(session_id, user_id=user_id)
        return self.conversations[session_id]

    def clear_conversation(self, session_id: str, user_id: str = None) -> None:
        """Delete conversation and all its messages. Validates user_id if provided."""
        session = self.db.get_session()
        try:
            # Verify ownership if user_id provided
            if user_id:
                conv = session.query(ConversationDB).filter_by(id=session_id, user_id=user_id).first()
                if not conv:
                    raise ValueError(f"Conversation {session_id} not found or user does not own it")

            session.query(MessageDB).filter_by(conversation_id=session_id).delete()
            session.query(ConversationDB).filter_by(id=session_id).delete()
            session.commit()
        finally:
            session.close()

        self.conversations.pop(session_id, None)
        logger.info("conversation_cleared", session_id=session_id, user_id=user_id)

    def get_stats(self) -> Dict[str, Any]:
        """Get engine statistics."""
        vector_stats = self.vector_service.get_stats()

        from ..db.database import NodeDB, EdgeDB
        session = self.db.get_session()
        try:
            conv_count = session.query(ConversationDB).count()
            msg_count = session.query(MessageDB).count()
            node_count = session.query(NodeDB).count()
            edge_count = session.query(EdgeDB).count()
        finally:
            session.close()

        return {
            "active_conversations": conv_count,
            "total_messages": msg_count,
            "graph_nodes": node_count,
            "graph_edges": edge_count,
            "vector_db": vector_stats,
            "config": {
                "user": self.config.user_name,
                "model": self.config.default_model,
            },
        }

    # ==================== PRIVATE ====================

    def _determine_mode(self, message: str) -> ChatMode:
        message_lower = message.lower()

        coaching_keywords = [
            "help me think", "struggle", "challenge", "decision", "should i",
            "advice", "coach", "grow", "develop", "feedback", "improve"
        ]
        query_keywords = [
            "what did", "when did", "have i", "did i", "my decision",
            "tell me about", "find", "show me", "search"
        ]

        coaching_score = sum(1 for k in coaching_keywords if k in message_lower)
        query_score = sum(1 for k in query_keywords if k in message_lower)

        if coaching_score > query_score:
            return ChatMode.COACHING
        elif query_score > 0:
            return ChatMode.QUERY
        else:
            return ChatMode.GENERAL

    _TEMPORAL_KEYWORDS = {
        "last", "latest", "recent", "recently", "newest", "new", "today",
        "yesterday", "added", "first", "oldest", "when", "timeline", "history",
    }

    def _is_temporal_query(self, query: str) -> bool:
        words = set(re.sub(r'[^\w\s]', '', query.lower()).split())
        return len(words & self._TEMPORAL_KEYWORDS) >= 1

    def _get_recent_nodes(self, limit: int = 10, user_id: str = None) -> List[Dict[str, Any]]:
        """Fetch nodes sorted by created_at descending from SQLite. Fails closed:
        a falsy user_id returns nothing rather than every tenant's nodes — every
        caller today always passes a real user_id, so this only matters as a
        guardrail against a future/latent caller that doesn't."""
        if not user_id:
            return []
        session = self.db.get_session()
        try:
            query = session.query(NodeDB).filter_by(status="done").filter(NodeDB.user_id == user_id)
            nodes = query.order_by(NodeDB.created_at.desc()).limit(limit).all()
            return [
                {
                    "id": n.id,
                    "content": f"{n.title or ''}\n{n.summary or ''}\n{(n.content or '')[:1500]}",
                    "metadata": {
                        "title": n.title or "",
                        "type": n.type,
                        "url": n.url or "",
                        "tags": ", ".join(n.tags or []),
                        "created_at": n.created_at.isoformat() if n.created_at else "",
                        "category": (n.node_meta or {}).get("category", ""),
                        "purpose": (n.node_meta or {}).get("purpose", ""),
                    },
                    "relevance_score": 1.0,
                }
                for n in nodes
            ]
        finally:
            session.close()

    def _get_notes_for_context(self, user_id: str = None) -> list:
        """Fetch all text notes with content for system prompt injection."""
        with self.db.session_scope() as s:
            query = s.query(NodeDB).filter(NodeDB.type == "note", NodeDB.status == "done")
            if user_id:
                query = query.filter(NodeDB.user_id == user_id)
            notes = query.order_by(NodeDB.created_at.desc()).all()
            return [
                {
                    "id": n.id,
                    "title": n.title or "Untitled",
                    "summary": n.summary or "",
                    "content": (n.content or "")[:2000],
                    "tags": n.tags or [],
                    "created_at": n.created_at.isoformat()[:10] if n.created_at else "",
                }
                for n in notes
            ]

    def _get_all_canvas_nodes(self, user_id: str = None) -> list:
        """Fetch compact inventory of canvas nodes for real-time awareness."""
        session = self.db.get_session()
        try:
            query = session.query(NodeDB)
            if user_id:
                query = query.filter(NodeDB.user_id == user_id)
            nodes = query.order_by(NodeDB.created_at.desc()).all()
            result = []
            for n in nodes:
                result.append({
                    "id": n.id,
                    "title": n.title or n.url or "Untitled",
                    "url": n.url or "",
                    "type": n.type,
                    "status": n.status,
                    "created_at": n.created_at.isoformat()[:10] if n.created_at else "",
                    "category": (n.node_meta or {}).get("category", ""),
                    "summary": (n.summary or "")[:200],
                })
            return result
        finally:
            session.close()

    def _get_orphan_nodes(self, user_id: str = None) -> List[Dict[str, str]]:
        """Find nodes with zero edges."""
        session = self.db.get_session()
        try:
            query = session.query(NodeDB).filter_by(status="done")
            if user_id:
                query = query.filter(NodeDB.user_id == user_id)
            all_nodes = query.all()
            node_ids = {n.id for n in all_nodes}
            edges = session.query(EdgeDB).filter(
                EdgeDB.source_id.in_(node_ids) | EdgeDB.target_id.in_(node_ids)
            ).all() if node_ids else []
            connected_ids = set()
            for e in edges:
                connected_ids.add(e.source_id)
                connected_ids.add(e.target_id)
            return [
                {"id": n.id, "title": n.title or "Untitled"}
                for n in all_nodes
                if n.id not in connected_ids
            ]
        finally:
            session.close()

    def _get_all_people(self, user_id: str = None) -> List[Dict[str, Any]]:
        """Get all people for context injection."""
        session = self.db.get_session()
        try:
            from ..db.database import PersonDB
            query = session.query(PersonDB)
            if user_id:
                query = query.filter(PersonDB.user_id == user_id)
            people = query.order_by(PersonDB.last_mentioned_at.desc()).limit(20).all()
            return [self._person_to_dict(p) for p in people]
        except Exception as e:
            logger.error("get_all_people_error", error=str(e))
            return []
        finally:
            session.close()

    def _scan_for_people(self, query: str, user_id: str = None) -> List[Dict[str, Any]]:
        """Scan query for known person names (case-insensitive word-boundary match).
        Scoped to user_id — this reads AND writes (mention_count/last_mentioned_at),
        so an unscoped scan would both leak and mutate another user's contacts."""
        if not user_id:
            return []
        db_session = self.db.get_session()
        try:
            all_people = db_session.query(PersonDB).filter(PersonDB.user_id == user_id).all()
            if not all_people:
                return []
            query_lower = query.lower()
            matched, seen = [], set()
            for person in all_people:
                pattern = r'\b' + re.escape(person.name_lower) + r'\b'
                if re.search(pattern, query_lower) and person.id not in seen:
                    matched.append(person)
                    seen.add(person.id)
            if not matched:
                return []
            now = datetime.utcnow()
            for p in matched:
                p.last_mentioned_at = now
                p.mention_count = (p.mention_count or 0) + 1
            db_session.commit()
            return [self._person_to_dict(p) for p in matched]
        except Exception as e:
            logger.error("people_scan_error", error=str(e))
            return []
        finally:
            db_session.close()

    def _person_to_dict(self, person: PersonDB) -> Dict[str, Any]:
        return {
            "id": person.id,
            "name": person.name,
            "role": person.role or "",
            "organization": person.organization or "",
            "relationship": person.relationship or "",
            "context": person.context or "",
            "action_items": person.action_items or [],
            "notes": person.notes or [],
            "last_mentioned_at": person.last_mentioned_at.isoformat() if person.last_mentioned_at else "",
        }

    def _retrieve_knowledge(self, query: str, user_id: str = None) -> Dict[str, Any]:
        try:
            results = self.vector_service.search_all(
                query=query,
                context_limit=self.config.context_top_k,
                document_limit=self.config.search_top_k,
                node_limit=10,
                node_filter={"user_id": user_id} if user_id else None
            )

            relevant_contexts = [
                ctx for ctx in results.get("contexts", [])
                if ctx.get("relevance_score", 0) > self.config.min_relevance_score
            ]
            relevant_documents = [
                doc for doc in results.get("documents", [])
                if doc.get("relevance_score", 0) > self.config.min_relevance_score
            ]
            # Always include top nodes — canvas content is always relevant context.
            # Vector search already ranks by similarity so top results are most relevant.
            # For temporal queries, also include recent nodes sorted by date.
            relevant_nodes = results.get("nodes", [])

            # Nodes are now scoped to this user at the query level (node_filter above),
            # but contexts/documents still have no user_id in their Chroma metadata, so
            # search_all() queries those across every user's embeddings — results here
            # can include other users' private contexts and document chunks. Re-verify
            # ownership against SQL (source of truth for user_id) before any of this
            # reaches the prompt, for all three categories (legacy nodes indexed before
            # the filter existed won't match it either). filter_owned_ids treats a
            # missing user_id as "owns nothing" rather than skipping the check.
            node_ids = {n["id"] for n in relevant_nodes}
            context_ids = {c["id"] for c in relevant_contexts}
            document_ids = {
                d["metadata"].get("document_id")
                for d in relevant_documents
                if d["metadata"].get("document_id")
            }
            session = self.db.get_session()
            try:
                owned_node_ids = filter_owned_ids(session, NodeDB, node_ids, user_id)
                owned_context_ids = filter_owned_ids(session, ContextDB, context_ids, user_id)
                owned_document_ids = filter_owned_ids(session, DocumentDB, document_ids, user_id)
            finally:
                session.close()
            relevant_nodes = [n for n in relevant_nodes if n["id"] in owned_node_ids]
            relevant_contexts = [c for c in relevant_contexts if c["id"] in owned_context_ids]
            relevant_documents = [
                d for d in relevant_documents
                if d["metadata"].get("document_id") in owned_document_ids
            ]

            if self._is_temporal_query(query):
                recent_nodes = self._get_recent_nodes(limit=10, user_id=user_id)
                # Merge: add recent nodes not already in results
                existing_ids = {n["id"] for n in relevant_nodes}
                for rn in recent_nodes:
                    if rn["id"] not in existing_ids:
                        relevant_nodes.append(rn)
                        existing_ids.add(rn["id"])
            node_ids_missing_date = [
                n["id"] for n in relevant_nodes
                if not n["metadata"].get("created_at")
            ]
            if node_ids_missing_date:
                session = self.db.get_session()
                try:
                    rows = session.query(NodeDB).filter(NodeDB.id.in_(node_ids_missing_date)).all()
                    date_map = {r.id: r.created_at.isoformat() if r.created_at else "" for r in rows}
                    for n in relevant_nodes:
                        if not n["metadata"].get("created_at") and n["id"] in date_map:
                            n["metadata"]["created_at"] = date_map[n["id"]]
                finally:
                    session.close()

            sources = []
            for ctx in relevant_contexts:
                sources.append({
                    "type": "context",
                    "id": ctx["id"],
                    "title": ctx["metadata"].get("title", "Untitled Context"),
                    "context_type": ctx["metadata"].get("type", "unknown"),
                    "date": ctx["metadata"].get("created_at", None),
                    "relevance": round(ctx["relevance_score"], 2),
                })
            for doc in relevant_documents:
                sources.append({
                    "type": "document",
                    "id": doc["metadata"].get("document_id", "unknown"),
                    "filename": doc["metadata"].get("filename", "Unknown Document"),
                    "page": doc["metadata"].get("page_number", None),
                    "relevance": round(doc["relevance_score"], 2),
                })
            for node in relevant_nodes:
                sources.append({
                    "type": "node",
                    "id": node["id"],
                    "title": node["metadata"].get("title", "Untitled"),
                    "node_type": node["metadata"].get("type", "unknown"),
                    "url": node["metadata"].get("url", ""),
                    "created_at": node["metadata"].get("created_at", ""),
                    "relevance": round(node["relevance_score"], 2),
                })

            # Fetch graph edges connecting retrieved nodes and their neighbors
            edges = []
            if self.graph_service and relevant_nodes:
                node_ids = [n["id"] for n in relevant_nodes]
                edges = self.graph_service.get_edges_for_nodes(node_ids, user_id=user_id)

            people = self._scan_for_people(query, user_id=user_id)

            return {
                "contexts": relevant_contexts,
                "documents": relevant_documents,
                "nodes": relevant_nodes,
                "edges": edges,
                "sources": sources,
                "people": people,
            }
        except Exception as e:
            logger.error("knowledge_retrieval_error", error=str(e))
            return {"contexts": [], "documents": [], "edges": [], "sources": [], "people": []}

    def _build_prompt(self, mode: ChatMode, knowledge: Dict[str, Any]) -> str:
        base_prompt = self.config.get_system_prompt()
        knowledge_section = []

        # People context injected first so Claude sees it before all other knowledge
        people = knowledge.get("people", [])
        if people:
            knowledge_section.append("\n## People Context\n")
            for person in people:
                header = f"### {person['name']}"
                if person.get("role"):         header += f" — {person['role']}"
                if person.get("organization"): header += f" at {person['organization']}"
                knowledge_section.append(header)
                if person.get("relationship"): knowledge_section.append(f"- **Relationship:** {person['relationship']}")
                if person.get("context"):      knowledge_section.append(f"- **Context:** {person['context']}")
                items = person.get("action_items") or []
                if items:
                    knowledge_section.append("- **Action Items:** " + " | ".join(items))
                for note in (person.get("notes") or [])[-3:]:
                    txt = note.get("text", "") if isinstance(note, dict) else str(note)
                    dat = (note.get("date", "")[:10] if isinstance(note, dict) else "")
                    knowledge_section.append(f"- *Note{' ' + dat if dat else ''}:* {txt}")
                knowledge_section.append("")

        canvas_nodes = knowledge.get("canvas_nodes", [])
        if canvas_nodes:
            total = len(canvas_nodes)
            done_count = sum(1 for n in canvas_nodes if n["status"] == "done")
            knowledge_section.append(f"\n## Canvas ({total} nodes, {done_count} processed)\n")
            for n in canvas_nodes:
                status_flag = "" if n["status"] == "done" else f" [{n['status']}]"
                cat_str = f" — {n['category']}" if n["category"] else ""
                date_str = f" · added {n['created_at']}" if n["created_at"] else ""
                title_line = f"- **{n['title']}**{status_flag} ({n['type']}{cat_str}{date_str})"
                if n["url"]:
                    title_line += f" — {n['url']}"
                knowledge_section.append(title_line)
                if n["status"] == "done" and n["summary"]:
                    knowledge_section.append(f"  ↳ {n['summary']}")
            knowledge_section.append("")

        notes = knowledge.get("notes", [])
        if notes:
            knowledge_section.append("\n## Saved Text Notes\n")
            for n in notes:
                date_str = f" · {n['created_at']}" if n["created_at"] else ""
                knowledge_section.append(f"- **{n['title']}**{date_str}")
                if n["summary"]:
                    knowledge_section.append(f"  Summary: {n['summary']}")
                if n["content"]:
                    knowledge_section.append(f"  Content: {n['content'][:800]}")
            knowledge_section.append("")

        if knowledge.get("contexts"):
            knowledge_section.append("\n## Relevant Contexts from Your Knowledge Base\n")
            for i, ctx in enumerate(knowledge["contexts"][:5], 1):
                title = ctx["metadata"].get("title", "Untitled")
                ctx_type = ctx["metadata"].get("type", "unknown")
                created = ctx["metadata"].get("created_at", "unknown date")
                knowledge_section.append(f"{i}. **{title}** ({ctx_type}) - {created}")
                knowledge_section.append(f"   {ctx['content']}\n")

        if knowledge.get("documents"):
            knowledge_section.append("\n## Relevant Document Excerpts\n")
            for i, doc in enumerate(knowledge["documents"][:3], 1):
                filename = doc["metadata"].get("filename", "Unknown")
                page = doc["metadata"].get("page_number", "?")
                knowledge_section.append(f"{i}. **{filename}** (page {page})")
                knowledge_section.append(f"   {doc['content'][:500]}...\n")

        if knowledge.get("chat_history"):
            knowledge_section.append("\n## Earlier in This Conversation\n")
            for msg in knowledge["chat_history"]:
                role_prefix = "You:" if msg["role"] == "user" else "Claude:"
                content = msg["content"][:300]
                knowledge_section.append(f"**{role_prefix}** {content}")
            knowledge_section.append("")

        if knowledge.get("nodes"):
            knowledge_section.append("\n## Relevant Knowledge Graph Nodes\n")
            for i, node in enumerate(knowledge["nodes"][:5], 1):
                title = node["metadata"].get("title", "Untitled")
                ntype = node["metadata"].get("type", "unknown")
                category = node["metadata"].get("category", "")
                purpose = node["metadata"].get("purpose", "")
                created = node["metadata"].get("created_at", "")
                cat_str = f" - {category}" if category else ""
                date_str = f" - added {created[:10]}" if created else ""
                knowledge_section.append(f"{i}. **{title}** ({ntype}{cat_str}{date_str})")
                if purpose:
                    knowledge_section.append(f"   Purpose: {purpose}")
                knowledge_section.append(f"   {node['content'][:1500]}\n")

        recent_nodes = knowledge.get("recent_nodes", [])
        if recent_nodes:
            knowledge_section.append("\n## All Canvas Nodes (sorted by most recently added)\n")
            for i, node in enumerate(recent_nodes, 1):
                title = node["metadata"].get("title", "Untitled")
                ntype = node["metadata"].get("type", "unknown")
                category = node["metadata"].get("category", "")
                created = node["metadata"].get("created_at", "")
                cat_str = f" - {category}" if category else ""
                date_str = f" - added {created[:10]}" if created else ""
                knowledge_section.append(f"{i}. **{title}** ({ntype}{cat_str}{date_str})")

        orphans = knowledge.get("orphan_nodes", [])
        if orphans:
            knowledge_section.append("\n## Unconnected Nodes (no edges)\n")
            for o in orphans[:5]:
                knowledge_section.append(f"- **{o['title']}** — has no connections yet")
            knowledge_section.append("")

        edges = knowledge.get("edges", [])
        if edges:
            knowledge_section.append("\n## Connections Between Nodes\n")
            for e in edges:
                strength_pct = f" ({e['strength']:.0%})" if e.get("strength") else ""
                knowledge_section.append(
                    f"- **{e['source_title']}** --[{e['label']}]--> **{e['target_title']}**{strength_pct}"
                )
            knowledge_section.append("")

        mode_guidance = ""
        if mode == ChatMode.COACHING:
            mode_guidance = self.config.get_coaching_prompt_addition()
        elif mode == ChatMode.QUERY:
            mode_guidance = """
## Query Mode

The user is looking for specific information from their knowledge base.
- Answer directly based on the provided contexts and documents
- Cite specific sources
- If information is not in the knowledge base, say so clearly
- Be concise and factual
"""

        return "\n".join([
            base_prompt,
            "".join(knowledge_section) if knowledge_section else "",
            mode_guidance,
        ])

    # ==================== PEOPLE TOOLS ====================

    _PEOPLE_TOOLS = [
        {
            "name": "record_person",
            "description": (
                "Record or update a person in memory. "
                "ALWAYS call this immediately when: "
                "(1) the user introduces a person by name with ANY detail — even just their role or relationship; "
                "(2) the user shares ANYTHING new about a known person, no matter how casual or anecdotal. "
                "Capture it in 'note' exactly as the user said it, or as a concise paraphrase. "
                "Never wait for 'enough' context — one sentence is enough to record. "
                "Do NOT call for public figures unless the user has a personal relationship with them."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "name":         {"type": "string"},
                    "role":         {"type": "string"},
                    "organization": {"type": "string"},
                    "relationship": {"type": "string", "description": "e.g. 'direct report', 'investor', 'peer'"},
                    "context":      {"type": "string", "description": "Concise context paragraph"},
                    "action_items": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Full current list of action items for this person"
                    },
                    "note": {"type": "string", "description": "Single note to append from this conversation"}
                },
                "required": ["name"]
            }
        }
    ]

    # ==================== SEARCH TOOLS ====================

    _SEARCH_TOOLS = [
        {
            "name": "search_web",
            "description": (
                "Search the internet for current information, recent news, or facts "
                "not present in the user's knowledge base. Use this when the user "
                "explicitly asks to search the web, needs up-to-date information, or "
                "asks about something external that isn't in their canvas or documents. "
                "Do NOT use for questions that can be answered from the canvas."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Concise search query"
                    }
                },
                "required": ["query"]
            }
        }
    ]

    # ==================== URL DETECTION ====================

    _URL_RE = re.compile(r'https?://\S+', re.IGNORECASE)

    def _has_url(self, message: str) -> bool:
        return bool(self._URL_RE.search(message))

    _NOTE_KEYWORDS = {"note", "save", "remember", "capture", "jot"}

    def _should_offer_note_tool(self, message: str) -> bool:
        if len(message) > 300:
            return True
        lower = message.lower()
        return any(kw in lower for kw in self._NOTE_KEYWORDS)

    # ==================== CANVAS TOOLS ====================

    _CHAOS_TOOLS = [
        {
            "name": "arrange_canvas",
            "description": (
                "Auto-arrange all cards on the canvas, either grouped by category or "
                "ordered by date. Call this when the user says 'arrange', 'clean', "
                "'clean up', 'tidy', 'organize my canvas', 'sort by category', "
                "'order by date', 'sort these by when I added them', etc. If the "
                "request doesn't say how (e.g. just 'arrange' or 'clean up'), default "
                "mode to 'date'."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "mode": {
                        "type": "string",
                        "enum": ["date", "category"],
                        "description": "'date' orders newest-first by when each card was added (the default when unspecified); 'category' groups cards by their category."
                    }
                },
                "required": []
            }
        },
        {
            "name": "chaos_canvas",
            "description": (
                "Scatter all cards on the user's canvas to wild, random positions "
                "as a fun game / easter egg. Call this when the user asks to 'make it messy', "
                "'chaos mode', 'scatter everything', 'go crazy', 'mess up my canvas', etc. "
                "It's a playful feature — lean into it with a fun response."
            ),
            "input_schema": {"type": "object", "properties": {}, "required": []}
        }
    ]

    _CANVAS_TOOLS = [
        {
            "name": "search_canvas_nodes",
            "description": (
                "Search the canvas for nodes (YouTube videos, articles, web pages) "
                "by topic, title, or content. Returns matching node IDs and titles only "
                "-- NOT the actual transcript/article text. If the user wants specific "
                "details, exact quotes, or a close reading of one result, call "
                "get_node_content with its ID next."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query to find matching canvas nodes"
                    }
                },
                "required": ["query"]
            }
        },
        {
            "name": "get_node_content",
            "description": (
                "Fetch the FULL transcript/article text of one specific canvas node by its "
                "ID, not just its title/summary. Use this whenever the user asks for "
                "specific quotes, exact details, or a close reading of one particular "
                "video/article (e.g. 'what exactly did they say about X', 'list every "
                "product mentioned', 'pull the exact line where...') -- search_canvas_nodes "
                "alone only returns titles, not content, and is not enough to answer these. "
                "Call search_canvas_nodes first to find the right node ID, then call this."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "node_id": {
                        "type": "string",
                        "description": "ID of the node to read in full, from search_canvas_nodes's results"
                    }
                },
                "required": ["node_id"]
            }
        },
        {
            "name": "create_canvas_edge",
            "description": (
                "Create a labelled connection (edge) between two canvas nodes. "
                "Use this after finding the node IDs with search_canvas_nodes."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "source_id": {
                        "type": "string",
                        "description": "ID of the source node"
                    },
                    "target_id": {
                        "type": "string",
                        "description": "ID of the target node"
                    },
                    "label": {
                        "type": "string",
                        "description": "Short label describing the relationship (e.g. 'related to', 'builds on')"
                    }
                },
                "required": ["source_id", "target_id", "label"]
            }
        },
        {
            "name": "delete_canvas_edge",
            "description": (
                "Delete a connection (edge) between two canvas nodes. "
                "Use search_canvas_nodes first to find the node IDs, then delete the edge between them."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "source_id": {
                        "type": "string",
                        "description": "ID of one of the connected nodes"
                    },
                    "target_id": {
                        "type": "string",
                        "description": "ID of the other connected node"
                    }
                },
                "required": ["source_id", "target_id"]
            }
        },
        {
            "name": "delete_canvas_node",
            "description": (
                "Permanently delete a node from the canvas and remove it from memory. "
                "Use when the user explicitly asks to delete or remove a specific node, or to clean up duplicates. "
                "Always tell the user which node(s) you are about to delete before calling this tool."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "node_id": {
                        "type": "string",
                        "description": "The ID of the node to delete (from the canvas inventory)"
                    },
                    "reason": {
                        "type": "string",
                        "description": "Why this node is being deleted (e.g. 'duplicate', 'user requested removal')"
                    }
                },
                "required": ["node_id"]
            }
        },
        {
            "name": "focus_canvas_node",
            "description": (
                "Open and highlight a specific card (or cards) on the user's canvas. "
                "Call this when the user asks to 'find', 'show me', 'open', 'take me to', "
                "'where is', 'locate', or 'highlight' something on their canvas. "
                "Unlike search_canvas_nodes, this actually opens the card in the UI — "
                "use it when the user wants to see the card itself, not just a text answer about it."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The topic, title, or content to find on the canvas"
                    }
                },
                "required": ["query"]
            }
        }
    ]

    # ==================== INGEST TOOL ====================

    _NOTE_TOOLS = [
        {
            "name": "create_text_note",
            "description": (
                "Save raw text content as a note. Notes appear on the canvas and in the Notes section. "
                "Use when the user pastes article text, quotes, or asks to save/note/remember something as text. "
                "Also use when a URL can't be scraped (e.g. X/Twitter) and the user pastes the content manually. "
                "Generate a concise title from the content if the user doesn't provide one."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "content": {
                        "type": "string",
                        "description": "The full text content to save as a note"
                    },
                    "title": {
                        "type": "string",
                        "description": "Short title for the note. Derive from content if not provided."
                    }
                },
                "required": ["content"]
            }
        }
    ]

    _INGEST_TOOLS = [
        {
            "name": "ingest_url",
            "description": (
                "Add a URL to the user's canvas by ingesting it. "
                "Call this when the user pastes a URL or asks to add/save/bookmark a link. "
                "Do NOT call this for URLs already on the canvas."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "The full http/https URL to ingest"
                    }
                },
                "required": ["url"]
            }
        }
    ]

    def _execute_tool(self, name: str, inputs: Dict[str, Any], actions: List[Dict]) -> Any:
        """Execute a tool call and return the result."""

        if name == "record_person":
            person_name = (inputs.get("name") or "").strip()
            if not person_name:
                return {"error": "name is required"}
            db_session = self.db.get_session()
            try:
                name_lower = person_name.lower()
                existing = db_session.query(PersonDB).filter(
                    PersonDB.name_lower == name_lower,
                    PersonDB.user_id == self._current_user_id,
                ).first()
                now = datetime.utcnow()
                if existing:
                    if inputs.get("role"):         existing.role = inputs["role"]
                    if inputs.get("organization"): existing.organization = inputs["organization"]
                    if inputs.get("relationship"): existing.relationship = inputs["relationship"]
                    if inputs.get("context"):      existing.context = inputs["context"]
                    if inputs.get("action_items") is not None:
                        existing.action_items = inputs["action_items"]
                    if inputs.get("note"):
                        notes = list(existing.notes or [])
                        notes.append({"text": inputs["note"], "date": now.isoformat()})
                        existing.notes = notes
                    existing.last_mentioned_at = now
                    existing.mention_count = (existing.mention_count or 0) + 1
                    db_session.commit()
                    actions.append({"type": "person_updated", "name": existing.name})
                    logger.info("person_updated", name=existing.name)
                    return {"success": True, "action": "updated", "name": existing.name}
                else:
                    notes = [{"text": inputs["note"], "date": now.isoformat()}] if inputs.get("note") else []
                    p = PersonDB(
                        id=str(uuid.uuid4()), name=person_name, name_lower=name_lower,
                        user_id=self._current_user_id,
                        role=inputs.get("role"), organization=inputs.get("organization"),
                        relationship=inputs.get("relationship"), context=inputs.get("context"),
                        action_items=inputs.get("action_items") or [], notes=notes,
                        first_mentioned_at=now, last_mentioned_at=now, mention_count=1,
                    )
                    db_session.add(p)
                    db_session.commit()
                    actions.append({"type": "person_created", "name": person_name})
                    logger.info("person_created", name=person_name)
                    return {"success": True, "action": "created", "name": person_name}
            except Exception as e:
                logger.error("record_person_error", error=str(e))
                return {"error": str(e)}
            finally:
                db_session.close()

        if name == "search_canvas_nodes":
            query = inputs.get("query", "")
            nodes = self.vector_service.search_nodes(
                query, limit=5, filter={"user_id": self._current_user_id or ""}
            )
            node_ids = {n["id"] for n in nodes}
            db_session = self.db.get_session()
            try:
                owned_ids = filter_owned_ids(db_session, NodeDB, node_ids, self._current_user_id)
            finally:
                db_session.close()
            return [
                {
                    "id": n["id"],
                    "title": n["metadata"].get("title", "Untitled"),
                    "type": n["metadata"].get("type", "unknown"),
                    "url": n["metadata"].get("url", ""),
                    "relevance": round(n.get("relevance_score", 0), 2)
                }
                for n in nodes
                if n["id"] in owned_ids
            ]

        if name == "get_node_content":
            # Fetches straight from NodeDB.content, NOT the vector DB's embedded
            # document text -- the latter is truncated to the first 3000 chars
            # at embed time (see graph_service.process_node's embed_text), which
            # is fine for similarity search but useless for "read the whole
            # thing" requests. A long transcript can be tens of thousands of
            # characters; capped defensively well above that so a close reading
            # works for any realistic video/article length, with a clear note
            # if something genuinely exceeds it rather than silently truncating.
            node_id = inputs.get("node_id", "")
            if not node_id:
                return {"error": "node_id is required"}
            # Generous on purpose -- Claude's context window comfortably fits this
            # alongside the rest of a conversation, and a multi-hour podcast
            # transcript can run well past 100k characters (confirmed: a real
            # transcript in this canvas is ~194k chars).
            MAX_CONTENT_CHARS = 400_000
            db_session = self.db.get_session()
            try:
                node = db_session.query(NodeDB).filter_by(id=node_id, user_id=self._current_user_id).first()
                if not node:
                    return {"error": "Node not found or not owned by user"}
                content = node.content or ""
                truncated = len(content) > MAX_CONTENT_CHARS
                return {
                    "id": node.id,
                    "title": node.title or "Untitled",
                    "summary": node.summary or "",
                    "content": content[:MAX_CONTENT_CHARS],
                    "truncated": truncated,
                }
            finally:
                db_session.close()

        if name == "create_canvas_edge":
            source_id = inputs.get("source_id", "")
            target_id = inputs.get("target_id", "")
            label = inputs.get("label", "related to")

            db_session = self.db.get_session()
            try:
                source = db_session.query(NodeDB).filter_by(id=source_id, user_id=self._current_user_id).first()
                target = db_session.query(NodeDB).filter_by(id=target_id, user_id=self._current_user_id).first()
                if not source or not target:
                    return {"error": "One or both node IDs not found in canvas"}

                edge_id = str(uuid.uuid4())
                edge = EdgeDB(
                    id=edge_id,
                    source_id=source_id,
                    target_id=target_id,
                    label=label,
                    created_at=datetime.utcnow()
                )
                db_session.add(edge)
                db_session.commit()

                actions.append({
                    "type": "edge_created",
                    "edge_id": edge_id,
                    "source_id": source_id,
                    "target_id": target_id,
                    "source_title": source.title or "Untitled",
                    "target_title": target.title or "Untitled",
                    "label": label
                })

                logger.info("canvas_edge_created", edge_id=edge_id, source=source_id, target=target_id)
                return {
                    "success": True,
                    "edge_id": edge_id,
                    "source_title": source.title or "Untitled",
                    "target_title": target.title or "Untitled"
                }
            finally:
                db_session.close()

        if name == "delete_canvas_edge":
            source_id = inputs.get("source_id", "")
            target_id = inputs.get("target_id", "")

            db_session = self.db.get_session()
            try:
                source_node = db_session.query(NodeDB).filter_by(id=source_id, user_id=self._current_user_id).first()
                target_node = db_session.query(NodeDB).filter_by(id=target_id, user_id=self._current_user_id).first()
                if not source_node or not target_node:
                    return {"error": "One or both node IDs not found in canvas"}

                edge = db_session.query(EdgeDB).filter(
                    ((EdgeDB.source_id == source_id) & (EdgeDB.target_id == target_id)) |
                    ((EdgeDB.source_id == target_id) & (EdgeDB.target_id == source_id))
                ).first()

                if not edge:
                    return {"error": "No edge found between these two nodes"}

                edge_id = edge.id
                source_title = (source_node.title or "Untitled") if source_node else "Unknown"
                target_title = (target_node.title or "Untitled") if target_node else "Unknown"

                db_session.delete(edge)
                db_session.commit()

                actions.append({
                    "type": "edge_removed",
                    "edge_id": edge_id,
                    "source_id": source_id,
                    "target_id": target_id,
                    "source_title": source_title,
                    "target_title": target_title,
                })

                logger.info("canvas_edge_deleted", edge_id=edge_id, source=source_id, target=target_id)
                return {
                    "success": True,
                    "edge_id": edge_id,
                    "source_title": source_title,
                    "target_title": target_title,
                }
            finally:
                db_session.close()

        if name == "delete_canvas_node":
            node_id = inputs.get("node_id", "")

            db_session = self.db.get_session()
            try:
                node = db_session.query(NodeDB).filter_by(id=node_id, user_id=self._current_user_id).first()
                if not node:
                    return {"error": "Node not found or not owned by user"}

                title = node.title or "Untitled"
                self.graph_service.delete_node_edges(node_id)
                self.vector_service.delete_node(node_id)
                db_session.delete(node)
                db_session.commit()

                actions.append({"type": "node_deleted", "node_id": node_id})
                logger.info("canvas_node_deleted", node_id=node_id, title=title)
                return {"success": True, "deleted": title}
            finally:
                db_session.close()

        if name == "focus_canvas_node":
            query = inputs.get("query", "")
            nodes = self.vector_service.search_nodes(
                query, limit=5, filter={"user_id": self._current_user_id or ""}
            )
            node_ids = {n["id"] for n in nodes}
            db_session = self.db.get_session()
            try:
                owned_ids = filter_owned_ids(db_session, NodeDB, node_ids, self._current_user_id)
            finally:
                db_session.close()

            matches = [
                n for n in nodes
                if n["id"] in owned_ids and n.get("relevance_score", 0) > self.config.min_relevance_score
            ]
            if not matches:
                return {"error": "No matching card found on the canvas"}

            actions.append({
                "type": "focus_nodes",
                "node_ids": [n["id"] for n in matches],
            })
            logger.info("canvas_node_focused", query=query, node_ids=[n["id"] for n in matches])
            return {
                "success": True,
                "opened": matches[0]["metadata"].get("title", "Untitled"),
                "highlighted_count": len(matches),
            }

        if name == "search_web":
            query = inputs.get("query", "")
            if not query:
                return {"error": "query is required"}
            result = self._execute_search_web(query)
            actions.append({"type": "web_search", "query": query})
            return result

        if name == "ingest_url":
            from urllib.parse import urlparse
            import random
            import threading

            url = (inputs.get("url") or "").strip()
            if not url or not url.startswith("http"):
                return {"error": "A valid http/https URL is required"}

            host = urlparse(url).netloc.lower().replace("www.", "")

            with self.db.session_scope() as s:
                target = normalize_url(url)
                existing = next(
                    (n for n in s.query(NodeDB).filter_by(user_id=self._current_user_id).filter(NodeDB.url.isnot(None))
                     if normalize_url(n.url) == target),
                    None,
                )
                if existing:
                    actions.append({"type": "duplicate_found", "node_id": existing.id})
                    return {
                        "duplicate": True,
                        "node_id": existing.id,
                        "title": existing.title or url,
                        "message": "This URL is already on your canvas.",
                    }

            if not getattr(self, "ingestion_service", None):
                return {"error": "Ingestion service unavailable"}

            canvas_x = 300.0 + random.uniform(-100, 100)
            canvas_y = 300.0 + random.uniform(-100, 100)

            try:
                node = self.ingestion_service.ingest_url(
                    url=url, canvas_x=canvas_x, canvas_y=canvas_y, user_id=self._current_user_id
                )
            except Exception as e:
                logger.error("ingest_url_tool_error", url=url, error=str(e))
                return {"error": f"Failed to start ingestion: {e}"}

            # Schedule extraction + the AI summarization pass (title/summary/
            # key_points/tags) right here, at node-creation time -- not deferred
            # until after this whole chat response finishes (the old behavior, in
            # chat.py's send_message route). Deferring it meant any failure later
            # in the same request (e.g. persisting the assistant reply) left the
            # node stuck forever with only a placeholder title and raw extracted
            # content -- no summary, no key points, since that scheduling code
            # was never reached.
            def _safe_process(node_id: str, node_url: str, node_type: str):
                try:
                    if node_type in DEFERRED_EXTRACTION_TYPES:
                        # ingest_url() returned a fast placeholder for these types
                        # without extracting content -- do that here, off the chat
                        # response path, matching ingest.py's _safe_process (the
                        # URL-bar route). Without this call, tweet/webpage/tiktok/
                        # instagram URLs pasted into chat stayed at
                        # status="processing" with blank content forever, since
                        # extract_deferred() was never invoked from this path.
                        ok = self.ingestion_service.extract_deferred(node_id, node_url, node_type)
                        if not ok:
                            return  # already marked status="error" with a message
                    if self.graph_service:
                        self.graph_service.process_node(node_id)
                except Exception as e:
                    logger.error("chat_ingest_process_failed", node_id=node_id, error=str(e))
                    try:
                        with self.db.session_scope() as s:
                            n = s.query(NodeDB).filter_by(id=node_id).first()
                            if n and n.status != "done":
                                n.status = "error"
                                n.error_message = f"Processing failed: {e}"
                    except Exception as inner:
                        logger.error("chat_ingest_status_update_failed", node_id=node_id, error=str(inner))

            threading.Thread(
                target=_safe_process, args=(node.id, node.url, node.type), daemon=True
            ).start()

            actions.append({
                "type": "ingest_started",
                "node_id": node.id,
                "url": url,
                "node_type": node.type,
                "title": node.title or url,
                "canvas_x": canvas_x,
                "canvas_y": canvas_y,
            })

            logger.info("ingest_url_tool_called", node_id=node.id, url=url)
            return {
                "success": True,
                "node_id": node.id,
                "title": node.title or url,
                "type": node.type,
                "message": "Ingestion started — the card will appear on your canvas shortly.",
            }

        if name == "create_text_note":
            import random
            content = (inputs.get("content") or "").strip()
            if not content:
                return {"error": "content is required"}

            raw_title = (inputs.get("title") or "").strip()
            title = raw_title or content[:80].split("\n")[0]

            canvas_x = 300.0 + random.uniform(-100, 100)
            canvas_y = 300.0 + random.uniform(-100, 100)
            node_id = str(uuid.uuid4())
            now = datetime.utcnow()

            user_id = getattr(self, "_current_user_id", None)
            with self.db.session_scope() as s:
                s.add(NodeDB(
                    id=node_id,
                    user_id=user_id,
                    type="note",
                    title=title[:500],
                    content=content,
                    summary=None,
                    url=None,
                    canvas_x=canvas_x,
                    canvas_y=canvas_y,
                    status="done",
                    tags=[],
                    node_meta={},
                    created_at=now,
                    processed_at=now,
                ))

            actions.append({
                "type": "node_created",
                "node_id": node_id,
                "node_type": "note",
                "title": title[:500],
                "canvas_x": canvas_x,
                "canvas_y": canvas_y,
            })

            logger.info("create_text_note_called", node_id=node_id, title=title[:40])
            return {
                "success": True,
                "node_id": node_id,
                "title": title,
                "message": "Note saved to canvas and Notes section.",
            }

        if name == "arrange_canvas":
            mode = inputs.get("mode") or "date"
            actions.append({"type": "arrange_canvas", "mode": mode})
            return {"success": True, "message": f"Arranging canvas by {mode}."}

        if name == "chaos_canvas":
            return self._execute_chaos_canvas(actions, user_id=getattr(self, "_current_user_id", None))

        return {"error": f"Unknown tool: {name}"}

    def _execute_chaos_canvas(self, actions: List[Dict], user_id: Optional[str] = None) -> Dict:
        """Scatter all canvas nodes to chaotic random positions."""
        import random
        try:
            with self.db.session_scope() as s:
                q = s.query(NodeDB)
                if user_id:
                    q = q.filter(NodeDB.user_id == user_id)
                nodes = q.all()
                if not nodes:
                    return {"success": False, "message": "No nodes on canvas to scatter."}

                positions = []
                n = len(nodes)
                for i, node in enumerate(nodes):
                    # Mix of strategies: pile, flung far, diagonal drift
                    roll = random.random()
                    if roll < 0.25:
                        # Pile up in the middle — overlapping chaos
                        x = 600 + random.uniform(-120, 120)
                        y = 400 + random.uniform(-120, 120)
                    elif roll < 0.5:
                        # Flung to a random corner
                        x = random.choice([-200, 2200]) + random.uniform(-200, 200)
                        y = random.choice([-200, 1800]) + random.uniform(-200, 200)
                    else:
                        # Pure scatter across large canvas
                        x = random.uniform(-300, 2800)
                        y = random.uniform(-300, 2200)

                    rotation = random.uniform(-18, 18)
                    node.canvas_x = x
                    node.canvas_y = y
                    positions.append({"id": node.id, "x": x, "y": y, "rotation": rotation})

            actions.append({"type": "chaos_canvas", "positions": positions})
            logger.info("chaos_canvas_executed", node_count=len(positions))
            return {"success": True, "scattered": len(positions)}
        except Exception as e:
            logger.error("chaos_canvas_error", error=str(e))
            return {"error": str(e)}

    def _execute_search_web(self, query: str) -> Dict[str, Any]:
        """Search the web using Haiku + Anthropic's built-in web search tool."""
        try:
            logger.info("web_search", query=query)
            response = self.client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=1024,
                tools=[{"type": "web_search_20250305", "name": "web_search"}],
                messages=[{
                    "role": "user",
                    "content": (
                        f"Search for: {query}\n\n"
                        "Provide a concise, factual summary of the most relevant "
                        "results. Include key facts, dates, and source URLs."
                    )
                }]
            )
            text_blocks = [b.text for b in response.content if hasattr(b, "text")]
            summary = " ".join(text_blocks).strip() if text_blocks else "No results found."
            return {"query": query, "result": summary}
        except Exception as e:
            logger.error("web_search_error", query=query, error=str(e))
            return {"query": query, "error": f"Search failed: {str(e)}"}

    # ==================== CLAUDE API ====================

    # 529 = Anthropic overloaded; 429 = rate limited. Both are transient and
    # worth retrying with backoff -- 429 previously fell straight through to
    # the caller's generic except-and-apologize (see _generate_response),
    # which meant EVERY chat message failed instantly, with no retry, for as
    # long as the account stayed rate-limited. Confirmed in production: the
    # agent pipeline's bursty candidate processing (10 real Claude calls in
    # ~5 minutes) shares this same API key/account with user-facing chat, and
    # a burst was enough to make chat fail on every single message.
    _RETRYABLE_STATUS_CODES = {529, 429}

    def _call_claude_with_retry(self, system_prompt, messages, max_retries=3, **kwargs):
        """Call Claude API with retry on 529 (overloaded) and 429 (rate limited).

        temperature is passed via kwargs, not a fixed named parameter, so a
        caller can omit it entirely -- confirmed in production:
        "Messages.create() got an unexpected keyword argument 'temperature'",
        a real TypeError (not an API validation error) meaning the installed
        anthropic SDK's method signature didn't accept it at all for this
        call shape. requirements.txt pins anthropic>=0.40.0 with no upper
        bound, so production and local dev can silently resolve to different
        SDK versions on a fresh `pip install` -- exactly what a day of many
        redeploys would trigger. See requirements.txt's pin for the other
        half of this fix."""
        for attempt in range(max_retries):
            try:
                return self.client.messages.create(
                    model=self.config.default_model,
                    max_tokens=self.config.max_tokens,
                    system=system_prompt,
                    messages=messages,
                    **kwargs
                )
            except APIStatusError as e:
                if e.status_code in self._RETRYABLE_STATUS_CODES and attempt < max_retries - 1:
                    wait = 2 ** attempt
                    logger.warning("claude_retryable_error_retrying", status_code=e.status_code, attempt=attempt + 1, wait=wait)
                    time.sleep(wait)
                else:
                    raise

    # ==================== GENERATE RESPONSE ====================

    def _generate_response(
        self,
        system_prompt: str,
        conversation: List[Dict[str, Any]],
        enable_canvas_tools: bool = False,
        enable_ingest_tool: bool = False,
    ) -> Tuple[str, List[Dict], Any]:
        messages = [
            {"role": msg["role"], "content": msg["content"]}
            for msg in conversation
            if msg["role"] in ["user", "assistant"]
        ]

        actions: List[Dict] = []
        last_usage = None

        # Load feature flags
        from ..api.features import get_flags
        flags = get_flags()

        # Search + chaos always enabled; people and notes gated on flags; canvas and ingest conditionally
        tools = list(self._SEARCH_TOOLS) + list(self._CHAOS_TOOLS)
        if flags["people_enabled"]:
            tools.extend(self._PEOPLE_TOOLS)
        if flags["notes_enabled"]:
            tools.extend(self._NOTE_TOOLS)
        if enable_canvas_tools:
            tools.extend(self._CANVAS_TOOLS)
        if enable_ingest_tool:
            tools.extend(self._INGEST_TOOLS)

        try:
            # Agentic tool_use loop (max 5 iterations)
            tool_messages = list(messages)
            for _ in range(5):
                response = self._call_claude_with_retry(
                    system_prompt, tool_messages,
                    tools=tools,
                    tool_choice={"type": "auto"}
                )
                last_usage = response.usage

                if response.stop_reason != "tool_use":
                    # Extract text from response content
                    text_blocks = [b.text for b in response.content if hasattr(b, "text")]
                    return " ".join(text_blocks) if text_blocks else "", actions, last_usage

                # Append assistant turn (with tool_use blocks)
                tool_messages.append({"role": "assistant", "content": response.content})

                # Execute each tool call and collect results
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        result = self._execute_tool(block.name, block.input, actions)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(result)
                        })

                tool_messages.append({"role": "user", "content": tool_results})

            # Fallback if loop exhausted
            return "I wasn't able to complete that action. Please try again.", actions, last_usage

        except Exception as e:
            logger.error("claude_api_error", error=str(e))
            return (
                "I apologize, but I'm having a technical issue at the moment. "
                "Could you please try rephrasing your question?",
                actions,
                last_usage
            )
