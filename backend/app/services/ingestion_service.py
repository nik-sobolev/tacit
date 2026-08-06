"""Content ingestion service — YouTube, TikTok, Instagram, web pages"""

import os
import re
import uuid
import tempfile
import threading
import structlog
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any, Optional
from datetime import datetime
from urllib.parse import urlparse, parse_qs

import httpx
import time

from ..db.database import get_database, NodeDB

logger = structlog.get_logger()

# Caps concurrent Playwright browser launches across all in-flight requests —
# POST /api/ingest dispatches through a thread pool (loop.run_in_executor), so
# without this, simultaneous saves that hit the browser fallback (tweets,
# X Articles) could each launch their own Chromium instance at once, compounding
# the memory pressure that's the whole reason that fallback stays gated off by
# default. One process-wide semaphore, not per-instance, since IngestionService
# itself isn't a singleton but the underlying resource risk (host memory) is.
_PLAYWRIGHT_LAUNCH_SEMAPHORE = threading.Semaphore(1)

# Separate from Python's default asyncio executor (used for everything else --
# quick ingests, chat's process_node LLM calls, migrate, quickadd). Deferred
# extraction (tweet/webpage/tiktok/instagram) can invoke Playwright, which
# takes up to ~35-40s per attempt even before _PLAYWRIGHT_LAUNCH_SEMAPHORE
# (still capped at 1 concurrent browser above) makes it queue further. Without
# its own pool, a handful of slow tweet renders could occupy every thread in
# the shared default pool, delaying unrelated fast background work (other
# ingests, chat replies) that has nothing to do with Playwright. max_workers=4
# gives headroom for a few extractions' non-Playwright work (GraphQL/oEmbed
# calls) to run concurrently while the browser semaphore still serializes the
# one part that's actually memory-expensive.
DEFERRED_EXTRACTION_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="deferred-extract")


def detect_url_type(url: str) -> str:
    """Detect the type of content at a URL."""
    url_lower = url.lower()
    parsed = urlparse(url)
    host = parsed.netloc.lower().replace("www.", "")

    if host in ("youtube.com", "youtu.be") or "youtube.com" in host:
        return "youtube"
    if host in ("tiktok.com", "vm.tiktok.com", "vt.tiktok.com") or "tiktok.com" in host:
        return "tiktok"
    if host in ("instagram.com",) or "instagram.com" in host:
        return "instagram"
    if host in ("x.com", "twitter.com", "t.co"):
        return "tweet"
    if host in ("open.spotify.com", "spotify.com") or "spotify.com" in host:
        return "podcast"
    return "webpage"


def normalize_url(url: str) -> str:
    """Canonical form for duplicate comparison -- mirrors frontend/static/app.js's
    normalizeUrl() exactly (youtu.be/watch?v= variants collapse to the same
    canonical youtube.com/watch?v= form, trailing slash stripped, lowercased).
    Kept in sync deliberately: server-side dedup (ingest.py, engine.py's chat
    ingest_url tool) used to do plain exact-string matching, which let the
    same video slip past as a "new" node if pasted in a different URL shape
    than the one already on the canvas."""
    try:
        parsed = urlparse(url)
        host = parsed.netloc.lower()
        if "youtube.com" in host:
            qs = parse_qs(parsed.query)
            if "v" in qs:
                return f"https://www.youtube.com/watch?v={qs['v'][0]}"
        if "youtu.be" in host:
            vid = parsed.path.lstrip("/").split("/")[0]
            return f"https://www.youtube.com/watch?v={vid}"
        return (parsed.scheme + "://" + parsed.netloc + parsed.path).lower().rstrip("/")
    except Exception:
        return url.lower().rstrip("/")


# Content types whose extraction is deferred to a background step after
# ingest_url() returns a placeholder node — see ingest_url()'s docstring on
# "tweet" below for why. webpage/tiktok/instagram all can hit the Playwright
# browser-render path (BROWSER_REQUIRED_DOMAINS, or webpage's trafilatura-empty
# fallback) or, for tiktok/instagram, a multi-step yt-dlp+whisper transcription
# chain — either can run past a synchronous request's timeout budget.
DEFERRED_EXTRACTION_TYPES = {"tweet", "webpage", "tiktok", "instagram"}

# Minimum length for a page/article scrape to count as "real content" rather
# than a boilerplate fragment. Confirmed live: a prior 20-char bar let short
# X error/"unavailable" copy sail through as a "successful" extraction — the
# LLM then dutifully summarized that emptiness as if it were the actual
# tweet/article, producing a node that looked done but said nothing (we don't
# have the exact raw string X returned, only the LLM's output describing it).
# 150 chars is short even for a single real tweet or article intro paragraph,
# but long enough that generic "not found"/"unavailable"/login-wall
# boilerplate can't accidentally clear it.
MIN_REAL_CONTENT_CHARS = 150


def is_real_content(text: Optional[str]) -> bool:
    """True if text is substantial enough to be genuine scraped content, not
    a short error/boilerplate fragment. Use this instead of an inline
    len(text.strip()) check anywhere a result is about to be accepted as a
    successful extraction."""
    return bool(text) and len(text.strip()) >= MIN_REAL_CONTENT_CHARS


class IngestionService:
    """Handles URL ingestion: extraction, transcription, and node creation."""

    def __init__(self):
        self.db = get_database()
        self._whisper_model = None  # lazy-load
        # Once loaded, faster-whisper's "base" model sits resident at ~100-150MB
        # for the rest of the process's life -- confirmed 2026-08-06 as a real
        # contributor to a production OOM (512MB instance limit): baseline
        # memory already sat at ~60-65% idle before any Playwright browser
        # launch even ran, leaving too little headroom. _watchdog_unload_idle_
        # whisper_model() in main.py frees it after WHISPER_IDLE_UNLOAD_SECONDS
        # of no use, trading a one-time reload (a few seconds) on the next
        # transcription for not permanently taxing every other request's
        # memory budget in between.
        self._whisper_model_last_used = None

    def ingest_url(self, url: str, canvas_x: float = 100.0, canvas_y: float = 100.0, user_id: str = None) -> NodeDB:
        """Main entry point: detect type, extract content, create NodeDB record."""
        content_type = detect_url_type(url)
        logger.info("ingesting_url", url=url, type=content_type)

        if content_type in DEFERRED_EXTRACTION_TYPES:
            # These extraction paths can run past a synchronous request's timeout
            # budget: tweet/Article chains multiple slow network round trips
            # (anonymous GraphQL, cookie-authenticated GraphQL, oEmbed, a
            # Playwright browser render for Articles) against a host that's
            # actively hostile to scraping; webpage can fall back to a Playwright
            # render when trafilatura finds nothing (common on JS-heavy "simple"
            # marketing pages); tiktok/instagram run a multi-step yt-dlp+whisper
            # transcription chain. All of these also contend for the single
            # process-wide Playwright launch slot (_PLAYWRIGHT_LAUNCH_SEMAPHORE),
            # so a slow one can queue up others behind it. POST /api/ingest awaits
            # this whole call before responding — running any of these here made
            # the "Add to Canvas" button hang for as long as that chain took, long
            # enough that Render/Cloudflare's edge would sometimes return a 502
            # while the origin was still working. Return a fast placeholder
            # instead; the real extraction runs in extract_deferred(), called
            # from ingest.py's background processing step alongside
            # process_node().
            node_id = str(uuid.uuid4())
            node = NodeDB(
                id=node_id,
                user_id=user_id,
                type=content_type,
                title=url[:200],
                content="",
                url=url,
                thumbnail_url=None,
                canvas_x=canvas_x,
                canvas_y=canvas_y,
                status="processing",
                tags=[],
                node_meta={},
                created_at=datetime.utcnow(),
            )
            with self.db.session_scope() as session:
                session.add(node)
                session.flush()
                session.refresh(node)
                session.expunge(node)
                logger.info("node_created_deferred", node_id=node_id, type=content_type)
            return node

        try:
            if content_type == "youtube":
                data = self._extract_youtube(url)
            elif content_type in ("tiktok", "instagram"):
                data = self._extract_social_video(url)
            elif content_type == "tweet":
                data = self._extract_tweet(url)
            elif content_type == "podcast":
                data = self._extract_spotify(url)
            else:
                data = self._extract_webpage(url)
        except Exception as e:
            logger.error("ingestion_extraction_error", url=url, error=str(e))
            data = {
                "title": url,
                "content": "",
                "thumbnail_url": None,
                "metadata": {"error": str(e), "extraction_failed": True},
            }

        extraction_failed = data.get("metadata", {}).get("extraction_failed", False)
        node_id = str(uuid.uuid4())
        node = NodeDB(
            id=node_id,
            user_id=user_id,
            type=content_type,
            title=data.get("title") or url[:200],
            content=data.get("content", ""),
            url=url,
            thumbnail_url=data.get("thumbnail_url"),
            canvas_x=canvas_x,
            canvas_y=canvas_y,
            status="error" if extraction_failed else "processing",
            error_message=data.get("metadata", {}).get("error") if extraction_failed else None,
            tags=[],
            node_meta=data.get("metadata", {}),
            created_at=datetime.utcnow(),
        )

        with self.db.session_scope() as session:
            session.add(node)
            session.flush()
            session.refresh(node)
            # Detach from session so caller can use the object after session closes
            session.expunge(node)
            logger.info("node_created", node_id=node_id, type=content_type)

        return node

    def extract_deferred(self, node_id: str, url: str, content_type: str) -> bool:
        """Run the actual extraction for a node created via the fast-placeholder
        path in ingest_url() (see DEFERRED_EXTRACTION_TYPES), updating it in
        place.

        Returns True if extraction produced content (node left in "processing"
        so process_node() can run next), False if it failed (node marked
        "error" here, so the caller should skip process_node()).
        """
        try:
            if content_type == "tweet":
                data = self._extract_tweet(url)
            elif content_type in ("tiktok", "instagram"):
                data = self._extract_social_video(url)
            else:
                data = self._extract_webpage(url)
            extraction_failed = data.get("metadata", {}).get("extraction_failed", False)
        except Exception as e:
            logger.error("ingestion_extraction_error", url=url, error=str(e))
            data = {"title": url, "content": "", "thumbnail_url": None, "metadata": {"error": str(e), "extraction_failed": True}}
            extraction_failed = True

        with self.db.session_scope() as session:
            node = session.query(NodeDB).filter_by(id=node_id).first()
            if not node:
                logger.error("extract_deferred_node_missing", node_id=node_id)
                return False
            node.title = data.get("title") or url[:200]
            node.content = data.get("content", "")
            node.thumbnail_url = data.get("thumbnail_url")
            node.node_meta = data.get("metadata", {})
            if extraction_failed:
                node.status = "error"
                node.error_message = data.get("metadata", {}).get("error")
            session.flush()

        logger.info("extraction_deferred_done", node_id=node_id, type=content_type, failed=extraction_failed)
        return not extraction_failed

    # ==================== YOUTUBE ====================

    def _extract_youtube(self, url: str) -> Dict[str, Any]:
        """Extract YouTube video transcript and metadata."""
        video_id = self._parse_youtube_id(url)
        if not video_id:
            raise ValueError(f"Could not parse YouTube video ID from: {url}")

        def _retry(func, *args, **kwargs):
            """Retry a function call up to N times on exception, where N is from YT_DLP_RETRIES env var."""
            max_attempts = self._get_yt_dlp_retries()
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt == max_attempts:
                        raise
                    logger.warning(
                        f"Attempt {attempt} failed for {getattr(func, '__name__', str(func))}, retrying...",
                        error=str(e),
                        video_id=video_id,
                    )
                    time.sleep(0.5 * attempt)  # backoff

        # Get transcript via youtube-transcript-api (preserves timestamps)
        transcript_text = ""
        transcript_segments = []
        try:
            def _fetch_transcript():
                # 1.x instance API, routed through the residential proxy when set
                # (YouTube blocks datacenter/cloud IPs — Render/AWS/GCP/Azure).
                api = self._transcript_api()
                try:
                    raw = api.fetch(video_id, languages=["en", "en-US", "en-GB"])
                except Exception:
                    raw = api.fetch(video_id)
                return raw

            raw = _retry(_fetch_transcript)
            entries = [{"text": s.text, "start": s.start} for s in raw]
            transcript_text = " ".join(e["text"] for e in entries)
            transcript_segments = [{"start": round(e["start"], 1), "text": e["text"]} for e in entries]
            logger.info("youtube_transcript_api_ok", video_id=video_id, segments=len(entries))
        except Exception as e:
            logger.warning("youtube_transcript_api_failed", video_id=video_id, error=str(e))

        # Fallback: yt-dlp subtitle extraction
        if not transcript_text:
            try:
                transcript_text = _retry(self._get_yt_dlp_subtitles, url) or ""
                if transcript_text:
                    logger.info("yt_dlp_subtitles_ok", video_id=video_id)
            except Exception as e:
                logger.warning("yt_dlp_subtitles_failed", video_id=video_id, error=str(e))

        # Final fallback: download audio and transcribe via cloud Whisper API
        if not transcript_text:
            try:
                transcript_text, transcript_segments = _retry(self._download_and_transcribe_audio, url)
                if transcript_text:
                    logger.info("youtube_audio_transcription_ok", video_id=video_id)
                else:
                    logger.warning("youtube_audio_transcription_empty", video_id=video_id)
            except Exception as e:
                logger.error("youtube_audio_transcription_failed", video_id=video_id, error=str(e))
                # If we still have no transcript, we will raise later

        # Get metadata via yt-dlp (no download)
        try:
            metadata = _retry(self._get_video_metadata, url)
        except Exception as e:
            logger.error("youtube_metadata_failed", video_id=video_id, error=str(e))
            metadata = {}

        title = metadata.get("title", f"YouTube Video {video_id}")
        thumbnail_url = metadata.get("thumbnail") or f"https://img.youtube.com/vi/{video_id}/mqdefault.jpg"

        result_meta = {
            "video_id": video_id,
            "duration": metadata.get("duration"),
            "uploader": metadata.get("uploader"),
            "upload_date": metadata.get("upload_date"),
            "view_count": metadata.get("view_count"),
            "description": (metadata.get("description") or "")[:500],
        }
        if transcript_segments:
            result_meta["transcript_segments"] = transcript_segments

        # Ensure we have some transcript; if not, raise an error so the caller marks the node as error
        if not transcript_text:
            raise ValueError(f"No transcript could be extracted for YouTube video {video_id}")

        return {
            "title": title,
            "content": transcript_text,
            "thumbnail_url": thumbnail_url,
            "metadata": result_meta,
        }

    def _parse_youtube_id(self, url: str) -> Optional[str]:
        """Extract YouTube video ID from various URL formats."""
        patterns = [
            r"(?:v=|youtu\.be/)([a-zA-Z0-9_-]{11})",
            r"(?:embed/)([a-zA-Z0-9_-]{11})",
            r"(?:shorts/)([a-zA-Z0-9_-]{11})",
        ]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return None

    def _get_yt_dlp_subtitles(self, url: str) -> str:
        """Try to get subtitles via yt-dlp (auto-generated captions)."""
        def _download_and_parse():
            import yt_dlp
            with tempfile.TemporaryDirectory() as tmpdir:
                ydl_opts = {
                    "skip_download": True,
                    "writeautomaticsub": True,
                    "writesubtitles": True,
                    "subtitleslangs": ["en"],
                    "subtitlesformat": "vtt",
                    "outtmpl": os.path.join(tmpdir, "%(id)s"),
                    "quiet": True,
                    "no_warnings": True,
                    **self._yt_dlp_cookies_opts(),
                    **self._yt_dlp_proxy_opts(),
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([url])

                # Find and parse VTT file
                for fname in os.listdir(tmpdir):
                    if fname.endswith(".vtt"):
                        vtt_path = os.path.join(tmpdir, fname)
                        return self._parse_vtt(vtt_path)
            return ""

        max_attempts = self._get_yt_dlp_retries()
        for attempt in range(1, max_attempts + 1):
            try:
                result = _download_and_parse()
                if result:
                    return result
                # If result is empty string, treat as failure and retry? Maybe not, because empty might mean no subtitles.
                # We'll break if we got empty string (no subtitles) because retrying won't help.
                if result == "":
                    break
            except Exception as e:
                if attempt == max_attempts:
                    logger.warning("yt_dlp_subtitles_failed after retries", url=url, error=str(e))
                    return ""
                wait = 0.5 * attempt
                logger.warning(
                    f"Attempt {attempt} failed for yt-dlp subtitles, retrying in {wait}s",
                    url=url,
                    error=str(e),
                )
                time.sleep(wait)
        return ""

    def _parse_vtt(self, vtt_path: str) -> str:
        """Parse VTT subtitle file to plain text."""
        lines = []
        with open(vtt_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("WEBVTT") or "-->" in line or re.match(r"^\d+$", line):
                    continue
                # Strip HTML tags
                line = re.sub(r"<[^>]+>", "", line)
                if line:
                    lines.append(line)
        return " ".join(lines)

    # ==================== SOCIAL VIDEO (TikTok, Instagram) ====================

    def _extract_social_video(self, url: str) -> Dict[str, Any]:
        """Download video via yt-dlp + whisper, fall back to oEmbed if yt-dlp fails."""
        metadata = self._get_video_metadata(url)
        title = metadata.get("title", "")
        thumbnail_url = metadata.get("thumbnail")

        # Attempt 1: yt-dlp audio download + transcription (local then cloud)
        def _download_audio_with_retry():
            max_attempts = 3
            for attempt in range(1, max_attempts + 1):
                try:
                    import yt_dlp
                    with tempfile.TemporaryDirectory() as tmpdir:
                        audio_path = os.path.join(tmpdir, "audio.mp3")
                        ydl_opts = {
                            "format": "bestaudio[ext=m4a]/bestaudio/best",
                            "outtmpl": audio_path,
                            "postprocessors": [{
                                "key": "FFmpegExtractAudio",
                                "preferredcodec": "mp3",
                                "preferredquality": "128",
                            }],
                            "postprocessor_args": {"FFmpegExtractAudio": ["-ac", "1"]},
                            "quiet": True,
                            "no_warnings": True,
                            "http_headers": {
                                "User-Agent": "com.zhiliaoapp.musically/2022600050 (Linux; U; Android 7.1.2; es_ES; SM-G988N; Build/NRD90M;tt-ok/3.12.13.1)"
                            },
                            "extractor_args": {"tiktok": {"app_name": "musically", "app_version": "2022600050"}},
                            **self._yt_dlp_cookies_opts(),
                            **self._tiktok_cookies_opts(),
                            **self._yt_dlp_proxy_opts(),
                        }
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([url])

                        actual_path = audio_path
                        for fname in os.listdir(tmpdir):
                            if fname.startswith("audio"):
                                actual_path = os.path.join(tmpdir, fname)
                                break

                        if os.path.exists(actual_path):
                            fsize = os.path.getsize(actual_path)
                            logger.info("tiktok_audio_download_ok", url=url, path=actual_path, size_mb=round(fsize/1024/1024, 2))
                            return actual_path
                        else:
                            logger.warning("tiktok_audio_file_not_found", url=url, tmpdir_contents=os.listdir(tmpdir))
                            raise FileNotFoundError("Audio file not found after download")
                except Exception as e:
                    if attempt == max_attempts:
                        raise
                    wait = 0.5 * attempt
                    logger.warning(
                        f"TikTok audio download attempt {attempt} failed, retrying in {wait}s",
                        url=url,
                        error=str(e),
                    )
                    time.sleep(wait)
            raise RuntimeError("Unexpected error in retry loop")

        transcript_text = ""
        transcript_segments = []
        try:
            audio_path = _download_audio_with_retry()
            # Try local transcription first (faster-whisper)
            try:
                transcript_text, transcript_segments = self._transcribe(audio_path)
                if transcript_text and len(transcript_text.strip()) >= 10:
                    logger.info("tiktok_local_transcription_ok", url=url, length=len(transcript_text))
                else:
                    raise ValueError("Local transcription empty or too short")
            except Exception as e:
                logger.warning("tiktok_local_transcription_failed", url=url, error=str(e))
                # Fallback to cloud transcription
                transcript_text, transcript_segments = self._transcribe_cloud(audio_path)
                if not transcript_text or len(transcript_text.strip()) < 10:
                    raise ValueError("Cloud transcription empty or too short")
                logger.info("tiktok_cloud_transcription_ok", url=url, length=len(transcript_text))
        except Exception as e:
            logger.error("tiktok_transcription_failed", url=url, error=str(e))
            # TikTok's yt-dlp audio path is bot-blocked often enough (see
            # ROADMAP.md's AssemblyAI item — the durable fix) that failing this
            # hard, with zero content, on every block is worse than a degraded
            # result. Fall back to the public oEmbed endpoint (title/author/
            # thumbnail, no transcript) so the node lands as a partial success
            # instead of a blank error card. oEmbed only covers tiktok.com (not
            # Instagram, which also runs through this function) and is itself
            # best-effort — if it also fails, still raise the original error.
            if "tiktok.com" in url.lower():
                try:
                    fallback = self._extract_tiktok_oembed(url)
                    fallback["metadata"] = {
                        **fallback.get("metadata", {}),
                        "transcript_unavailable": True,
                        "transcription_error": str(e)[:300],
                    }
                    logger.warning("tiktok_oembed_degrade_used", url=url, error=str(e))
                    return fallback
                except Exception as oembed_err:
                    logger.warning("tiktok_oembed_fallback_failed", url=url, error=str(oembed_err))
            # Re-raise to ensure node is marked as error and can be retried
            raise

        if transcript_text and len(transcript_text.strip()) >= 10:
            meta = {
                "duration": metadata.get("duration"),
                "uploader": metadata.get("uploader"),
                "upload_date": metadata.get("upload_date"),
                "description": (metadata.get("description") or "")[:500],
            }
            if transcript_segments:
                meta["transcript_segments"] = transcript_segments
            return {
                "title": title or url,
                "content": transcript_text,
                "thumbnail_url": thumbnail_url,
                "metadata": meta,
            }
        else:
            # This should not happen due to the checks above, but just in case
            logger.warning("tiktok_transcription_insufficient", url=url)
            raise ValueError("Transcript insufficient after all attempts")

    def _extract_tiktok_oembed(self, url: str) -> Dict[str, Any]:
        """Fetch TikTok title + author + thumbnail via the public oEmbed endpoint."""
        oembed_url = f"https://www.tiktok.com/oembed?url={url}"
        with httpx.Client(timeout=10, follow_redirects=True) as client:
            resp = client.get(oembed_url, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
            data = resp.json()

        author = data.get("author_name", "")
        title = data.get("title") or (f"TikTok by {author}" if author else url)
        thumbnail_url = data.get("thumbnail_url")

        # oEmbed gives no transcript — use title + author as searchable content
        content = f"{title}\n\nBy {author}" if author else title

        return {
            "title": title[:400],
            "content": content,
            "thumbnail_url": thumbnail_url,
            "metadata": {
                "author": author,
                "provider": "tiktok_oembed",
            },
        }

    def _transcribe_cloud(self, audio_path: str):
        """Transcribe via Groq Whisper API (free) or OpenAI Whisper API. Returns (text, segments_list)."""
        import os
        groq_key = os.getenv("GROQ_API_KEY", "")
        openai_key = os.getenv("OPENAI_API_KEY", "")
        if not groq_key and not openai_key:
            logger.warning("no_cloud_transcription_key_set")
            return "", []
        try:
            with open(audio_path, "rb") as f:
                audio_bytes = f.read()
            if groq_key:
                api_url = "https://api.groq.com/openai/v1/audio/transcriptions"
                api_key = groq_key
                model = "whisper-large-v3-turbo"
            else:
                api_url = "https://api.openai.com/v1/audio/transcriptions"
                api_key = openai_key
                model = "whisper-1"
            resp = httpx.post(
                api_url,
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": ("audio.mp3", audio_bytes, "audio/mpeg")},
                data={"model": model, "response_format": "verbose_json"},
                timeout=300.0,
            )
            resp.raise_for_status()
            result = resp.json()
            text = result.get("text", "").strip()
            segs = [
                {"start": round(s["start"], 1), "text": s["text"].strip()}
                for s in result.get("segments", [])
            ]
            logger.info("cloud_transcription_ok", chars=len(text), segments=len(segs))
            return text, segs
        except Exception as e:
            logger.error("cloud_transcription_error", error=str(e))
            return "", []

    def _webshare_creds(self):
        """Webshare residential proxy credentials, if configured."""
        return (
            os.getenv("WEBSHARE_PROXY_USERNAME", "").strip(),
            os.getenv("WEBSHARE_PROXY_PASSWORD", "").strip(),
        )

    def _proxy_url(self) -> str:
        """Effective residential proxy URL for yt-dlp.

        YouTube blocks datacenter/cloud IPs (Render/AWS/GCP/Azure); a residential
        proxy makes traffic look like a home connection. Prefers Webshare creds
        (auto-builds the rotating-residential endpoint so the URL can't be
        mis-formatted), else falls back to a raw YOUTUBE_PROXY_URL.
        """
        user, pw = self._webshare_creds()
        if user and pw:
            # '-rotate' suffix = new residential IP per request
            return f"http://{user}-rotate:{pw}@p.webshare.io:80"
        return os.getenv("YOUTUBE_PROXY_URL", "").strip()

    def _yt_dlp_proxy_opts(self) -> dict:
        """Return yt-dlp proxy option when a residential proxy is configured."""
        url = self._proxy_url()
        return {"proxy": url} if url else {}

    def _transcript_api(self):
        """Build a YouTubeTranscriptApi routed through the residential proxy if set."""
        from youtube_transcript_api import YouTubeTranscriptApi
        user, pw = self._webshare_creds()
        if user and pw:
            from youtube_transcript_api.proxies import WebshareProxyConfig
            return YouTubeTranscriptApi(
                proxy_config=WebshareProxyConfig(proxy_username=user, proxy_password=pw)
            )
        url = os.getenv("YOUTUBE_PROXY_URL", "").strip()
        if url:
            from youtube_transcript_api.proxies import GenericProxyConfig
            return YouTubeTranscriptApi(
                proxy_config=GenericProxyConfig(http_url=url, https_url=url)
            )
        return YouTubeTranscriptApi()

    def _yt_dlp_cookies_opts(self) -> dict:
        """Return cookiefile option if YOUTUBE_COOKIES env var is set (Netscape format)."""
        import base64
        cookies_b64 = os.getenv("YOUTUBE_COOKIES_B64", "")
        if not cookies_b64:
            return {}
        try:
            cookie_path = os.path.join(tempfile.gettempdir(), "yt_cookies.txt")
            with open(cookie_path, "wb") as f:
                f.write(base64.b64decode(cookies_b64))
            return {"cookiefile": cookie_path}
        except Exception as e:
            logger.warning("yt_dlp_cookie_load_failed", error=str(e))
            return {}

    def _tiktok_cookies_opts(self) -> dict:
        """Return cookiefile option if TIKTOK_COOKIES env var is set (Netscape format)."""
        import base64
        cookies_b64 = os.getenv("TIKTOK_COOKIES_B64", "")
        if not cookies_b64:
            return {}
        try:
            cookie_path = os.path.join(tempfile.gettempdir(), "tiktok_cookies.txt")
            with open(cookie_path, "wb") as f:
                f.write(base64.b64decode(cookies_b64))
            return {"cookiefile": cookie_path}
        except Exception as e:
            logger.warning("tiktok_cookie_load_failed", error=str(e))
            return {}

    # Env var names checked by _x_cookie_accounts(), in try-order. X_COOKIES_B64
    # is the original single-account name (unchanged, still the primary/first
    # account); _2.._5 are optional additional dedicated accounts for fallback
    # when the primary gets logged out remotely (see docs/x-cookies-setup.md).
    X_COOKIE_ENV_NAMES = ["X_COOKIES_B64"] + [f"X_COOKIES_B64_{i}" for i in range(2, 6)]

    def _x_cookie_accounts(self) -> list:
        """Return a cookiefile opts dict for every configured X account, in
        order. Each account gets its own tempfile so concurrent extractions
        (or one extraction trying account 2 after account 1's login wall)
        never read/write the same path.

        A single logged-out session used to hard-fail every X Article until
        someone noticed and re-exported cookies by hand. This lets
        _extract_x_article() fall through to the next configured account
        instead of failing on the first one that's gone stale."""
        import base64
        accounts = []
        for i, env_name in enumerate(self.X_COOKIE_ENV_NAMES):
            cookies_b64 = os.getenv(env_name, "")
            if not cookies_b64:
                continue
            try:
                cookie_path = os.path.join(tempfile.gettempdir(), f"x_cookies_{i}.txt")
                with open(cookie_path, "wb") as f:
                    f.write(base64.b64decode(cookies_b64))
                accounts.append({"cookiefile": cookie_path, "env_name": env_name})
            except Exception as e:
                logger.warning("x_cookie_load_failed", env_name=env_name, error=str(e))
        return accounts

    def _x_cookies_opts(self) -> dict:
        """Return cookiefile option for the primary (first configured) X
        account. Callers that only ever use one account (yt-dlp paths) keep
        working unchanged; _extract_x_article() uses _x_cookie_accounts()
        directly to try all of them."""
        accounts = self._x_cookie_accounts()
        if not accounts:
            return {}
        return {"cookiefile": accounts[0]["cookiefile"]}

    def _x_cookie_health(self, cookies_opts: dict = None) -> str:
        """Diagnose one account's cookiefile usability, not just whether it's
        set. Session cookies expire — without this, a future stale-cookie
        failure would look identical to "never configured" and require
        re-deriving the whole diagnosis from scratch (see
        docs/x-cookies-setup.md for why this matters). Best-effort, never
        raises; not_configured/missing_auth_cookie aren't the same failure
        and get different guidance downstream.

        cookies_opts defaults to the primary account for backward
        compatibility; pass a specific account's opts (from
        _x_cookie_accounts()) to check that one instead.

        The local checks above (file present, has an auth cookie, not past
        its recorded expiry) can't catch a session X revoked server-side —
        confirmed live 2026-08-06: this reported "ok" for both configured
        accounts while every real tweet extraction failed with "Could not
        authenticate you" from X's GraphQL API. A revoked session's cookie
        file looks identical to a valid one; only asking X actually proves
        it. So once the cheap local checks pass, this makes one live request
        with those cookies before calling it "ok".

        Returns one of: "not_configured", "missing_auth_cookie", "expired", "revoked", "ok".
        """
        cookies_opts = cookies_opts if cookies_opts is not None else self._x_cookies_opts()
        if not cookies_opts.get("cookiefile"):
            return "not_configured"

        cookies = self._netscape_cookiefile_to_playwright(cookies_opts["cookiefile"])
        auth_cookie = next((c for c in cookies if c["name"] == "auth_token"), None)
        if not auth_cookie:
            # Exported while logged out, wrong domain, or a corrupted/malformed
            # export — X_COOKIES_B64 is set, but there's no usable session in it.
            return "missing_auth_cookie"

        if auth_cookie["expires"] > 0 and auth_cookie["expires"] < time.time():
            return "expired"

        if self._x_cookie_session_rejected(cookies_opts):
            return "revoked"

        return "ok"

    def _x_cookie_session_rejected(self, cookies_opts: dict) -> bool:
        """True if X's GraphQL API actively rejects this cookie file right now.

        Queries X_HEALTH_CHECK_TWEET_ID (a permanent, real, never-deleted
        tweet) with the cookies attached. If X responds "Could not
        authenticate you" for content that definitely exists, the session
        itself is the problem — not the content, not a transient blip. Any
        OTHER failure (network error, rate limit, X being down) is NOT
        treated as revoked, since misreporting a transient issue as a dead
        session would send someone re-exporting cookies that were never the
        problem. Bounded by a short socket timeout so a hung request can't
        stall a health check that's supposed to be a quick diagnostic."""
        try:
            import yt_dlp
            from yt_dlp.extractor.twitter import TwitterIE

            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "socket_timeout": 10,
                **self._yt_dlp_cookies_opts(),
                **cookies_opts,
                **self._yt_dlp_proxy_opts(),
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ie = TwitterIE()
                ie.set_downloader(ydl)
                ie._extract_status(self.X_HEALTH_CHECK_TWEET_ID)
            return False
        except Exception as e:
            return "could not authenticate you" in str(e).lower()

    def _x_cookie_health_all(self) -> dict:
        """Per-account health for every configured X account, e.g.
        {"X_COOKIES_B64": "ok", "X_COOKIES_B64_2": "expired"}. Empty dict if
        none are configured. Used by /api/debug/tweet and the X_LOGIN_REQUIRED
        guidance message so a multi-account setup says *which* accounts are
        down instead of one opaque status."""
        return {
            account["env_name"]: self._x_cookie_health(account)
            for account in self._x_cookie_accounts()
        }

    def _get_yt_dlp_retries(self) -> int:
        """Get number of retry attempts for yt-dlp operations from environment variable."""
        try:
            return int(os.getenv("YT_DLP_RETRIES", "3"))
        except ValueError:
            logger.warning("invalid_yt_dlp_retries_env, using default of 3", env_var=os.getenv("YT_DLP_RETRIES"))
            return 3

    def _download_and_transcribe_audio(self, url: str):
        """Download audio at low bitrate and transcribe via cloud API. Returns (text, segments_list)."""
        def _download_with_retry():
            max_attempts = self._get_yt_dlp_retries()
            for attempt in range(1, max_attempts + 1):
                try:
                    import yt_dlp
                    with tempfile.TemporaryDirectory() as tmpdir:
                        audio_path = os.path.join(tmpdir, "audio.mp3")
                        ydl_opts = {
                            "format": "worstaudio/worst",
                            "outtmpl": audio_path,
                            "postprocessors": [{
                                "key": "FFmpegExtractAudio",
                                "preferredcodec": "mp3",
                                "preferredquality": "32",
                            }],
                            "postprocessor_args": {"FFmpegExtractAudio": ["-ac", "1"]},
                            "quiet": True,
                            "no_warnings": True,
                            **self._yt_dlp_cookies_opts(),
                            **self._yt_dlp_proxy_opts(),
                        }
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([url])

                        actual_path = audio_path
                        for fname in os.listdir(tmpdir):
                            if fname.startswith("audio"):
                                actual_path = os.path.join(tmpdir, fname)
                                break

                        if os.path.exists(actual_path):
                            fsize = os.path.getsize(actual_path)
                            logger.info("audio_download_ok", url=url, path=actual_path, size_mb=round(fsize/1024/1024, 2))
                            return actual_path
                        else:
                            logger.warning("audio_file_not_found", url=url, tmpdir_contents=os.listdir(tmpdir))
                            raise FileNotFoundError("Audio file not found after download")
                except Exception as e:
                    if attempt == max_attempts:
                        raise
                    logger.warning(
                        f"Audio download attempt {attempt} failed, retrying...",
                        error=str(e),
                        url=url,
                    )
                    time.sleep(0.5 * attempt)
            # Should not reach here
            raise RuntimeError("Unexpected error in retry loop")

        try:
            audio_path = _download_with_retry()
            # Now transcribe via cloud API
            return self._transcribe_cloud(audio_path)
        except Exception as e:
            logger.error("download_and_transcribe_audio_failed", url=url, error=str(e))
            return "", []

    def _transcribe(self, audio_path: str):
        """Transcribe audio using faster-whisper. Returns (text, segments_list). Disabled via DISABLE_WHISPER=true."""
        import os
        if os.getenv("DISABLE_WHISPER", "").lower() in ("1", "true", "yes"):
            logger.info("whisper_disabled_by_env")
            return "", []
        try:
            if self._whisper_model is None:
                from faster_whisper import WhisperModel
                model_size = os.getenv("WHISPER_MODEL", "base")
                logger.info("loading_whisper_model", model=model_size)
                self._whisper_model = WhisperModel(model_size, device="cpu", compute_type="int8")

            # Local var, not just the shared self._whisper_model attribute --
            # the idle-unload watchdog can null out self._whisper_model out
            # from under a concurrent call at any point (DEFERRED_EXTRACTION_
            # EXECUTOR runs up to 4 of these at once); holding our own
            # reference here means that reassignment can never affect a
            # transcription already in flight (Python won't collect the
            # underlying object while this local still references it).
            model = self._whisper_model
            self._whisper_model_last_used = time.time()
            raw_segments, _ = model.transcribe(audio_path, beam_size=5)
            segments_list = [{"start": round(seg.start, 1), "text": seg.text.strip()} for seg in raw_segments]
            text = " ".join(s["text"] for s in segments_list)
            return text, segments_list
        except Exception as e:
            logger.error("whisper_transcription_error", error=str(e))
            return "", []

    def _get_video_metadata(self, url: str) -> Dict[str, Any]:
        """Get video metadata via yt-dlp without downloading."""
        try:
            import yt_dlp
            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "extract_flat": False,
                **self._yt_dlp_cookies_opts(),
                **self._yt_dlp_proxy_opts(),
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                return info or {}
        except Exception as e:
            logger.warning("yt_dlp_metadata_error", url=url, error=str(e))
            return {}

    # Sites that require JS rendering or block simple HTTP requests
    BROWSER_REQUIRED_DOMAINS = {"x.com", "twitter.com", "instagram.com", "threads.net", "facebook.com"}

    # ==================== TWITTER / X ====================

    # Prefix that marks a ValueError as "this post genuinely doesn't exist on X"
    # rather than a real extraction failure — ingest.py checks for this to give
    # the node a distinct, calmer status than a generic processing error.
    TWEET_NOT_FOUND_MARKER = "TWEET_NOT_FOUND:"
    # X Articles always require a signed-in session — confirmed universal, not
    # specific to one Article, via a real (non-headless) browser request that
    # X's own server redirects straight to a login page regardless of content.
    # Distinct from TWEET_NOT_FOUND_MARKER: the content exists, we just can't
    # read it without X_COOKIES_B64 configured — actionable, not permanent.
    X_LOGIN_REQUIRED_MARKER = "X_LOGIN_REQUIRED:"
    # @jack's first tweet — permanent, never deleted, real content. Used only
    # as a canary in _x_cookie_health() to prove a session is actually
    # accepted by X right now, not to read anything about this tweet itself.
    X_HEALTH_CHECK_TWEET_ID = "20"

    def _extract_tweet(self, url: str) -> Dict[str, Any]:
        """Extract tweet content: full-text (GraphQL, falls back to oEmbed) +
        yt-dlp/whisper video transcript when present.

        Text and video are independent sources (most tweets have no video, some
        have video with no caption text) so they're merged rather than treated as
        a fallback chain. Raises if nothing usable comes back from any path, so
        ingest_url() marks the node status="error" instead of letting an empty
        node reach LLM enrichment (which previously fabricated a plausible-looking
        title from nothing).
        """
        # X Articles (x.com's long-form post format) use a distinct URL shape
        # that neither the GraphQL nor oEmbed tweet extractors understand at all
        # (confirmed: yt-dlp's Twitter extractor raises "Unsupported URL" for
        # these) — check before spending a request on either.
        if re.search(r"/i/article/\d+", url):
            return self._extract_x_article(url)

        primary = self._extract_tweet_graphql(url)
        if primary.get("not_found"):
            # NOT authoritative on its own — the Tweet GraphQL API returns the
            # same "no user object" shape for a genuinely deleted tweet AND for
            # an X Article shared via a /status/{id} URL (Articles aren't Tweet
            # objects at all, so the lookup fails the same way regardless of
            # auth). Confirmed live: x.com/Av1dlive/status/207960774396994789
            # is a real, popular Article that GraphQL reports as not_found.
            # Render the page directly before concluding it's gone — reuses
            # _extract_x_article's rendering + error/login-wall detection even
            # though this URL isn't the /i/article/ shape, since that function
            # only cares about what's actually on the page.
            try:
                return self._extract_x_article(url)
            except ValueError as e:
                if str(e).startswith((self.TWEET_NOT_FOUND_MARKER, self.X_LOGIN_REQUIRED_MARKER)):
                    raise
                # Rendering failed for some other reason (disabled via env var,
                # insufficient content, etc.) — fall through to the original
                # not_found verdict rather than masking it with a less useful error.
            raise ValueError(f"{self.TWEET_NOT_FOUND_MARKER} This post is no longer available on X ({url})")

        text_source = primary if primary.get("text") else self._extract_tweet_oembed(url)
        transcript_text, transcript_segments, video_meta = self._extract_tweet_video(url)

        author = text_source.get("author", "")
        handle = text_source.get("handle", "")
        text = text_source.get("text", "")
        # An X Article teaser tweet has no real body — the GraphQL API returns
        # just the auto-generated t.co link to the article itself, not empty
        # text. Resolve it: if it points at an Article, that IS the real content
        # the user wants (confirmed live — this is exactly what a "paste this
        # tweet" attempt on an Article-teaser actually means in practice, not a
        # theoretical case). Any other bare link (a tweet that's just "check
        # this out: http://...") gets treated as no text, same as before.
        if re.fullmatch(r"https?://t\.co/\w+", text.strip()):
            logger.info("tweet_text_is_bare_link_stub", url=url, stub=text)
            resolved_url = self._resolve_short_link(text.strip())
            if resolved_url and re.search(r"/i/article/\d+", resolved_url):
                logger.info("tweet_links_to_x_article", url=url, article_url=resolved_url)
                return self._extract_x_article(resolved_url)
            text = ""

        if not text and not transcript_text:
            # Neither GraphQL nor oEmbed gave real body text (media-only tweet with
            # no video we could find, or an unsupported content type like an X
            # Article) and there's no video transcript either — try rendering the
            # page directly.
            #
            # Gated behind TWEET_PLAYWRIGHT_FALLBACK (default on): originally
            # defaulted off because launching Chromium here appeared to OOM-crash
            # the production instance. Since then, _PLAYWRIGHT_LAUNCH_SEMAPHORE
            # was added to cap concurrent Chromium launches to 1 process-wide, and
            # _extract_webpage_browser gained a guaranteed browser.close() (it used
            # to leak a Chromium process on any goto() timeout/exception) — the
            # same hardening X_ARTICLE_PLAYWRIGHT_FALLBACK already relies on with
            # its default-on. Kept as an env var so it can be flipped off again if
            # memory pressure resurfaces on Render.
            if os.getenv("TWEET_PLAYWRIGHT_FALLBACK", "true").lower() not in ("1", "true", "yes"):
                raise ValueError(
                    f"Could not extract text content for tweet {url} "
                    "(oEmbed had no body text, no video found; browser fallback disabled)"
                )

            fallback_error = None
            try:
                # use_proxy=False: unlike yt-dlp/httpx, routing Playwright's browser
                # through the Webshare residential proxy hangs badly in production
                # (proxy handshake at the Chromium level, not a simple HTTP request).
                # No evidence yet that x.com blocks plain browser traffic the way it
                # blocks scraper/API traffic, so go direct here.
                page = self._extract_webpage_browser(url, use_proxy=False)
                page_text = (page.get("content") or "") + " " + (page.get("title") or "")
                is_x_error_page = any(marker in page_text for marker in (
                    "Post Not Found", "This page doesn’t exist", "This page doesn't exist",
                    "We're unable to show this content", "content may be private, deleted",
                    "isn't available", "isn’t available", "Content Unavailable", "Invalid URL",
                ))
                # Real tweets can be legitimately short (even single-word), so this can't
                # use the same ~150-char bar as full articles — but the same failure mode
                # confirmed on the X Article path applies here too: a bare `>= 20` check
                # let short boilerplate ("unavailable"-style copy) through as if it were
                # real. 40 chars still allows genuine short tweets while meaningfully
                # raising the bar above stock error phrasing.
                MIN_TWEET_FALLBACK_CHARS = 40
                has_real_text = bool(page.get("content")) and len(page["content"].strip()) >= MIN_TWEET_FALLBACK_CHARS
                if has_real_text and not is_x_error_page:
                    page["metadata"] = {
                        **page.get("metadata", {}),
                        "provider": "playwright_fallback",
                        "tweet_url": url,
                        "author": author,
                        "handle": handle,
                    }
                    # Prefer the profile picture we already have over the generic site favicon
                    page["thumbnail_url"] = text_source.get("thumbnail_url") or page.get("thumbnail_url")
                    return page
                elif is_x_error_page:
                    fallback_error = "playwright rendered an X error/not-found page"
                else:
                    fallback_error = "playwright returned insufficient content"
            except Exception as e:
                logger.warning("tweet_browser_fallback_failed", url=url, error=str(e))
                fallback_error = str(e)
            raise ValueError(f"Could not extract any real content for tweet {url} ({fallback_error})")

        content_parts = [p for p in (text, transcript_text) if p]
        content = "\n\n".join(content_parts) if content_parts else (text or transcript_text)

        title = text_source.get("title") or (f"Tweet by {author}" if author else f"Tweet: {url}")
        thumbnail_url = video_meta.get("thumbnail") or text_source.get("thumbnail_url")

        meta: Dict[str, Any] = {"tweet_url": url, "author": author, "handle": handle}
        if video_meta.get("duration"):
            meta["duration"] = video_meta["duration"]
            meta["has_video"] = True
        if transcript_segments:
            meta["transcript_segments"] = transcript_segments

        return {
            "title": title[:400],
            "content": content,
            "thumbnail_url": thumbnail_url,
            "metadata": meta,
        }

    def _resolve_short_link(self, short_url: str) -> Optional[str]:
        """Follow a t.co short link to its final destination. Best-effort —
        returns None on any failure rather than raising, since this is only used
        to check whether a bare-link tweet happens to point at an X Article."""
        try:
            with httpx.Client(timeout=8, follow_redirects=True) as client:
                resp = client.head(short_url, headers={"User-Agent": "Mozilla/5.0"})
                return str(resp.url)
        except Exception as e:
            logger.warning("short_link_resolve_failed", url=short_url, error=str(e))
            return None

    def _extract_tweet_oembed(self, url: str) -> Dict[str, Any]:
        """Fetch tweet author/text via the public oEmbed endpoint. Returns {} on any failure
        (never raises) — the caller decides what "no oEmbed data" means."""
        import re as _re
        try:
            oembed_url = f"https://publish.twitter.com/oembed?url={url}&omit_script=true"
            proxy = self._proxy_url() or None
            with httpx.Client(timeout=10, follow_redirects=True, proxy=proxy) as client:
                resp = client.get(oembed_url, headers={"User-Agent": "Mozilla/5.0"})
                resp.raise_for_status()
                data = resp.json()

            author = data.get("author_name", "")
            html = data.get("html", "")

            # Real tweet body lives inside <p>...</p>. Media-only tweets (no
            # caption) and unsupported content like X Articles leave oEmbed
            # with just the "— Name (@handle)" attribution and no <p> — that's
            # not real content, so don't count it as extracted text.
            body_match = _re.search(r"<p[^>]*>(.*?)</p>", html, _re.DOTALL)
            if body_match:
                text = _re.sub(r"<a[^>]*>.*?</a>", "", body_match.group(1), flags=_re.DOTALL)
                text = _re.sub(r"<[^>]+>", "", text).strip()
                text = _re.sub(r"\s+", " ", text)
            else:
                text = ""

            # Extract handle from author_url
            author_url = data.get("author_url", "")
            handle = author_url.rstrip("/").split("/")[-1] if author_url else ""
            handle_str = f"@{handle}" if handle else ""

            title = f"{author} {handle_str}: {text[:120]}" if text else (f"Tweet by {author}" if author else "")

            return {
                "title": title[:400] if title else "",
                "text": text,
                "author": author,
                "handle": handle,
                "thumbnail_url": f"https://unavatar.io/twitter/{handle}" if handle else None,
            }
        except Exception as e:
            logger.warning("tweet_oembed_failed", url=url, error=str(e))
            return {}

    def _extract_tweet_graphql(self, url: str) -> Dict[str, Any]:
        """Fetch full, untruncated tweet text/author via yt-dlp's Twitter extractor,
        which calls X's real internal GraphQL API (the same one x.com's own web
        client uses) rather than the public oEmbed endpoint. oEmbed's HTML
        blockquote truncates long-form "Note Tweets" — this doesn't, since it reads
        the raw `full_text` field directly. Primary text source; see _extract_tweet().

        Never raises (same contract as _extract_tweet_oembed) — returns {} on any
        unexpected failure. Returns {"not_found": True} specifically when the tweet
        doesn't exist/was deleted (status has no `user` at all) — distinguished from
        a real tweet that just has no caption text, which callers should NOT treat
        as "not found"."""
        import re as _re
        match = _re.search(r"/status/(\d+)", url)
        if not match:
            return {}
        tweet_id = match.group(1)

        # Try anonymously first — this is the proven-reliable path (X issues a
        # guest token to any client, no account needed) and every tweet
        # extraction depended on it working before X_COOKIES_B64 existed.
        # Cookies are only tried as a second attempt, and only if anonymous
        # didn't get a usable result — confirmed the hard way: a corrupted or
        # invalid cookie file makes X's API reject the request outright with
        # "Could not authenticate you", which is worse than not authenticating
        # at all. Configuring cookies must never be able to break what already
        # worked without them.
        #
        # An anonymous "not_found" is NOT treated as usable here (unlike a real
        # text result) — X's Tweet API returns no `user` object for X Article
        # content when queried anonymously even though the content is real and
        # viewable when signed in (confirmed live: x.com/Av1dlive/status/... is
        # a real, popular Article that anonymous GraphQL reports as not_found).
        # Trusting that would misreport live content as deleted. So an
        # anonymous not_found still falls through to the cookie retry below.
        result = self._try_tweet_graphql(tweet_id, url, use_cookies=False)
        if result.get("text"):
            return result

        if self._x_cookies_opts().get("cookiefile"):
            cookie_result = self._try_tweet_graphql(tweet_id, url, use_cookies=True)
            if cookie_result.get("text") or cookie_result.get("not_found"):
                return cookie_result

        return result

    def _try_tweet_graphql(self, tweet_id: str, url: str, use_cookies: bool) -> Dict[str, Any]:
        """One attempt at _extract_tweet_graphql's actual GraphQL call, with or
        without cookies. Never raises — returns {} on any failure so the caller
        can decide whether to retry with different settings."""
        try:
            import yt_dlp
            from yt_dlp.extractor.twitter import TwitterIE

            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                **(self._yt_dlp_cookies_opts() if use_cookies else {}),
                **(self._x_cookies_opts() if use_cookies else {}),
                **self._yt_dlp_proxy_opts(),
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ie = TwitterIE()
                ie.set_downloader(ydl)
                status = ie._extract_status(tweet_id)

            user = status.get("user") or {}
            if not user:
                # No user object at all = the API itself couldn't resolve this
                # tweet (deleted, or never existed) — not the same as "exists but
                # has no caption text" (a real media-only tweet still has a user).
                return {"not_found": True}

            text = (status.get("full_text") or status.get("text") or "").strip()
            author = user.get("name") or ""
            handle = user.get("screen_name") or ""
            handle_str = f"@{handle}" if handle else ""

            title = f"{author} {handle_str}: {text[:120]}" if text else (f"Tweet by {author}" if author else "")

            return {
                "title": title[:400] if title else "",
                "text": text,
                "author": author,
                "handle": handle,
                "thumbnail_url": f"https://unavatar.io/twitter/{handle}" if handle else None,
            }
        except Exception as e:
            logger.warning("tweet_graphql_failed", url=url, use_cookies=use_cookies, error=str(e))
            return {}

    def _extract_tweet_video(self, url: str):
        """Attempt to download + transcribe a tweet's video via yt-dlp. Never raises —
        most tweets have no video at all, which is expected, not a failure.
        Returns (transcript_text, transcript_segments, video_meta)."""
        video_meta: Dict[str, Any] = {}
        try:
            info = self._get_video_metadata(url)
            if info:
                video_meta = {"thumbnail": info.get("thumbnail"), "duration": info.get("duration")}
        except Exception as e:
            logger.info("tweet_video_metadata_skip", url=url, error=str(e))

        try:
            import yt_dlp
            with tempfile.TemporaryDirectory() as tmpdir:
                audio_path = os.path.join(tmpdir, "audio.mp3")
                ydl_opts = {
                    "format": "bestaudio[ext=m4a]/bestaudio/best",
                    "outtmpl": audio_path,
                    "postprocessors": [{
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "128",
                    }],
                    "postprocessor_args": {"FFmpegExtractAudio": ["-ac", "1"]},
                    "quiet": True,
                    "no_warnings": True,
                    **self._yt_dlp_cookies_opts(),
                    **self._x_cookies_opts(),
                    **self._yt_dlp_proxy_opts(),
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([url])

                actual_path = None
                for fname in os.listdir(tmpdir):
                    if fname.startswith("audio"):
                        actual_path = os.path.join(tmpdir, fname)
                        break

                if not actual_path or not os.path.exists(actual_path):
                    logger.info("tweet_no_video_found", url=url)
                    return "", [], video_meta

                try:
                    text, segments = self._transcribe(actual_path)
                    if not text or len(text.strip()) < 10:
                        raise ValueError("Local transcription empty or too short")
                except Exception as e:
                    logger.warning("tweet_local_transcription_failed", url=url, error=str(e))
                    text, segments = self._transcribe_cloud(actual_path)

                if text and len(text.strip()) >= 10:
                    logger.info("tweet_video_transcription_ok", url=url, length=len(text))
                    return text, segments, video_meta
                return "", [], video_meta
        except Exception as e:
            logger.info("tweet_video_extraction_skip", url=url, error=str(e))
            return "", [], video_meta

    def _extract_x_article(self, url: str) -> Dict[str, Any]:
        """Extract an X Article (x.com's long-form post format, x.com/i/article/{id}).

        No API path exists for this content type — confirmed yt-dlp's Twitter
        extractor raises "Unsupported URL" for it, and oEmbed returns only the
        auto-generated t.co stub link a teaser tweet points at, not real content.
        The only viable mechanism is rendering the page directly via Playwright.

        Gated behind X_ARTICLE_PLAYWRIGHT_FALLBACK (default on) — narrower blast
        radius than the blanket TWEET_PLAYWRIGHT_FALLBACK (which stays off) since
        this only fires for the Article URL shape specifically, not every tweet.
        See _PLAYWRIGHT_LAUNCH_SEMAPHORE and the try/finally browser.close() fix
        in _extract_webpage_browser() — the safety hardening that came with
        enabling this path.
        """
        if os.getenv("X_ARTICLE_PLAYWRIGHT_FALLBACK", "true").lower() not in ("1", "true", "yes"):
            raise ValueError(f"X Article rendering is disabled ({url})")

        # Try every configured X account in turn — one account getting logged
        # out remotely (a real, recurring failure — see docs/x-cookies-setup.md)
        # used to hard-fail every Article until someone noticed and re-exported
        # cookies by hand. accounts is empty if none are configured, in which
        # case we still make one anonymous attempt (matches pre-multi-account
        # behavior: X sometimes serves Articles logged-out, though rarely).
        accounts = self._x_cookie_accounts()
        attempts = accounts if accounts else [None]

        for account in attempts:
            cookies_opts = account if account else {}
            # use_proxy=False: same reasoning as the tweet Playwright fallback —
            # routing Playwright's browser through the residential proxy hangs at
            # the Chromium level, not a simple HTTP request.
            # cookies_opts: confirmed live that X shows an anonymous/headless visitor
            # a "JavaScript is disabled" login-wall page for Articles specifically
            # (unlike regular tweets, which are often viewable logged-out) — pass
            # a configured account's cookies (if any) so this can render as a
            # logged-in session.
            page = self._extract_webpage_browser(url, use_proxy=False, cookies_opts=cookies_opts)

            page_text = (page.get("content") or "") + " " + (page.get("title") or "")
            is_x_error_page = any(marker in page_text for marker in (
                "Post Not Found", "This page doesn’t exist", "This page doesn't exist",
                "We're unable to show this content", "content may be private, deleted",
                "isn't available", "isn’t available", "Content Unavailable", "Invalid URL",
            ))
            if is_x_error_page:
                # The post is genuinely gone — true for every account, no point
                # trying the rest. Same marker as a deleted tweet — same honest,
                # calm frontend treatment applies (see TWEET_NOT_FOUND_MARKER,
                # app.js's card render).
                raise ValueError(f"{self.TWEET_NOT_FOUND_MARKER} This post is no longer available on X ({url})")

            # Confirmed live: an anonymous/headless visitor gets X's "JavaScript is
            # disabled in this browser" notice plus a sign-in prompt instead of the
            # actual article — this is content-shaped enough to slip past a bare
            # length check, so it needs its own explicit detection rather than being
            # silently accepted as a successful extraction.
            is_login_wall = "JavaScript is disabled" in page_text or "Continue with phone" in page_text
            if is_login_wall:
                continue  # try the next configured account, if any

            if not is_real_content(page.get("content")):
                raise ValueError(f"Could not extract article content from {url}")

            page["metadata"] = {**page.get("metadata", {}), "provider": "x_article", "article_url": url}
            return page

        # Every account (or the single anonymous attempt) hit the login wall.
        # Distinguish *why*, per account — "never configured" and "configured
        # but stale" look identical from the outside otherwise, and conflating
        # them is exactly what made this failure mode confusing to diagnose the
        # first time (see docs/x-cookies-setup.md). With multiple accounts,
        # name which ones are down instead of one opaque status.
        guidance_by_status = {
            "not_configured": "set X_COOKIES_B64 to enable",
            "missing_auth_cookie": "has no valid session in it — re-export while logged in",
            "expired": "session has expired — re-export and update it",
            "revoked": "X rejected this session live (likely logged out or flagged remotely) — re-export while logged in",
            "ok": "session checked out as valid but X still rejected this specific request",
        }
        if accounts:
            health_all = self._x_cookie_health_all()
            per_account = "; ".join(
                f"{env_name}: {guidance_by_status.get(status, status)}"
                for env_name, status in health_all.items()
            )
            guidance = f"tried {len(accounts)} account(s), all rejected — {per_account}"
        else:
            guidance = guidance_by_status["not_configured"]
        raise ValueError(
            f"{self.X_LOGIN_REQUIRED_MARKER} X requires a signed-in session to view Articles — {guidance} ({url})"
        )

    # ==================== SPOTIFY (PODCAST EPISODES) ====================

    def _extract_spotify(self, url: str) -> Dict[str, Any]:
        """Extract a Spotify podcast episode: title/thumbnail via Spotify's public
        oEmbed (no auth), then the actual audio via Apple's public podcast search
        (no auth) — podcasts are RSS-distributed and DRM-free regardless of which
        app surfaces them, so the same episode's audio is available there without
        ever touching Spotify's authenticated Web API. Transcribed via the
        existing Whisper pipeline (same one YouTube/TikTok/tweets already use).

        Only /episode/{id} URLs are supported — tracks/albums/playlists have no
        transcript to extract (music isn't spoken content) and are out of scope."""
        if not re.search(r"/episode/[a-zA-Z0-9]+", url):
            raise ValueError(
                f"Spotify tracks/albums/playlists aren't supported yet — paste a podcast episode link ({url})"
            )

        oembed_title = ""
        thumbnail_url = None
        try:
            oembed_url = f"https://open.spotify.com/oembed?url={url}"
            with httpx.Client(timeout=10, follow_redirects=True) as client:
                resp = client.get(oembed_url, headers={"User-Agent": "Mozilla/5.0"})
                resp.raise_for_status()
                data = resp.json()
                oembed_title = data.get("title", "")
                thumbnail_url = data.get("thumbnail_url")
        except Exception as e:
            logger.warning("spotify_oembed_failed", url=url, error=str(e))

        if not oembed_title:
            raise ValueError(f"Could not fetch episode metadata from Spotify ({url})")

        episode = self._find_podcast_episode_audio(oembed_title)
        if not episode:
            raise ValueError(f"Could not locate this episode's audio via public podcast feeds ({url})")

        text, segments = self._download_and_transcribe_audio(episode["episode_url"])
        if not text or len(text.strip()) < 10:
            raise ValueError(f"Transcription failed or produced no usable text ({url})")

        show_name = episode.get("show_name", "")
        title = f"{show_name}: {oembed_title}" if show_name else oembed_title

        meta: Dict[str, Any] = {
            "provider": "spotify_podcast",
            "episode_url": url,
            "show": show_name,
            "audio_source": episode["episode_url"],
        }
        if segments:
            meta["transcript_segments"] = segments

        return {
            "title": title[:400],
            "content": text,
            "thumbnail_url": thumbnail_url,
            "metadata": meta,
        }

    def _find_podcast_episode_audio(self, episode_title: str) -> Optional[Dict[str, str]]:
        """Find a podcast episode's direct, public audio URL via Apple's public
        podcast episode search (itunes.apple.com/search, no auth needed). Returns
        None if no confidently-matching episode is found — a weak match risks
        transcribing the wrong episode entirely, which is worse than no transcript."""
        import difflib

        try:
            with httpx.Client(timeout=10) as client:
                resp = client.get(
                    "https://itunes.apple.com/search",
                    params={"term": episode_title, "media": "podcast", "entity": "podcastEpisode", "limit": 5},
                    headers={"User-Agent": "Mozilla/5.0"},
                )
                resp.raise_for_status()
                results = resp.json().get("results", [])
        except Exception as e:
            logger.warning("podcast_episode_search_failed", title=episode_title, error=str(e))
            return None

        best, best_score = None, 0.0
        for r in results:
            score = difflib.SequenceMatcher(None, (r.get("trackName") or "").lower(), episode_title.lower()).ratio()
            if score > best_score:
                best, best_score = r, score

        if not best or best_score < 0.7:
            logger.info("podcast_episode_no_confident_match", title=episode_title, best_score=best_score)
            return None

        audio_url = best.get("episodeUrl") or best.get("previewUrl")
        if not audio_url:
            return None

        return {"episode_url": audio_url, "show_name": best.get("collectionName", "")}

    def _download_and_transcribe_audio(self, audio_url: str):
        """Download a direct audio URL and transcribe it via the existing
        local-then-cloud Whisper fallback (same order _extract_tweet_video()
        already uses). Podcast episodes can run multiple hours — this has no
        separate length cap, matching the existing YouTube/tweet transcription
        paths, which don't cap duration either; long episodes cost proportionally
        more compute/cloud-transcription spend, worth watching after shipping."""
        with tempfile.TemporaryDirectory() as tmpdir:
            audio_path = os.path.join(tmpdir, "episode_audio.mp3")
            with httpx.stream(
                "GET", audio_url, timeout=60, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}
            ) as resp:
                resp.raise_for_status()
                with open(audio_path, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=8192):
                        f.write(chunk)

            try:
                text, segments = self._transcribe(audio_path)
                if not text or len(text.strip()) < 10:
                    raise ValueError("Local transcription empty or too short")
            except Exception as e:
                logger.warning("podcast_local_transcription_failed", error=str(e))
                text, segments = self._transcribe_cloud(audio_path)

            return text, segments

    # ==================== WEB PAGES ====================

    def _extract_webpage(self, url: str) -> Dict[str, Any]:
        """Extract text content from a web page, using browser rendering as fallback."""
        parsed = urlparse(url)
        domain = parsed.netloc.lower().replace("www.", "")

        # Use browser directly for domains known to block simple requests
        if domain in self.BROWSER_REQUIRED_DOMAINS:
            return self._extract_webpage_browser(url)

        try:
            import trafilatura
            response = httpx.get(url, timeout=15, follow_redirects=True, headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            })
            response.raise_for_status()

            # Binary content (PDFs, images, etc.) decoded as text produces
            # garbage — including raw NUL bytes that Postgres rejects outright
            # in text columns, crashing the whole request. Detect it up front
            # via the content-type header or the PDF magic bytes and fail
            # cleanly instead of feeding binary data through an HTML parser.
            content_type_header = response.headers.get("content-type", "").lower()
            if "application/pdf" in content_type_header or response.content[:5] == b"%PDF-":
                raise ValueError("PDF content is not yet supported for extraction")

            html = response.text

            # Extract main content with trafilatura
            content = trafilatura.extract(html, include_comments=False, include_tables=True)

            # Fallback to BeautifulSoup title + text if trafilatura gets nothing
            title = self._extract_html_title(html)
            if not content:
                content = self._bs4_extract(html)

            # If we still got nothing useful, try browser rendering
            if not content or len(content.strip()) < 50:
                logger.info("trafilatura_empty_trying_browser", url=url)
                return self._extract_webpage_browser(url)

            favicon_url = self._get_favicon_url(url)

            return {
                "title": title or domain,
                "content": content or "",
                "thumbnail_url": favicon_url,
                "metadata": {
                    "domain": domain,
                    "word_count": len((content or "").split()),
                },
            }
        except Exception as e:
            logger.warning("trafilatura_failed_trying_browser", url=url, error=str(e))
            # Fall back to browser rendering
            return self._extract_webpage_browser(url)

    @staticmethod
    def _netscape_cookiefile_to_playwright(cookie_path: str) -> list:
        """Parse a Netscape-format cookie file (the shape _x_cookies_opts() etc.
        already write for yt-dlp) into Playwright's context.add_cookies() shape.
        Best-effort — malformed lines are skipped, never raises."""
        cookies = []
        try:
            with open(cookie_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or (line.startswith("#") and not line.startswith("#HttpOnly_")):
                        continue
                    http_only = line.startswith("#HttpOnly_")
                    if http_only:
                        line = line[len("#HttpOnly_"):]
                    parts = line.split("\t")
                    if len(parts) != 7:
                        continue
                    domain, _flag, path, secure, expires, name, value = parts
                    cookies.append({
                        "name": name, "value": value, "domain": domain, "path": path or "/",
                        "expires": float(expires) if expires.isdigit() and expires != "0" else -1,
                        "httpOnly": http_only, "secure": secure.upper() == "TRUE",
                    })
        except Exception as e:
            logger.warning("netscape_cookie_parse_failed", error=str(e))
        return cookies

    def _extract_webpage_browser(self, url: str, use_proxy: bool = False, cookies_opts: dict = None) -> Dict[str, Any]:
        """Extract webpage content using Playwright headless browser.

        use_proxy routes the browser through the residential proxy (same one used
        for YouTube/yt-dlp) — for sites like x.com that block datacenter IPs.
        Ordinary webpage rendering doesn't need this and leaves it off by default.

        cookies_opts, if given, is the {"cookiefile": path} shape the *_cookies_opts()
        helpers already produce for yt-dlp (Netscape format) — converted and injected
        into the browser context so pages that gate content behind a login wall for
        anonymous/headless visitors (confirmed: X Articles do this) can render as a
        logged-in session would. Best-effort: if no cookies are configured, or parsing
        fails, extraction proceeds anonymously exactly as before, not a hard failure.
        """
        parsed = urlparse(url)
        domain = parsed.netloc.replace("www.", "")

        try:
            from playwright.sync_api import sync_playwright

            launch_kwargs = {"headless": True}
            if use_proxy:
                proxy_url = self._proxy_url()
                if proxy_url:
                    from urllib.parse import urlsplit
                    parsed_proxy = urlsplit(proxy_url)
                    launch_kwargs["proxy"] = {
                        "server": f"{parsed_proxy.scheme}://{parsed_proxy.hostname}:{parsed_proxy.port}",
                        "username": parsed_proxy.username,
                        "password": parsed_proxy.password,
                    }

            playwright_cookies = []
            if cookies_opts and cookies_opts.get("cookiefile"):
                playwright_cookies = self._netscape_cookiefile_to_playwright(cookies_opts["cookiefile"])

            # Bounded wait, not a blocking acquire(): re-enabling TWEET_PLAYWRIGHT_FALLBACK
            # by default (see its own comment) routes far more traffic through this single
            # process-wide slot, each hold now up to ~35-40s (30s goto + 3s settle + launch/
            # close). An unbounded acquire() here would let a burst of concurrent tweet/
            # webpage extractions each pin a thread in the shared run_in_executor pool
            # indefinitely waiting their turn, starving unrelated background work (new
            # ingests, chat's process_node) app-wide. Fail one request cleanly instead.
            if not _PLAYWRIGHT_LAUNCH_SEMAPHORE.acquire(timeout=45):
                raise ValueError(f"Browser extraction busy, try again shortly ({url})")
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(**launch_kwargs)
                    try:
                        context = browser.new_context(
                            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                            locale="en-US",
                        )
                        # Headless Chromium's default fingerprint (navigator.webdriver
                        # === true) is exactly what Cloudflare-style bot-challenges key
                        # off — confirmed live on a .gov site behind Cloudflare that
                        # otherwise just hung until timeout. Doesn't defeat every
                        # anti-bot system, but removes the single cheapest tell.
                        context.add_init_script(
                            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
                        )
                        if playwright_cookies:
                            try:
                                context.add_cookies(playwright_cookies)
                            except Exception as e:
                                logger.warning("playwright_cookie_injection_failed", url=url, error=str(e))
                        page = context.new_page()
                        # Use domcontentloaded — sites like x.com never reach networkidle.
                        # 30s (was 15s) — bot-challenge interstitials (Cloudflare "Just a
                        # moment...", X's Article gate) routinely take longer than 15s to
                        # resolve or respond.
                        page.goto(url, wait_until="domcontentloaded", timeout=30000)
                        page.wait_for_timeout(3000)

                        title = page.title()
                        try:
                            html = page.content()
                        except Exception as e:
                            # Confirmed live on reddit.com: a client-side
                            # redirect/re-navigation can still be in flight
                            # the instant content() is called, which Playwright
                            # surfaces as this specific error rather than
                            # waiting it out. One more short settle usually
                            # clears it; anything else re-raises unchanged.
                            if "navigating and changing the content" not in str(e):
                                raise
                            page.wait_for_timeout(2000)
                            title = page.title()
                            html = page.content()
                    finally:
                        # Must always run — a goto() timeout or any other exception
                        # here previously left the Chromium process running forever,
                        # a real leak that compounds memory usage over repeated
                        # failures (see _PLAYWRIGHT_LAUNCH_SEMAPHORE's docstring).
                        browser.close()
            finally:
                _PLAYWRIGHT_LAUNCH_SEMAPHORE.release()

            result = self.extract_from_html(url, html, title)
            result["metadata"]["extracted_via"] = "playwright"
            logger.info("browser_extraction_success", url=url, content_len=len(result.get("content") or ""))
            return result
        except Exception as e:
            logger.error("browser_extraction_error", url=url, error=str(e))
            raise

    def extract_from_html(self, url: str, html: str, title: str = None) -> Dict[str, Any]:
        """Run the same content-extraction pipeline _extract_webpage_browser() uses
        (trafilatura, with a bs4 fallback), but for HTML that's already been
        rendered elsewhere — e.g. a browser extension sending the page exactly as
        the user's own authenticated browser sees it. Sites that gate content
        behind a real login wall (X Articles) can't be told apart from ordinary
        browsing this way, since there's no server-side fetch at all."""
        parsed = urlparse(url)
        domain = parsed.netloc.replace("www.", "")

        # Confirmed live: a user logged into X, saving a plain tweet via the
        # extension, still got "Processing failed" — trafilatura is built for
        # <article>/<p>-shaped blog/news pages, and a tweet's DOM is deeply
        # nested, JS-driven markup with none of that structure, so the generic
        # path below reliably finds nothing even with real, authenticated HTML
        # in hand. Try X's actual DOM hooks first; only X Articles (a
        # different, more document-like layout) fall through to the generic
        # extractor, same as before.
        if domain in ("x.com", "twitter.com"):
            tweet_result = self._extract_tweet_from_dom(html, url)
            if tweet_result:
                return tweet_result

        import trafilatura
        content = trafilatura.extract(html, include_comments=False, include_tables=True)

        if not content:
            content = self._bs4_extract(html)

        if not title:
            title = self._extract_html_title(html)

        favicon_url = self._get_favicon_url(url)

        return {
            "title": title or domain,
            "content": content or "",
            "thumbnail_url": favicon_url,
            "metadata": {
                "domain": domain,
                "word_count": len((content or "").split()),
                "extracted_via": "extension_html",
            },
        }

    def _extract_tweet_from_dom(self, html: str, url: str) -> Optional[Dict[str, Any]]:
        """Pull tweet text/author directly out of X's rendered DOM using its
        own data-testid hooks, instead of running it through trafilatura's
        generic article extraction (which expects <article>/<p> structure a
        tweet's markup never has). Returns None — not an empty result — when
        nothing is found, so the caller falls back to the generic extractor
        rather than treating "no tweet markup" as "extraction failed"."""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")

            # On a /status/{id} page the primary tweet is the first
            # data-testid="tweet" article; later ones in the DOM are replies
            # or quote-tweets further down the thread.
            article = soup.find(attrs={"data-testid": "tweet"})
            if not article:
                return None

            text_el = article.find(attrs={"data-testid": "tweetText"})
            text = text_el.get_text(separator=" ", strip=True) if text_el else ""
            if not text:
                return None

            name_el = article.find(attrs={"data-testid": "User-Name"})
            author_block = name_el.get_text(separator=" ", strip=True) if name_el else ""
            handle_match = re.search(r"@(\w+)", author_block)
            handle = handle_match.group(1) if handle_match else ""
            author = author_block.split("@")[0].strip() if "@" in author_block else author_block

            title = f"{author} @{handle}: {text[:120]}" if author else text[:120]

            return {
                "title": title[:400],
                "content": text,
                "thumbnail_url": f"https://unavatar.io/twitter/{handle}" if handle else None,
                "metadata": {
                    "domain": "x.com",
                    "author": author,
                    "handle": handle,
                    "extracted_via": "extension_html_dom",
                },
            }
        except Exception as e:
            logger.warning("tweet_dom_extract_failed", url=url, error=str(e))
            return None

    def _extract_html_title(self, html: str) -> str:
        """Extract <title> tag from HTML."""
        match = re.search(r"<title[^>]*>([^<]+)</title>", html, re.IGNORECASE)
        return match.group(1).strip() if match else ""

    def _bs4_extract(self, html: str) -> str:
        """Fallback text extraction with BeautifulSoup."""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            return soup.get_text(separator=" ", strip=True)[:10000]
        except Exception:
            return ""

    def _get_favicon_url(self, url: str) -> str:
        """Return a Google favicon URL for the domain."""
        parsed = urlparse(url)
        return f"https://www.google.com/s2/favicons?domain={parsed.netloc}&sz=64"
