"""Request middleware: request ids, failure capture for the System Monitor, and public-API keys.

- Request id: taken from `X-Request-ID` (if sane) or minted; on `request.state`, in the response header, and on
  every captured event, so a person's report can be matched to the server's record.
- Capture: unhandled exceptions (answered 500 here, with the request id) and responses >= 500, except the health
  endpoints. 503 is graded `warning`. 4xx is never captured.
- API keys: optional. Anonymous reads stay open (the website depends on them); a request that presents a key
  (`X-API-Key`, or `Authorization: Bearer fsh_live_...`) is checked: 401 unknown, 403 revoked, 429 over its hourly
  limit. The hourly counter lives in the database, shared by every worker; if the database is down the API is
  down too, so there is no separate fail-open case.
"""
import logging
import re
import traceback
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.ops.events import capture_event

log = logging.getLogger(__name__)
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
NOT_CAPTURED = ("/health", "/health/ready")


def _route(request: Request) -> str:
    r = request.scope.get("route")
    return f"{request.method} {getattr(r, 'path', None) or request.url.path}"


def _api_key(request: Request) -> str | None:
    from app.security import API_KEY_PREFIX
    k = request.headers.get("x-api-key")
    if k:
        return k.strip()
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer ") and auth[7:].strip().startswith(API_KEY_PREFIX):
        return auth[7:].strip()
    return None


def check_api_key(raw: str) -> tuple[int, str, dict] | None:
    """None when the key may proceed; else (status, message, headers)."""
    from sqlalchemy import text

    from app.config import get_settings
    from app.db import session_scope
    from app.models import ApiKey
    from app.security import token_hash
    now = datetime.now(UTC)
    with session_scope() as s:
        k = s.query(ApiKey).filter(ApiKey.key_hash == token_hash(raw)).one_or_none()
        if k is None:
            return 401, "Unknown API key", {}
        if k.revoked_at is not None:
            return 403, f"This API key was revoked on {k.revoked_at.date().isoformat()}", {}
        hour = now.replace(minute=0, second=0, microsecond=0)
        n = s.execute(text("INSERT INTO api_key_usage (key_id, hour, count) VALUES (:k, :h, 1) "
                           "ON CONFLICT (key_id, hour) DO UPDATE SET count = api_key_usage.count + 1 "
                           "RETURNING count"), {"k": k.id, "h": hour}).scalar()
        limit = k.rate_limit_per_hour or get_settings().api_key_default_rate_per_hour
        last = k.last_used_at.replace(tzinfo=UTC) if k.last_used_at and k.last_used_at.tzinfo is None else k.last_used_at
        if last is None or now - last > timedelta(minutes=1):  # at most one write a minute per key
            k.last_used_at = now
        if n > limit:
            retry = int((hour + timedelta(hours=1) - now).total_seconds()) + 1
            return 429, f"Hourly limit of {limit} requests reached for this key", {"Retry-After": str(retry)}
    return None


async def monitor_middleware(request: Request, call_next):
    rid = request.headers.get("x-request-id") or ""
    rid = rid if REQUEST_ID_RE.match(rid) else uuid.uuid4().hex
    request.state.request_id = rid
    key = _api_key(request)
    if key and request.url.path.startswith("/api/v1/") and not request.url.path.startswith("/api/v1/admin/"):
        refused = await run_in_threadpool(check_api_key, key)
        if refused is not None:
            status, msg, headers = refused
            return JSONResponse({"detail": msg}, status_code=status, headers={**headers, "X-Request-ID": rid})
    try:
        response = await call_next(request)
    except Exception as e:  # noqa: BLE001
        log.exception("unhandled error on %s", request.url.path)
        await run_in_threadpool(capture_event, "backend", "error", str(e)[:500] or type(e).__name__,
                                route=_route(request), status_code=500, request_id=rid,
                                exception_type=type(e).__name__, stack=traceback.format_exc())
        return JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500,
                            headers={"X-Request-ID": rid})
    if response.status_code >= 500 and request.url.path not in NOT_CAPTURED:
        await run_in_threadpool(capture_event, "backend", "warning" if response.status_code == 503 else "error",
                                f"HTTP {response.status_code} on {request.url.path}", route=_route(request),
                                status_code=response.status_code, request_id=rid,
                                exception_type=f"HTTP{response.status_code}")
    response.headers["X-Request-ID"] = rid
    return response
