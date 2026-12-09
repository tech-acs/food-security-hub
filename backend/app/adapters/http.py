"""Bounded HTTP acquisition: timeouts, retry with exponential backoff, per-host rate limits,
size caps, and conditional-request caching (ETag / Last-Modified)."""
import hashlib
import json
import logging
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from app.config import get_settings

log = logging.getLogger("fsh.http")

RETRY_STATUS = {429, 500, 502, 503, 504}
_last_call: dict[str, float] = {}
_lock = threading.Lock()


class AcquisitionError(Exception):
    def __init__(self, message: str, next_step: str | None = None, status: int | None = None,
                 unavailable: bool = False, quota: bool = False, retry_after: str | None = None):
        super().__init__(message)
        self.next_step = next_step
        self.status = status
        self.unavailable = unavailable  # provider publishes nothing for this scope (coverage fact, not a fault)
        self.quota = quota  # provider call quota exhausted: stop the batch, resume after reset
        self.retry_after = retry_after


@dataclass
class Fetched:
    url: str
    content: bytes
    status: int
    headers: dict
    from_cache: bool = False


def _respect_rate_limit(host: str, min_interval: float) -> None:
    with _lock:
        wait = _last_call.get(host, 0) + min_interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call[host] = time.monotonic()


def _cache_paths(url: str):
    d = get_settings().http_cache_dir
    d.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256(url.encode()).hexdigest()[:32]
    return d / f"{h}.body", d / f"{h}.meta.json"


def fetch(url: str, *, params: dict | None = None, headers: dict | None = None, use_cache: bool = True,
          client: httpx.Client | None = None, max_age_seconds: int | None = None) -> Fetched:
    cfg = get_settings()
    max_bytes = cfg.max_download_mb * 1024 * 1024
    full_url = str(httpx.URL(url, params=params)) if params else url
    body_p, meta_p = _cache_paths(full_url)
    req_headers = {"User-Agent": "eca-food-security-hub/0.1 (+evidence ingestion)"} | (headers or {})
    cached_meta = json.loads(meta_p.read_text()) if use_cache and meta_p.exists() and body_p.exists() else None
    if cached_meta and max_age_seconds is not None and time.time() - body_p.stat().st_mtime < max_age_seconds:
        return Fetched(full_url, body_p.read_bytes(), 200, cached_meta.get("headers", {}), True)  # fresh: no call
    if cached_meta:
        if cached_meta.get("etag"):
            req_headers["If-None-Match"] = cached_meta["etag"]
        if cached_meta.get("last_modified"):
            req_headers["If-Modified-Since"] = cached_meta["last_modified"]

    own = client is None
    client = client or httpx.Client(timeout=cfg.http_timeout_seconds, follow_redirects=True)
    host = urlparse(full_url).netloc
    try:
        last_exc: Exception | None = None
        for attempt in range(cfg.http_max_retries + 1):
            _respect_rate_limit(host, cfg.http_min_interval_seconds)
            try:
                with client.stream("GET", full_url, headers=req_headers) as r:
                    if r.status_code == 304 and cached_meta:
                        return Fetched(full_url, body_p.read_bytes(), 200, cached_meta.get("headers", {}), True)
                    if r.status_code in RETRY_STATUS and attempt < cfg.http_max_retries:
                        retry_after = r.headers.get("Retry-After")
                        delay = float(retry_after) if retry_after and retry_after.isdigit() else 2 ** attempt
                        log.warning("retryable status %s from %s; sleeping %.1fs", r.status_code, host, delay)
                        time.sleep(min(delay, 60))
                        continue
                    if r.status_code in (403, 429):
                        body = r.read()[:2000].decode("utf-8", "replace")
                        if "quota" in body.lower() or r.status_code == 429:
                            raise AcquisitionError(
                                f"Provider call quota exhausted at {host}: {body[:200]}",
                                "Resume after the quota resets (see retry_after), or configure the provider's "
                                "subscription key server-side for higher limits.",
                                r.status_code, quota=True, retry_after=r.headers.get("Retry-After"))
                    if r.status_code in (401, 403):
                        raise AcquisitionError(f"HTTP {r.status_code} from {host}: credentials or permission required",
                                               "Obtain access credentials and configure them server-side.",
                                               r.status_code)
                    if r.status_code >= 400:
                        raise AcquisitionError(f"HTTP {r.status_code} from {host}", status=r.status_code)
                    declared = int(r.headers.get("Content-Length") or 0)
                    if declared > max_bytes:
                        raise AcquisitionError(f"Response {declared} bytes exceeds cap {max_bytes}",
                                               "Narrow the request scope or raise FSH_MAX_DOWNLOAD_MB deliberately.")
                    chunks, size = [], 0
                    for chunk in r.iter_bytes():
                        size += len(chunk)
                        if size > max_bytes:
                            raise AcquisitionError(f"Download exceeded cap of {cfg.max_download_mb} MB",
                                                   "Narrow the request scope or raise FSH_MAX_DOWNLOAD_MB.")
                        chunks.append(chunk)
                    content = b"".join(chunks)
                    hdrs = {k.lower(): v for k, v in r.headers.items()
                            if k.lower() in {"content-type", "etag", "last-modified", "content-length"}}
                    if use_cache:
                        body_p.write_bytes(content)
                        meta_p.write_text(json.dumps({"etag": r.headers.get("ETag"),
                                                      "last_modified": r.headers.get("Last-Modified"),
                                                      "headers": hdrs}))
                    return Fetched(full_url, content, r.status_code, hdrs)
            except (httpx.TimeoutException, httpx.TransportError) as e:
                last_exc = e
                if attempt < cfg.http_max_retries:
                    time.sleep(2 ** attempt)
                    continue
        raise AcquisitionError(f"Network failure contacting {host}: {type(last_exc).__name__}: {last_exc}",
                               "Check network access from this host or retry later.")
    finally:
        if own:
            client.close()
