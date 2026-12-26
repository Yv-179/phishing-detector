"""The history page is kept in ElastiCache, so it survives a database failure.

The cache is only a copy. When it is down, the history is read from the database.
"""

import json
import logging
import time
from dataclasses import dataclass, replace
from datetime import datetime

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from app.db import Database, DatabaseUnavailable
from app.logs import log

KEY = "history:v1"
FRESH_SECONDS = 10  # newer than this: answer without asking the database
KEEP_SECONDS = 24 * 60 * 60  # older copies are used only while the database is down
PAUSE_SECONDS = 10  # after an error, do not make every request wait for the same failure


def connect(url: str) -> redis.Redis:
    """Short timeouts: a slow cache must never be worse than no cache."""
    return redis.Redis.from_url(
        url,
        decode_responses=True,
        socket_connect_timeout=0.5,
        socket_timeout=0.5,
        retry=Retry(NoBackoff(), 1),  # once, for a connection that was closed while idle
    )


@dataclass(frozen=True)
class HistoryPage:
    scans: list[dict]
    source: str  # "database", "cache" or "stale_cache"
    saved_at: datetime


class History:
    def __init__(self, database: Database, client: redis.Redis | None) -> None:
        self._database = database
        self._client = client
        self._paused_until = 0.0
        self._database_paused_until = 0.0

    def recent(self) -> HistoryPage:
        cached = self._read()
        if cached and time.time() - cached.saved_at.timestamp() < FRESH_SECONDS:
            return cached
        if cached and time.monotonic() < self._database_paused_until:
            return replace(cached, source="stale_cache")
        try:
            return self.refresh()
        except DatabaseUnavailable as error:
            if cached is None:
                raise
            self._database_paused_until = time.monotonic() + PAUSE_SECONDS
            # Same event as without a cache, so the database alarm still works
            log(logging.ERROR, "database_unavailable", path="/history", reason=str(error))
            return replace(cached, source="stale_cache")

    def refresh(self) -> HistoryPage:
        """Read from the database and update the copy. Also called after every scan."""
        saved_at = datetime.now().astimezone()
        page = HistoryPage(self._database.recent(), "database", saved_at)
        self._write(page)
        return page

    def ping(self) -> None:
        """Log an error when the cache cannot be reached."""
        self._call(lambda client: client.ping())

    def _read(self) -> HistoryPage | None:
        text = self._call(lambda client: client.get(KEY))
        if text is None:
            return None
        entry = json.loads(text)
        scans = [
            scan | {"scanned_at": datetime.fromisoformat(scan["scanned_at"])}
            for scan in entry["scans"]
        ]
        return HistoryPage(scans, "cache", datetime.fromisoformat(entry["saved_at"]))

    def _write(self, page: HistoryPage) -> None:
        columns = ("id", "sender", "subject", "score", "verdict")
        scans = [
            {name: scan[name] for name in columns} | {"scanned_at": scan["scanned_at"].isoformat()}
            for scan in page.scans
        ]
        text = json.dumps({"saved_at": page.saved_at.isoformat(), "scans": scans})
        self._call(lambda client: client.set(KEY, text, ex=KEEP_SECONDS))

    def _call(self, command):
        if self._client is None or time.monotonic() < self._paused_until:
            return None
        try:
            return command(self._client)
        except redis.RedisError as error:
            self._paused_until = time.monotonic() + PAUSE_SECONDS
            log(logging.ERROR, "cache_unavailable", reason=str(error))
            return None
