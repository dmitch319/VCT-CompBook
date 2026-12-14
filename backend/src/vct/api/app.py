"""The FastAPI application. Built by a factory so tests can point it at their own database:

uvicorn vct.api.app:create_app --factory
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

import vct
from vct.api.routers import events, matches, meta
from vct.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Autocommit: every request only reads, so no transaction is left open between
        # queries. check= replaces connections the database dropped while idle.
        pool: ConnectionPool[psycopg.Connection[DictRow]] = ConnectionPool(
            settings.database_url,
            connection_class=psycopg.Connection[DictRow],
            kwargs={"row_factory": dict_row, "autocommit": True},
            min_size=1,
            max_size=10,
            check=ConnectionPool.check_connection,
            open=False,
        )
        pool.open(wait=True, timeout=30)
        app.state.pool = pool
        try:
            yield
        finally:
            pool.close()

    app = FastAPI(
        title="VCT-CompBook API",
        version=vct.__version__,
        summary="Pro Valorant matches, comps and players, collected from vlr.gg.",
        lifespan=lifespan,
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET"],
            allow_headers=["*"],
        )
    app.include_router(events.router)
    app.include_router(matches.router)
    app.include_router(meta.router)

    @app.get("/health", include_in_schema=False)
    def health() -> dict[str, Any]:
        return {"status": "ok"}

    return app
