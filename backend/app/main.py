"""FastAPI application entry point."""
import logging
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, text

from app import __version__
from app.api import early_warning, evidence, operations, publishing, reference, workflows
from app.config import get_settings
from app.db import session_scope
from app.models import Dataset, IngestionRun

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(title="ECA Food Security Hub API", version=__version__,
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


@app.get("/health", tags=["operations"])
def health():
    t0 = time.perf_counter()
    try:
        with session_scope() as s:
            s.execute(text("select 1"))
            failed = s.scalar(select(func.count()).select_from(IngestionRun).where(IngestionRun.status == "failed"))
            ops = s.scalar(select(func.count()).select_from(Dataset).where(Dataset.adapter_status == "operational"))
        db_ok = True
    except Exception as e:  # noqa: BLE001
        return {"status": "degraded", "database": f"unavailable: {type(e).__name__}", "version": __version__}
    cfg = get_settings()
    return {"status": "ok" if db_ok else "degraded", "version": __version__, "env": cfg.env,
            "demo_mode": cfg.demo_mode, "ai_enabled": bool(cfg.ai_provider and cfg.ai_api_key),
            "database_ms": round((time.perf_counter() - t0) * 1000, 1), "operational_datasets": ops,
            "failed_runs_total": failed}
