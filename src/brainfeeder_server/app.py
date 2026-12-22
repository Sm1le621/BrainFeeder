"""FastAPI application.  Run:  uvicorn brainfeeder_server.app:app --host 0.0.0.0 --port 8000"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from brainfeeder import config
from brainfeeder.db.migrate import upgrade_to_head
from brainfeeder.db.session import engine
from brainfeeder.services import ServiceError
from brainfeeder_server.errors import service_error_handler
from brainfeeder_server.routes import auth, chats, library, simulations, usage

log = logging.getLogger("brainfeeder.server")
API_PREFIX = "/api/v1"


def create_app(run_migrations: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if run_migrations:
            upgrade_to_head()
        log.info("BrainFeeder API %s ready", config.VERSION)
        yield

    app = FastAPI(title="BrainFeeder API", version=config.VERSION, lifespan=lifespan)
    app.add_exception_handler(ServiceError, service_error_handler)
    for module in (auth, library, simulations, chats, usage):
        app.include_router(module.router, prefix=API_PREFIX)

    @app.get("/health", tags=["meta"])
    def health() -> dict:
        try:
            with engine().connect() as conn:
                conn.execute(text("SELECT 1"))
            db = "ok"
        except Exception:  # noqa: BLE001
            db = "unavailable"
        return {"status": "ok" if db == "ok" else "degraded", "db": db, "version": config.VERSION}

    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = create_app()
