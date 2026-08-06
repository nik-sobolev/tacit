"""Tests for _maybe_unload_idle_whisper_model() -- the core check behind the
_watchdog_unload_idle_whisper_model() background thread.

Production incident 2026-08-06: the Render instance (512MB limit) OOM-
crashed mid-webpage-extraction. Once loaded (the first tweet/TikTok needing
local audio transcription), IngestionService's faster-whisper model stayed
resident forever (~100-150MB), permanently taxing every other request's
memory headroom for a feature most requests never touch -- exactly the kind
of thing that turns "a Playwright browser launch needs some memory" into
"the whole process gets OOM-killed". Fix: unload it after
WHISPER_IDLE_UNLOAD_SECONDS of no use; _transcribe() reloads it on next use
if needed.
"""

from types import SimpleNamespace

from backend.app.main import _maybe_unload_idle_whisper_model, WHISPER_IDLE_UNLOAD_SECONDS


def _service(model=None, last_used=None):
    return SimpleNamespace(_whisper_model=model, _whisper_model_last_used=last_used)


def test_no_model_loaded_is_a_noop():
    service = _service(model=None, last_used=None)
    assert _maybe_unload_idle_whisper_model(service, now=1000.0) is False
    assert service._whisper_model is None


def test_model_loaded_but_never_used_is_left_alone():
    """last_used=None means it was just loaded and hasn't been stamped yet --
    don't unload something that might be actively in its first use."""
    service = _service(model=object(), last_used=None)
    assert _maybe_unload_idle_whisper_model(service, now=1000.0) is False
    assert service._whisper_model is not None


def test_recently_used_model_stays_loaded():
    service = _service(model=object(), last_used=1000.0)
    now = 1000.0 + WHISPER_IDLE_UNLOAD_SECONDS - 1
    assert _maybe_unload_idle_whisper_model(service, now=now) is False
    assert service._whisper_model is not None


def test_idle_past_threshold_gets_unloaded():
    service = _service(model=object(), last_used=1000.0)
    now = 1000.0 + WHISPER_IDLE_UNLOAD_SECONDS + 1
    assert _maybe_unload_idle_whisper_model(service, now=now) is True
    assert service._whisper_model is None


def test_exactly_at_threshold_stays_loaded():
    """Boundary check: > threshold unloads, == threshold does not."""
    service = _service(model=object(), last_used=1000.0)
    now = 1000.0 + WHISPER_IDLE_UNLOAD_SECONDS
    assert _maybe_unload_idle_whisper_model(service, now=now) is False
    assert service._whisper_model is not None
