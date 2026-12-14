"""Outbound email — sends a finished framework to Substack's post-by-email
inbound address via Resend.

Substack has no public API for publishing/sending; post-by-email is the only
way in. This is used purely for outbound delivery to that one address, not
for subscriber management. Uses Resend's HTTP API directly (plain httpx POST
-- already a project dependency, no new package needed) rather than an SDK.

Required env vars:
  RESEND_API_KEY        - Resend dashboard
  EMAIL_FROM_ADDRESS    - must be on a Resend-verified sending domain AND
                          registered as the Substack account's associated
                          sending address (an account-settings step on
                          Substack's side, outside this codebase)
  SUBSTACK_INBOUND_EMAIL - secret, treat like RECOVERY_KEY: env-var only,
                          never logged, never committed
"""

import os
import html
from typing import Dict, List, Optional

import httpx
import structlog

logger = structlog.get_logger()

RESEND_API_URL = "https://api.resend.com/emails"


def _configured() -> bool:
    return bool(os.getenv("RESEND_API_KEY") and os.getenv("EMAIL_FROM_ADDRESS") and os.getenv("SUBSTACK_INBOUND_EMAIL"))


def render_framework_email(framework: Dict, public_url: str) -> Dict[str, str]:
    """Renders a framework dict (see framework_service.py's output shape) into
    (subject, html_body, text_body). Subject becomes the Substack post title;
    body becomes the post content."""
    title = framework["framework_title"]
    principles: List[Dict] = framework.get("principles") or []

    html_parts = [f"<h1>{html.escape(title)}</h1>"]
    text_parts = [title, ""]

    for p in principles:
        num = p.get("number", "")
        p_title = p.get("title", "")
        explanation = p.get("explanation", "")
        quote = p.get("quote", "")
        html_parts.append(
            f"<h3>{num}. {html.escape(str(p_title))}</h3>"
            f"<p>{html.escape(str(explanation))}</p>"
            f"<blockquote>{html.escape(str(quote))}</blockquote>"
        )
        text_parts.append(f"{num}. {p_title}")
        text_parts.append(explanation)
        text_parts.append(f'"{quote}"')
        text_parts.append("")

    html_parts.append(f'<p><a href="{html.escape(public_url)}">Read the full transcript on Tacit</a></p>')
    text_parts.append(f"Full transcript: {public_url}")

    return {
        "subject": title,
        "html_body": "".join(html_parts),
        "text_body": "\n".join(text_parts),
    }


def send_substack_post(subject: str, html_body: str, text_body: str) -> bool:
    """POST to Resend's /emails endpoint, addressed to Substack's post-by-email
    inbound address. Returns True on a 2xx response from Resend -- that only
    confirms Resend accepted the send, not that Substack turned it into a
    post; confirm that manually in the Substack dashboard (see rollout plan)."""
    if not _configured():
        logger.error("send_substack_post_not_configured")
        return False

    try:
        resp = httpx.post(
            RESEND_API_URL,
            headers={"Authorization": f"Bearer {os.getenv('RESEND_API_KEY')}"},
            json={
                "from": os.getenv("EMAIL_FROM_ADDRESS"),
                "to": [os.getenv("SUBSTACK_INBOUND_EMAIL")],
                "subject": subject,
                "html": html_body,
                "text": text_body,
            },
            timeout=15,
        )
        resp.raise_for_status()
        logger.info("substack_post_sent", subject=subject)
        return True
    except Exception as e:
        logger.error("send_substack_post_failed", subject=subject, error=str(e))
        return False


def send_test_email(to_address: str, subject: str, html_body: str, text_body: str) -> bool:
    """Same as send_substack_post but to an arbitrary address -- used for the
    isolated deliverability/formatting test (rollout step 7) before anything
    goes to the real Substack inbound address."""
    if not os.getenv("RESEND_API_KEY") or not os.getenv("EMAIL_FROM_ADDRESS"):
        logger.error("send_test_email_not_configured")
        return False
    try:
        resp = httpx.post(
            RESEND_API_URL,
            headers={"Authorization": f"Bearer {os.getenv('RESEND_API_KEY')}"},
            json={
                "from": os.getenv("EMAIL_FROM_ADDRESS"),
                "to": [to_address],
                "subject": subject,
                "html": html_body,
                "text": text_body,
            },
            timeout=15,
        )
        resp.raise_for_status()
        return True
    except Exception as e:
        logger.error("send_test_email_failed", error=str(e))
        return False
