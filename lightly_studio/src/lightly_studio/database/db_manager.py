"""Module provides functions to initialize and manage the database.

Supports both DuckDB and PostgreSQL backends. The backend is determined by:
1. Explicit engine_url parameter
2. LIGHTLY_STUDIO_DATABASE_URL environment variable
3. Default: DuckDB (duckdb:///lightly_studio.db)

Examples:
    - DuckDB: "duckdb:///lightly_studio.db"
    - PostgreSQL: "postgresql://user:pass@localhost:5432/dbname"
"""

from __future__ import annotations

import atexit
import logging
import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Annotated, Any

import duckdb
import sqlalchemy_utils
from fastapi import Depends
from sqlalchemy import StaticPool, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, SQLModel, create_engine

import lightly_studio.api.db_tables  # noqa: F401, required for SQLModel to work properly
from lightly_studio.database import db_migrations, db_url
from lightly_studio.dataset.env import LIGHTLY_STUDIO_DATABASE_URL


class DatabaseBackend(str, Enum):
    """The type of database backend."""

    DUCKDB = "duckdb"
    POSTGRESQL = "postgresql"


class SchemaSetup(str, Enum):
    """What a new PostgreSQL engine does with the schema. DuckDB has no migrations."""

    MIGRATE = "migrate"
    """Create the database if necessary and apply the pending migrations."""

    CHECK_HEAD = "check_head"
    """Change nothing. Raise if the schema is not at the head revision of this package."""


class DatabaseEngine:
    """Database engine wrapper."""

    _engine_url: str
    _engine: Engine
    _persistent_session: Session | None = None
    _persistent_session_lock: threading.RLock
    _backend: DatabaseBackend

    def __init__(
        self,
        engine_url: str | None = None,
        cleanup_existing: bool = False,
        must_exist: bool = False,
        single_threaded: bool = False,
        schema_setup: SchemaSetup = SchemaSetup.MIGRATE,
    ) -> None:
        """Create a new instance of the DatabaseEngine.

        Args:
            engine_url: The database engine URL. If None, reads from LIGHTLY_STUDIO_DATABASE_URL
                env var, or defaults to a local DuckDB file.
            cleanup_existing: If True, removes the existing database before use.
            must_exist: If True, raises FileNotFoundError when the database does not exist.
            single_threaded: If True, creates a single-threaded engine suitable for testing.
            schema_setup: What a PostgreSQL engine does with the schema.

        Raises:
            FileNotFoundError: If must_exist is True and the database does not exist.
            RuntimeError: If the DuckDB file is already open in another process, or if
                schema_setup is CHECK_HEAD and the schema is not at the head revision.
        """
        # Guards every access to the persistent session. A SQLAlchemy Session is not
        # thread-safe, and the session below is reached from many threads at once: FastAPI
        # runs the sync session dependency on Starlette's threadpool, the async media
        # routes open sessions on the event loop thread, and the Python API uses the
        # persistent session on the caller's own thread. Re-entrant because
        # _commit_persistent_session calls get_persistent_session.
        self._persistent_session_lock = threading.RLock()

        if engine_url is not None:
            self._engine_url = engine_url
        elif LIGHTLY_STUDIO_DATABASE_URL is not None:
            self._engine_url = LIGHTLY_STUDIO_DATABASE_URL
        else:
            self._engine_url = "duckdb:///lightly_studio.db"

        self._backend = _detect_backend_from_url(engine_url=self._engine_url)

        # Ensure the psycopg3 driver is used for Postgres connections.
        if self._backend == DatabaseBackend.POSTGRESQL:
            self._engine_url = db_url.ensure_psycopg3_driver(engine_url=self._engine_url)

        db_exists = _database_exists(
            engine_url=self._engine_url,
            backend=self._backend,
        )
        if must_exist and not db_exists:
            raise FileNotFoundError(f"Database does not exist at {self._engine_url}.")

        if cleanup_existing and self._backend == DatabaseBackend.DUCKDB:
            _cleanup_database_file(engine_url=self._engine_url)

        # In tests (where single_threaded=True): Disable preparing, cause constant
        # database recreations under a single connection cause prepared statements to
        # become invalid, leading to "cached plan must not change result type" errors.
        # Keep files readable by DuckDB 1.x when created or updated with DuckDB 2.x.
        connect_args: dict[str, Any] = (
            {"config": {"storage_compatibility_version": "v1.0.0"}}
            if self._backend == DatabaseBackend.DUCKDB
            else {}
        )
        if single_threaded and self._backend == DatabaseBackend.POSTGRESQL:
            connect_args["prepare_threshold"] = None

        if single_threaded:
            self._engine = create_engine(
                url=self._engine_url,
                poolclass=StaticPool,
                connect_args=connect_args,
            )
        else:
            engine_kwargs: dict[str, Any] = {
                "pool_size": 10,
                "max_overflow": 40,
                "connect_args": connect_args,
            }
            if self._backend == DatabaseBackend.POSTGRESQL:
                # A session can hold one Postgres connection open and idle across a long stretch.
                # A middlebox (e.g., firewalls, VPNs) can silently drop idle connections,
                # and the next statement will fail with "server closed the connection unexpectedly".
                # TCP keepalives keep the socket warm so the flow is never reaped.

                # Test a pooled connection before handing it out, so a dead one is never reused.
                engine_kwargs["pool_pre_ping"] = True
                engine_kwargs["connect_args"] = {
                    "keepalives": 1,  # Setting this explicitly so the intent is visible.
                    "keepalives_idle": 30,  # Send a probe after 30s of idleness.
                    "keepalives_interval": 10,  # 10s gap between probes once one goes unanswered.
                    "keepalives_count": 5,  # 5 unanswered probes declare the socket dead.
                }
            self._engine = create_engine(url=self._engine_url, **engine_kwargs)

        # For DuckDB, create_engine will create the database file if it does not exist.
        # For Postgres, we need to create the database.
        if self._backend == DatabaseBackend.POSTGRESQL:
            _set_up_postgres_schema(
                engine=self._engine,
                engine_url=self._engine_url,
                db_exists=db_exists,
                cleanup_existing=cleanup_existing,
                schema_setup=schema_setup,
            )
        else:
            _create_duckdb_schema(engine=self._engine, engine_url=self._engine_url)

    @contextmanager
    def session(self) -> Generator[Session, None, None]:
        """Create a short-lived database session. The session is autoclosed."""
        # Commit the persistent session before creating a short-lived session.
        # This prevents a foreign key constraint violation issue if the short-lived
        # session attempts a delete of an object referencing an object modified
        # in the persistent session.
        # TODO(Mihnea, 02/2026): Consider making this DuckDB specific,
        #  as this won't be a problem in Postgres.
        self._commit_persistent_session()

        session = Session(self._engine, close_resets_only=False)
        try:
            yield session

            if session.in_transaction():
                session.commit()

            # Commit the persistent session if it has an active transaction.
            # This ensures the session sees the latest data changes made by short-lived sessions.
            self._commit_persistent_session()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    @property
    def backend(self) -> DatabaseBackend:
        """Get the database backend type."""
        return self._backend

    def get_persistent_session(self) -> Session:
        """Get the persistent database session."""
        with self._persistent_session_lock:
            if self._persistent_session is None:
                self._persistent_session = Session(
                    self._engine, close_resets_only=False, expire_on_commit=True
                )
            return self._persistent_session

    def close(self) -> None:
        """Close the persistent session and dispose the engine."""
        with self._persistent_session_lock:
            if self._persistent_session is not None:
                try:
                    if self._persistent_session.in_transaction():
                        logging.debug(
                            "The persistent session is in transaction, committing before close."
                        )
                        self._persistent_session.commit()
                finally:
                    self._persistent_session.close()
                    self._persistent_session = None

        self._engine.dispose()

    def _commit_persistent_session(self) -> None:
        """Commit the persistent session if it has an active transaction.

        The persistent session is shared between the Python API and every thread that opens
        a short-lived session, and a SQLAlchemy Session is not thread-safe. Without the
        lock, two threads entering `session` at the same time both call `commit()` on the
        same session and SQLAlchemy raises IllegalStateChangeError. The lock is
        deliberately not held across the `yield` in `session`, so requests still run
        concurrently.

        The lock does not cover Python API code that uses the persistent session directly,
        so a Python API call made while `start_gui_background` serves requests can still
        race.
        TODO(Iunir, 08/2026): Stop sharing one session between the Python API and the
         threads serving requests, so that no locking is needed here.
        """
        with self._persistent_session_lock:
            persistent_session = self.get_persistent_session()
            if persistent_session.in_transaction():
                logging.debug("The persistent session is in transaction, committing changes.")
                persistent_session.commit()


@dataclass
class _ClientMode:
    """Holds whether the Python client uses a remote transport. The client then has no database."""

    remote: bool = False


# Global database engine instance instantiated lazily.
_engine: DatabaseEngine | None = None
_client_mode = _ClientMode()


def set_remote_client(remote: bool) -> None:
    """Block access to the database while the Python client uses a remote transport."""
    _client_mode.remote = remote


def get_engine() -> DatabaseEngine:
    """Get the database engine.

    If the engine does not exist yet, it is newly created with the default settings.

    Raises:
        NotImplementedError: If the Python client uses a remote transport.
    """
    global _engine  # noqa: PLW0603
    _check_local()
    if _engine is None:
        _engine = DatabaseEngine()
        atexit.register(close)
    return _engine


def set_engine(engine: DatabaseEngine) -> None:
    """Set the database engine."""
    global _engine  # noqa: PLW0603
    if _engine is not None:
        raise RuntimeError("Database engine is already set and cannot be changed.")
    _engine = engine
    atexit.register(close)


def connect(
    cleanup_existing: bool = False,
    must_exist: bool = False,
    db_file: str | None = None,
    db_url: str | None = None,
) -> None:
    """Set up the database connection.

    Helper function to set up the database engine. Supports both DuckDB (default)
    and PostgreSQL via the db_url parameter or LIGHTLY_STUDIO_DATABASE_URL env var.

    Args:
        cleanup_existing: If True, removes the existing database before use.
        must_exist: If True, raises FileNotFoundError when the database does not exist.
        db_file: Path to DuckDB file.
        db_url: Full database URL.

    Raises:
        ValueError: If both db_file and db_url are provided.
        NotImplementedError: If the Python client uses a remote transport.
    """
    _check_local()
    if db_file is not None and db_url is not None:
        raise ValueError("Cannot specify both db_file and db_url")

    if db_url is None and db_file is not None:
        db_url = f"duckdb:///{db_file}"

    engine = DatabaseEngine(
        engine_url=db_url,
        cleanup_existing=cleanup_existing,
        must_exist=must_exist,
    )
    set_engine(engine=engine)


def connect_without_migrations(db_url: str) -> None:
    """Set up the connection to a PostgreSQL database that a server owns.

    Does not create the database and does not apply migrations. The client can have
    fewer privileges than the server, and the server migrates the database.

    Args:
        db_url: Full PostgreSQL database URL.

    Raises:
        ValueError: If db_url is not a PostgreSQL URL.
        RuntimeError: If the schema of the database is not at the head revision of this
            package.
        NotImplementedError: If the Python client uses a remote transport.
    """
    _check_local()
    if _detect_backend_from_url(engine_url=db_url) != DatabaseBackend.POSTGRESQL:
        raise ValueError("Only a PostgreSQL database URL is supported.")
    engine = DatabaseEngine(engine_url=db_url, schema_setup=SchemaSetup.CHECK_HEAD)
    set_engine(engine=engine)


@contextmanager
def session() -> Generator[Session, None, None]:
    """Create a short-lived database session. The session is autoclosed."""
    _check_local()
    with get_engine().session() as session:
        yield session


def persistent_session() -> Session:
    """Create a persistent session."""
    _check_local()
    return get_engine().get_persistent_session()


def close() -> None:
    """Close the database engine and reset the global reference."""
    global _engine  # noqa: PLW0603
    if _engine is None:
        return
    _engine.close()
    _engine = None


def get_backend() -> DatabaseBackend:
    """Get the current database backend type."""
    return get_engine().backend


def get_session_backend(session: Session) -> DatabaseBackend:
    """Returns the database backend that `session` is bound to.

    Uses the bind of the session, not the global engine, so it is correct in tests with
    per-test engines.
    """
    return DatabaseBackend(session.get_bind().dialect.name)


def require_postgres_backend(session: Session) -> None:
    """Raise unless ``session`` is bound to a PostgreSQL backend.

    Some operations (dataset deep-copy and delete) are enterprise-only and are
    implemented with PostgreSQL-specific set-based SQL; they are not supported on
    DuckDB. The check uses the session's bind rather than the global engine so it
    is correct in tests, which run on per-test engines that are not registered
    globally.

    Raises:
        NotImplementedError: If the session is not bound to PostgreSQL.
    """
    backend = get_session_backend(session=session)
    if backend != DatabaseBackend.POSTGRESQL:
        raise NotImplementedError(
            "This operation is only supported on the PostgreSQL backend. "
            f"Current backend: {backend.value}."
        )


def _set_up_postgres_schema(
    engine: Engine,
    engine_url: str,
    db_exists: bool,
    cleanup_existing: bool,
    schema_setup: SchemaSetup,
) -> None:
    if schema_setup == SchemaSetup.CHECK_HEAD:
        try:
            db_migrations.ensure_database_at_head(engine=engine)
        except Exception:
            # The pool keeps the connection of the failed check open.
            engine.dispose()
            raise
        return
    _initialize_postgres_schema(
        engine=engine,
        engine_url=engine_url,
        db_exists=db_exists,
        cleanup_existing=cleanup_existing,
    )


def _initialize_postgres_schema(
    engine: Engine,
    engine_url: str,
    db_exists: bool,
    cleanup_existing: bool,
) -> None:
    """Create the database if needed, enable pgvector, and run Alembic migrations."""
    if not db_exists:
        sqlalchemy_utils.create_database(url=engine_url)
    with engine.connect() as conn:
        conn.execute(statement=text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()

    if cleanup_existing:
        SQLModel.metadata.drop_all(bind=engine)
        with engine.connect() as conn:
            conn.execute(statement=text("DROP TABLE IF EXISTS alembic_version"))
            conn.commit()
        logging.info("Dropped all tables in PostgreSQL database.")

    db_migrations.run_migrations(engine=engine, engine_url=engine_url)


def _create_duckdb_schema(engine: Engine, engine_url: str) -> None:
    """Create the DuckDB schema, raising a clear error if the file is locked elsewhere."""
    try:
        SQLModel.metadata.create_all(engine)
    except OperationalError as e:
        if isinstance(e.orig, duckdb.IOException) and "Could not set lock" in str(e.orig):
            raise RuntimeError(
                f"DuckDB database at {engine_url!r} is locked by another process. "
                "Close the other lightly_studio process, or set "
                "LIGHTLY_STUDIO_DATABASE_URL to point at a different database."
            ) from e
        raise


def _detect_backend_from_url(engine_url: str) -> DatabaseBackend:
    """Detect the database backend from the engine URL.

    Args:
        engine_url: The database engine URL.

    Returns:
        The detected DatabaseBackend.

    Raises:
        ValueError: If the URL scheme is not supported.
    """
    if engine_url.startswith("duckdb"):
        return DatabaseBackend.DUCKDB
    if engine_url.startswith("postgres"):
        return DatabaseBackend.POSTGRESQL
    raise ValueError(
        f"Unsupported database URL scheme: {engine_url}. "
        f"Supported schemes: duckdb://, postgresql://, postgres://"
    )


def _database_exists(engine_url: str, backend: DatabaseBackend) -> bool:
    """Check if the database exists.

    Args:
        engine_url: The database engine URL.
        backend: The database backend type.

    Returns:
        True if the database exists, False otherwise.
    """
    # `sqlalchemy_utils.database_exists` does not support DuckDB, the backend always
    # creates a new database.
    if backend == DatabaseBackend.DUCKDB:
        db_path = engine_url.replace("duckdb:///", "")
        if db_path == ":memory:":
            return True
        return Path(db_path).exists()
    return bool(sqlalchemy_utils.database_exists(engine_url))


def _cleanup_database_file(engine_url: str) -> None:
    """Delete database file if it exists.

    Args:
        engine_url: The database engine URL
    """
    db_file = Path(engine_url.replace("duckdb:///", ""))
    cleanup_paths = [
        db_file,
        db_file.with_name(f"{db_file.name}.wal"),
        db_file.with_name(f"{db_file.name}.tmp"),
    ]
    for path in cleanup_paths:
        if path.exists() and path.is_file():
            path.unlink()
            logging.info(f"Deleted existing database file: {path}")


def _session_dependency() -> Generator[Session, None, None]:
    """Session dependency for FastAPI routes.

    We need to convert the context manager to a generator.
    """
    with session() as sess:
        yield sess


SessionDep = Annotated[Session, Depends(_session_dependency)]


def _check_local() -> None:
    if _client_mode.remote:
        raise NotImplementedError("This is not supported with a remote connection yet.")
