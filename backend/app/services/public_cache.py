"""Ready answers for the heavy public pages, kept compressed in memory so many visitors do not repeat the same work.

Only for GET routes whose answer is the same for everyone: never use it where the role or the account matters. An answer is
reused while no source has been loaded since (`data_version`, shared with the other caches), on the same day, and for at most
`public_cache_seconds`, which covers the rare change made outside a load. Each API process keeps its own, up to MAX_BYTES.
"""
import gzip
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from datetime import date

from fastapi import Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.services.readiness import data_version

MAX_BYTES = 8 * 1024 * 1024  # production has 512 MB for everything
_lock = threading.Lock()
_kept: OrderedDict[str, tuple[float, tuple, bytes]] = OrderedDict()
_making: dict[str, threading.Lock] = {}  # one visitor makes an answer, the others asking for it wait


def clear() -> None:
    with _lock:
        _kept.clear()


def _data_version(s: Session) -> tuple:
    return data_version(s), date.today()


def _find(key: str, version: tuple, ttl: int) -> bytes | None:
    with _lock:
        hit = _kept.get(key)
        if hit and hit[1] == version and time.monotonic() - hit[0] < ttl:
            _kept.move_to_end(key)
            return hit[2]
    return None


def _make(key: str, version: tuple, ttl: int, s: Session, build: Callable[[], object]) -> bytes:
    with _lock:
        turn = _making.setdefault(key, threading.Lock())
    s.rollback()  # hands the database connection back while waiting
    with turn:
        try:
            if body := _find(key, version, ttl):
                return body
            body = gzip.compress(JSONResponse(jsonable_encoder(build())).body, 5)
            with _lock:
                _kept.pop(key, None)
                _kept[key] = (time.monotonic(), version, body)
                while sum(len(v[2]) for v in _kept.values()) > MAX_BYTES:
                    _kept.popitem(last=False)
            return body
        finally:
            with _lock:
                _making.pop(key, None)


def answer(request: Request, s: Session, build: Callable[[], object]) -> Response:
    """The kept answer for this address, or the one `build` makes now."""
    ttl = get_settings().public_cache_seconds
    if ttl <= 0:
        return JSONResponse(jsonable_encoder(build()))
    key = f"{request.url.path.lower()}?{request.url.query}"
    version = _data_version(s)  # read before the data: an answer can be newer than its label, never older
    body = _find(key, version, ttl) or _make(key, version, ttl, s, build)
    if "gzip" in request.headers.get("accept-encoding", "").lower():
        return Response(body, media_type="application/json", headers={"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
    return Response(gzip.decompress(body), media_type="application/json")
