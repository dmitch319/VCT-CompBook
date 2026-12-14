"""Request dependencies."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request

from vct.db import Connection


def get_conn(request: Request) -> Iterator[Connection]:
    """A pooled connection for the length of one request."""
    with request.app.state.pool.connection() as conn:
        yield conn


Conn = Annotated[Connection, Depends(get_conn)]
