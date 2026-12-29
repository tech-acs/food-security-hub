"""FastAPI application entry point."""
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import func, select, text

from app import __version__
from app.api import (accounts, admin, ai, commodities, data_requests, early_warning, evidence, food_security,
                     landing, operations, ops, overview, policy_briefs, publishing, reference, system, users, workflows)
from app.config import get_settings
from app.db import session_scope
from app.models import Dataset, IngestionRun
from app.ops.middleware import monitor_middleware

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

@asynccontextmanager
async def lifespan(_app):
    from app.ops import scheduler
    from app.ops.events import record_deployment
    record_deployment()  # one row the first time a release boots
    scheduler.start()  # no-op unless FSH_SCHEDULER_ENABLED=true
    yield
    scheduler.stop()


app = FastAPI(title="ECA Food Security Hub API", version=__version__, lifespan=lifespan,
              description="Evidence modules M1-M6 and decision workspaces M7-M9 on one evidence foundation.")
# Added before CORS so it runs inside it: its own 500 answers then carry CORS headers too, and the browser shows
# the real error instead of a network failure.
app.add_middleware(BaseHTTPMiddleware, dispatch=monitor_middleware)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins,
                   allow_origin_regex=get_settings().cors_origin_regex or None, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["Content-Disposition", "X-Content-SHA256", "X-Request-ID", "Retry-After"])
# Outermost: compresses what the browser or the web server receives (the M1 overview is about 1 MB of JSON).
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.include_router(reference.router)
app.include_router(evidence.router)
app.include_router(operations.router)
app.include_router(workflows.router)
app.include_router(publishing.router)
app.include_router(early_warning.router)
app.include_router(food_security.router)
app.include_router(policy_briefs.router)
app.include_router(ops.router)
app.include_router(overview.router)
app.include_router(ai.router)
app.include_router(commodities.router)
app.include_router(users.router)
app.include_router(landing.router)
app.include_router(accounts.router)
app.include_router(admin.router)
app.include_router(data_requests.router)
app.include_router(system.router)


@app.get("/health/ready", tags=["operations"])
def ready():
    """Readiness for the host's health check: 503 when the database cannot answer."""
    try:
        with session_scope() as s:
            s.execute(text("select 1"))
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"status": "down", "database": type(e).__name__, "version": __version__}, status_code=503)
    return {"status": "ready", "version": __version__}


@app.get("/health", tags=["operations"])
def health():
    t0 = time.perf_counter()
    try:
        with session_scope() as s:
            s.execute(text("select 1"))
            failed = s.scalar(select(func.count()).select_from(IngestionRun).where(IngestionRun.status == "failed"))
            ops = s.scalar(select(func.count()).select_from(Dataset).where(Dataset.adapter_status == "operational"))
            try:
                from app.ops.monitor import health_summary
                monitoring = health_summary(s)
            except Exception as e:  # noqa: BLE001  (monitoring must never fail the health check)
                s.rollback()
                monitoring = {"error": type(e).__name__}
        db_ok = True
    except Exception as e:  # noqa: BLE001
        return {"status": "degraded", "database": f"unavailable: {type(e).__name__}", "version": __version__}
    cfg = get_settings()
    return {"status": "ok" if db_ok else "degraded", "version": __version__, "env": cfg.env,
            "demo_mode": cfg.demo_mode, "ai_enabled": cfg.ai_provider.lower() == "anthropic" and bool(cfg.ai_api_key),
            "database_ms": round((time.perf_counter() - t0) * 1000, 1), "operational_datasets": ops,
            "failed_runs_total": failed, "monitoring": monitoring}
