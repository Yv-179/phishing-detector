"""PostgreSQL storage for scan history."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.config import Settings
from detector.analyzer import ScanResult

SCHEMA = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
SCHEMA_LOCK_ID = 72001  # any fixed number, shared by all servers


class DatabaseUnavailable(Exception):
    """The database cannot be reached right now."""


class Database:
    def __init__(self, settings: Settings, get_password: Callable[[], str]) -> None:
        self._schema_ready = False

        def connection_options() -> dict:
            """Called for every new connection, so a rotated password is picked up."""
            return {
                "host": settings.db_host,
                "port": settings.db_port,
                "dbname": settings.db_name,
                "user": settings.db_user,
                "password": get_password(),
                "sslmode": settings.db_sslmode,
                "sslrootcert": settings.db_sslrootcert,
                "connect_timeout": 3,
                "tcp_user_timeout": 5000,  # give up on a dead connection, for example after a failover
                "options": "-c statement_timeout=5000",
                "row_factory": dict_row,
            }

        self._pool = ConnectionPool(
            kwargs=connection_options,
            min_size=1,
            max_size=5,
            timeout=3,  # fail fast instead of keeping users waiting
            reconnect_timeout=10,  # keep retries frequent, so recovery is quick
            check=ConnectionPool.check_connection,  # replace connections that died
            open=False,
        )

    def open(self) -> None:
        # Does not wait for the database: the app must start even when it is down
        self._pool.open()

    def close(self) -> None:
        self._pool.close()

    def ping(self) -> None:
        with self._connection() as connection:
            connection.execute("SELECT 1")

    def was_flagged_before(self, sender: str, sha256: str) -> bool:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT 1 FROM scans "
                "WHERE sender = %s AND verdict = 'phishing' AND sha256 <> %s LIMIT 1",
                (sender, sha256),
            ).fetchone()
        return row is not None

    def save(self, result: ScanResult) -> int:
        record = result.to_dict()
        with self._connection() as connection:
            row = connection.execute(
                "INSERT INTO scans (scanned_at, sha256, sender, subject, score, verdict, findings) "
                "VALUES (%(scanned_at)s, %(sha256)s, %(sender)s, %(subject)s, "
                "%(score)s, %(verdict)s, %(findings)s) RETURNING id",
                {**record, "findings": Jsonb(record["findings"])},
            ).fetchone()
        return row["id"]

    def get(self, scan_id: int) -> dict | None:
        with self._connection() as connection:
            return connection.execute("SELECT * FROM scans WHERE id = %s", (scan_id,)).fetchone()

    def recent(self, limit: int = 50) -> list[dict]:
        with self._connection() as connection:
            return connection.execute(
                "SELECT id, scanned_at, sender, subject, score, verdict "
                "FROM scans ORDER BY id DESC LIMIT %s",
                (limit,),
            ).fetchall()

    @contextmanager
    def _connection(self) -> Iterator[psycopg.Connection]:
        try:
            with self._pool.connection() as connection:
                self._ensure_schema(connection)
                yield connection
        except psycopg.OperationalError as error:  # includes pool timeouts
            raise DatabaseUnavailable(str(error)) from error

    def _ensure_schema(self, connection: psycopg.Connection) -> None:
        """Create the table on first use. The lock stops two servers doing it at once."""
        if self._schema_ready:
            return
        with connection.transaction():
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK_ID,))
            connection.execute(SCHEMA)
        self._schema_ready = True
