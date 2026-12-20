"""In-process cache for the analysis and player queries: keyed on filters, cleared after a sync.

The pipeline runs on another machine (GitHub Actions) and can't reach into this process, so
the cache asks the database instead: each lookup reads when a pipeline run last finished
(sync_runs, a tiny table) and drops everything if that has changed.

`vct-pipeline seed` and `track` leave no sync_runs row, so entries also expire after an hour.
"""

from collections import OrderedDict
from collections.abc import Callable, Hashable
from threading import Lock
from time import monotonic
from typing import Any, cast

from vct.db import Connection

MAX_ENTRIES = 256
MAX_AGE_SECONDS = 3600


class AnalysisCache:
    """Least-recently-used, and safe to share between request threads."""

    def __init__(
        self,
        max_entries: int = MAX_ENTRIES,
        max_age: float = MAX_AGE_SECONDS,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._max_entries = max_entries
        self._max_age = max_age
        self._clock = clock
        self._lock = Lock()
        self._version: Any = None
        self._entries: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()

    def get[T](self, conn: Connection, key: Hashable, compute: Callable[[], T]) -> T:
        """The cached value for `key`, or compute() and remember it. Don't modify the result."""
        version = _last_finished_run(conn)
        with self._lock:
            if version != self._version:
                self._entries.clear()
                self._version = version
            entry = self._entries.get(key)
            if entry is not None and self._clock() - entry[0] < self._max_age:
                self._entries.move_to_end(key)
                return cast(T, entry[1])

        value = compute()
        with self._lock:
            # If a run finished meanwhile, this may predate it: serve it but don't keep it
            if version == self._version:
                self._entries[key] = (self._clock(), value)
                self._entries.move_to_end(key)
                while len(self._entries) > self._max_entries:
                    self._entries.popitem(last=False)
        return value


def _last_finished_run(conn: Connection) -> tuple[Any, ...]:
    """Changes whenever a run of any kind finishes; failed ones may have stored matches too."""
    row = conn.execute("SELECT count(finished_at) AS n, max(finished_at) AS at FROM sync_runs")
    found = row.fetchone()
    return (found["n"], found["at"]) if found else ()
