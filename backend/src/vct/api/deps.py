"""Request dependencies."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request

from vct.api.cache import AnalysisCache
from vct.db import Connection


def get_conn(request: Request) -> Iterator[Connection]:
    """A pooled connection for the length of one request."""
    with request.app.state.pool.connection() as conn:
        yield conn


def get_cache(request: Request) -> AnalysisCache:
    cache: AnalysisCache = request.app.state.analysis_cache
    return cache


Conn = Annotated[Connection, Depends(get_conn)]
Cache = Annotated[AnalysisCache, Depends(get_cache)]
