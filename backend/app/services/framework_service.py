"""Framework synthesis — turns a fully-transcribed interview node into a
"Named Framework": a titled mental model with a handful of numbered
principles, each backed by a verbatim quote from the transcript.

A sibling to graph_service.py's node-enrichment agent, not a method on it —
different output shape, different prompt, and it's the one call site in the
codebase that uses the (previously scaffolded-but-unused) "agent_run" billing
category, mirroring graph_service.py's _call_claude/_parse_json_response
calling convention exactly.
"""

import json
import re
from datetime import datetime
from typing import Any, Dict, Optional

import structlog
from anthropic import Anthropic

from ..db.database import NodeDB
from ..core.entitlements import record_action

logger = structlog.get_logger()


class FrameworkService:
    def __init__(self, client: Anthropic, model: str):
        self.client = client
        self.model = model

    def synthesize_framework(self, node: NodeDB) -> Optional[Dict[str, Any]]:
        """Given a fully-processed node (has .content/.summary/.title), produce
        the Named Framework JSON shape, or None if the LLM judges the
        transcript doesn't support a genuine framework (sufficient_content:
        false) or the call fails outright."""
        prompt = self._build_prompt(node)
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=3000,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text.strip()

            if node.user_id and response.usage:
                record_action(
                    node.user_id, "agent_run", dedupe_key=f"agent_run:{node.id}",
                    input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens,
                )

            result = self._parse_json_response(text)
        except Exception as e:
            logger.error("framework_synthesis_failed", node_id=node.id, error=str(e))
            return None

        if not result.get("sufficient_content", True):
            logger.info("framework_insufficient_content", node_id=node.id)
            return None

        principles = result.get("principles") or []
        if not principles or not result.get("framework_title"):
            logger.warning("framework_malformed_result", node_id=node.id, result=result)
            return None

        return {
            "framework_title": result["framework_title"],
            "principles": principles,
            "persona_name": result.get("persona_name") or "",
            "synthesized_at": datetime.utcnow().isoformat(),
        }

    def _build_prompt(self, node: NodeDB) -> str:
        content_preview = (node.content or "")[:12000]
        # Only a weak hint -- often empty (uploader metadata is frequently null,
        # see ingestion_service.py's yt-dlp metadata path) or, when it falls back
        # to node.title, the whole video title rather than a person's name. The
        # model must identify the actual speaker from the transcript itself
        # (see PERSONA HINT framing + explicit instruction below), not echo this.
        persona_hint = (node.node_meta or {}).get("uploader") or ""

        return f"""You are extracting a "Named Framework" from an interview transcript for a \
personal knowledge base of mental models from notable people.

PERSONA HINT (may be wrong, incomplete, or just a channel/show name -- identify \
the actual interviewee from the transcript itself, not this hint): {persona_hint or "unknown"}
TRANSCRIPT:
{content_preview}

Extract a titled mental model this person uses or describes, expressed as 3-6 \
numbered principles. Each principle needs a short title, a one-paragraph \
explanation, and ONE short supporting quote that appears VERBATIM in the \
transcript above (do not paraphrase as a quote — copy the exact words).

OUT OF SCOPE -- this publishes automatically to a public business/startup \
newsletter with no human review, so do NOT extract a framework (regardless \
of how well-structured the thinking is) if the transcript's primary subject \
is: partisan politics, war or military conflict/geopolitics, or criminal \
activity (even if framed as a "lessons learned" story, e.g. an ex-criminal's \
playbook). Treat these exactly like "not enough content" below.

Return ONLY this JSON object, no other text:
{{
  "framework_title": "<Persona>'s Framework for <Topic>",
  "persona_name": "<the actual interviewee's real name, identified from the transcript>",
  "principles": [
    {{"number": 1, "title": "...", "explanation": "...", "quote": "..."}}
  ],
  "sufficient_content": true
}}

If this transcript does NOT contain enough distinct, structured thinking to \
support a genuine named framework (e.g. it's small talk, promotional, or too \
shallow) OR its primary subject is out of scope per above, instead return \
exactly:
{{"sufficient_content": false}}"""

    @staticmethod
    def _parse_json_response(text: str) -> Dict[str, Any]:
        text = text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\n?", "", text)
            text = re.sub(r"\n?```$", "", text)
        return json.loads(text)
