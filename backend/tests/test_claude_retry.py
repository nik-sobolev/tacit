"""Tests for TacitEngine._call_claude_with_retry's retryable-status-code
handling. Found via a real production incident: the agent pipeline's bursty
candidate processing shares the same Anthropic API key/account as
user-facing chat, and a burst of real Claude calls triggered rate limiting
(429). The retry wrapper only retried on 529 (overloaded) -- a 429 fell
straight through on the first attempt, which meant every chat message
failed instantly (caught by _generate_response's generic except, returning
the canned "I'm having a technical issue" message) for as long as the
account stayed rate-limited, with zero retry/backoff.

TacitEngine is built via object.__new__ to skip __init__ (which would stand
up a real Anthropic client and ChromaDB instance) -- same pattern as
test_engine_deferred_extraction.py. Only the attributes _call_claude_with_retry
actually touches are set: client, config.
"""

from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from anthropic import APIStatusError

from backend.app.core.engine import TacitEngine


def _status_error(status_code: int) -> APIStatusError:
    response = httpx.Response(status_code=status_code, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    return APIStatusError(f"status {status_code}", response=response, body=None)


@pytest.fixture()
def engine(monkeypatch):
    e = object.__new__(TacitEngine)
    e.config = SimpleNamespace(default_model="claude-sonnet-4-6", max_tokens=2000, temperature=0.7)
    e.client = Mock()
    monkeypatch.setattr("backend.app.core.engine.time.sleep", lambda seconds: None)  # no real waiting in tests
    return e


class TestNoTemperatureKwarg:
    def test_does_not_pass_temperature(self, engine):
        """Regression test for a real production incident: an unpinned
        anthropic>=0.40.0 let prod and local dev silently resolve to
        different SDK versions, and one of them raised a raw TypeError --
        "Messages.create() got an unexpected keyword argument 'temperature'"
        -- breaking chat on every single message. Fixed by both no longer
        passing temperature here and pinning the SDK version exactly (see
        requirements.txt); this test guards the code-level half of that fix."""
        engine.client.messages.create.return_value = "success"
        engine._call_claude_with_retry("system", [])
        _, kwargs = engine.client.messages.create.call_args
        assert "temperature" not in kwargs


class TestRetryableStatusCodes:
    def test_retries_on_529_overloaded(self, engine):
        engine.client.messages.create.side_effect = [_status_error(529), "success"]
        result = engine._call_claude_with_retry("system", [])
        assert result == "success"
        assert engine.client.messages.create.call_count == 2

    def test_retries_on_429_rate_limited(self, engine):
        """Regression test for the production incident -- 429 must retry,
        not fall straight through on the first attempt."""
        engine.client.messages.create.side_effect = [_status_error(429), "success"]
        result = engine._call_claude_with_retry("system", [])
        assert result == "success"
        assert engine.client.messages.create.call_count == 2

    def test_exhausts_retries_and_raises(self, engine):
        engine.client.messages.create.side_effect = [_status_error(429)] * 3
        with pytest.raises(APIStatusError):
            engine._call_claude_with_retry("system", [], max_retries=3)
        assert engine.client.messages.create.call_count == 3

    def test_non_retryable_status_code_raises_immediately(self, engine):
        """A 400 (bad request) or 401 (auth) is never transient -- retrying
        just wastes time and delays the user-facing error. Must raise on the
        first attempt, not retry max_retries times first."""
        engine.client.messages.create.side_effect = [_status_error(400), "should never be reached"]
        with pytest.raises(APIStatusError):
            engine._call_claude_with_retry("system", [])
        assert engine.client.messages.create.call_count == 1
