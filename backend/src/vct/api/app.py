"""The FastAPI application. Built by a factory so tests can point it at their own database:

uvicorn vct.api.app:create_app --factory
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

import vct
from vct.api.cache import AnalysisCache
from vct.api.routers import adjusted, analysis, events, matches, meta, players
from vct.config import Settings, get_settings

# The data only changes when the pipeline syncs (every few hours at most), so browsers
# and CDNs may reuse a response for a minute and serve it stale while they refresh it.
CACHE_CONTROL = "public, max-age=60, stale-while-revalidate=300"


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
    app.state.analysis_cache = AnalysisCache()
    if settings.cors_origins or settings.cors_origin_regex:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_origin_regex=settings.cors_origin_regex,
            allow_methods=["GET"],
            allow_headers=["*"],
        )
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.middleware("http")
    async def cache_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if (
            request.method == "GET"
            and response.status_code == 200
            and request.url.path != "/health"
            and "cache-control" not in response.headers
        ):
            response.headers["Cache-Control"] = CACHE_CONTROL
        return response

    app.include_router(adjusted.router)
    app.include_router(analysis.router)
    app.include_router(events.router)
    app.include_router(matches.router)
    app.include_router(meta.router)
    app.include_router(players.router)

    @app.get("/health", include_in_schema=False)
    def health() -> dict[str, Any]:
        return {"status": "ok"}

    return app
