"""FastAPI entry point. Only health checks for now; the pipeline is added in Phase 5."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .api import router
from .config import get_settings
from .db import new_session

app = FastAPI(title="Invoice Decision Engine")
app.include_router(router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().frontend_origin],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/db")
def health_db() -> dict[str, str]:
    """Confirms the database is reachable and seeded. Never returns connection details."""
    try:
        with new_session() as session:
            vendors = session.execute(text("SELECT count(*) FROM vendors")).scalar_one()
            pos = session.execute(text("SELECT count(*) FROM purchase_orders")).scalar_one()
        return {"status": "ok", "detail": f"{vendors} vendors, {pos} POs"}
    except Exception as exc:  # report the failure type only, no secrets
        return {"status": "error", "detail": type(exc).__name__}
