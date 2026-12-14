"""Feature flags API — control Notes and People sections"""

import os
from fastapi import APIRouter

router = APIRouter()


def get_flags() -> dict:
    """Get feature flags from environment variables."""
    return {
        "notes_enabled": os.getenv("FEATURE_NOTES", "false").lower() == "true",
        "people_enabled": os.getenv("FEATURE_PEOPLE", "false").lower() == "true",
        "usage_v2_enabled": os.getenv("FEATURE_USAGE_V2", "true").lower() == "true",
        # Paid plans, paused — see api/billing.py's checkout/portal endpoints. Off
        # by default until the token-usage-driven auto-billing agent replaces it.
        "billing_enabled": os.getenv("FEATURE_BILLING", "false").lower() == "true",
        # Automated influencer-framework agent (discover -> transcribe -> synthesize
        # -> publish -> approve -> newsletter). Off by default — see
        # services/agent_pipeline_service.py and main.py's startup_event(). Flip on
        # only after manually verifying the pipeline end-to-end (see plan doc).
        "agent_pipeline_enabled": os.getenv("FEATURE_AGENT_PIPELINE", "false").lower() == "true",
    }


@router.get("/features")
async def get_feature_flags():
    """Get current feature flag status (public endpoint)."""
    return get_flags()
