"""FastAPI application entry point."""
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, text

from app import __version__
from app.api import (ai, commodities, early_warning, evidence, landing, operations, ops, overview, publishing,
                     reference, users, workflows)
from app.config import get_settings
from app.db import session_scope
from app.models import Dataset, IngestionRun

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

@asynccontextmanager
async def lifespan(_app):
    from app.ops import scheduler
    scheduler.start()  # no-op unless FSH_SCHEDULER_ENABLED=true
    yield
    scheduler.stop()


app = FastAPI(title="ECA Food Security Hub API", version=__version__, lifespan=lifespan,
              description="Evidence modules M1-M6 and decision workspaces M7-M9 on one evidence foundation.")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins,
                   allow_origin_regex=get_settings().cors_origin_regex or None, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["Content-Disposition", "X-Content-SHA256"])
app.include_router(reference.router)
app.include_router(evidence.router)
app.include_router(operations.router)
app.include_router(workflows.router)
app.include_router(publishing.router)
app.include_router(early_warning.router)
app.include_router(ops.router)
app.include_router(overview.router)
app.include_router(ai.router)
app.include_router(commodities.router)
app.include_router(users.router)
app.include_router(landing.router)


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
