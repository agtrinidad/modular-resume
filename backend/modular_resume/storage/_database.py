"""One locked connection, plus schema versioning."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from ..interfaces import InvalidInputError
from . import migrations


def now() -> str:
    return datetime.now(UTC).isoformat()


def connect(path: Path) -> sqlite3.Connection:
    # isolation_level=None: transactions are opened explicitly in `Database.transaction`.
    connection = sqlite3.connect(path, timeout=10, isolation_level=None, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA trusted_schema = OFF")
    # Overwrites deleted rows, so erased career data does not linger in free pages.
    connection.execute("PRAGMA secure_delete = ON")
    return connection


def schema_version(connection: sqlite3.Connection) -> int:
    return int(connection.execute("PRAGMA user_version").fetchone()[0])


def check_version(connection: sqlite3.Connection, what: str) -> int:
    version = schema_version(connection)
    if version > len(migrations.MIGRATIONS):
        raise InvalidInputError(
            f"{what} was made by a newer version of Modular Resume. Update the app, then try again"
        )
    return version


def migrate(connection: sqlite3.Connection) -> None:
    """Runs the missing steps in one transaction, so a failure leaves the old version intact."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        version = schema_version(connection)
        for number, step in enumerate(migrations.MIGRATIONS[version:], start=version + 1):
            for statement in step:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version = {number:d}")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise sqlite3.IntegrityError("Migration left broken references")
        connection.execute("COMMIT")
    except BaseException:
        connection.execute("ROLLBACK")
        raise


class Database:
    """SQLite allows one writer at a time anyway, so threads share one connection and a lock."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.RLock()
        self.connection = connect(path)
        try:
            self._open()
        except sqlite3.DatabaseError as error:
            self.connection.close()
            raise InvalidInputError(
                f"The library file at {path} could not be opened. It may be damaged or in use. "
                "Move it aside and restore a backup"
            ) from error
        except BaseException:
            self.connection.close()
            raise

    def _open(self) -> None:
        version = check_version(self.connection, "Your library")
        tables = self.connection.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]
        if version == 0 and tables:
            raise InvalidInputError(f"The file at {self.path} is not a Modular Resume library")
        if 0 < version < len(migrations.MIGRATIONS):
            self._copy_before_migrating(version)
        self.connection.execute("PRAGMA journal_mode = WAL")
        migrate(self.connection)

    def _copy_before_migrating(self, version: int) -> None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        copy = self.path.with_name(f"{self.path.name}.v{version}-{stamp}.bak")
        with closing(sqlite3.connect(copy)) as target:
            self.connection.backup(target)

    def migration_copies(self) -> list[Path]:
        prefix = f"{self.path.name}.v"
        return [
            p
            for p in self.path.parent.iterdir()
            if p.name.startswith(prefix) and p.suffix == ".bak"
        ]

    @contextmanager
    def transaction(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        with self.lock:
            self.connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield self.connection
                self.connection.execute("COMMIT")
            except BaseException:
                if self.connection.in_transaction:
                    self.connection.execute("ROLLBACK")
                raise

    def purge(self) -> None:
        """Rewrites the file without free pages and empties the write-ahead log."""
        with self.lock:
            self.connection.execute("VACUUM")
            busy = self.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
        if busy:
            raise InvalidInputError(
                "Your change was saved, but another program has the library open and old content "
                "may remain in its files. Close other copies of the app and try again"
            )

    def close(self) -> None:
        with self.lock:
            self.connection.close()
