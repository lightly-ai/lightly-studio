# TODO(Michal, 09/2025): Add tests for:
# - DatabaseEngine
# - session
# - persistent_session

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import pytest
import sqlalchemy_utils
import sqlmodel
from pytest_mock import MockerFixture
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from lightly_studio import ImageDataset
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.database import db_manager, db_migrations
from lightly_studio.database.db_manager import (
    DatabaseBackend,
    DatabaseEngine,
    _detect_backend_from_url,
)
from lightly_studio.models.collection import CollectionTable
from lightly_studio.resolvers import image_resolver
from tests.helpers_resolvers import (
    create_collection,
    create_image,
)


@pytest.fixture
def patch_engine_singleton(mocker: MockerFixture) -> None:
    """Patch the _engine variable to None before each test.

    This simulates a fresh load of the module.
    """
    mocker.patch.object(db_manager, "_engine", new=None)


@pytest.mark.parametrize("single_threaded", [False, True])
def test_database_engine__creates_duckdb_1x_storage(tmp_path: Path, single_threaded: bool) -> None:
    """New databases retain the v1.0.0 storage format when reopened and written."""
    db_file = tmp_path / "compatible.db"
    for _ in range(2):
        engine = DatabaseEngine(engine_url=f"duckdb:///{db_file}", single_threaded=single_threaded)
        try:
            with engine.session() as session:
                create_collection(session=session)
        finally:
            engine.close()

        # The DuckDB header stores the v1.0.0 format as little-endian version 64.
        with db_file.open("rb") as file:
            header = file.read(20)
        assert header[8:12] == b"DUCK"
        assert int.from_bytes(header[12:20], byteorder="little") == 64


def test_get_engine__default(
    mocker: MockerFixture,
    patch_engine_singleton: None,  # noqa ARG001
) -> None:
    """Test get_engine and set_engine functions."""
    # Mock the class DatabaseEngine to avoid creating a real database file in the
    # current working directory.
    mock_engine_class = mocker.patch.object(db_manager, "DatabaseEngine", spec_set=DatabaseEngine)
    mock_engine = mock_engine_class.return_value

    # Act
    engine = db_manager.get_engine()

    # Assert
    assert engine is mock_engine
    mock_engine_class.assert_called_once_with()

    # Get the engine again, should return the same instance.
    engine2 = db_manager.get_engine()
    assert engine2 is mock_engine


def test_set_engine__file_db(
    tmp_path: Path,
    patch_engine_singleton: None,  # noqa ARG001
) -> None:
    """Test set_engine function."""
    engine_url = f"duckdb:///{tmp_path / 'test.db'}"
    engine = DatabaseEngine(engine_url=engine_url, single_threaded=True)
    db_manager.set_engine(engine=engine)

    fetched_engine = db_manager.get_engine()
    assert fetched_engine is engine
    assert fetched_engine._engine_url == engine_url


def test_set_engine__memory_db(
    patch_engine_singleton: None,  # noqa ARG001
) -> None:
    """Test set_engine function."""
    engine_url = "duckdb:///:memory:"
    engine = DatabaseEngine(engine_url=engine_url, single_threaded=True)
    db_manager.set_engine(engine=engine)

    fetched_engine = db_manager.get_engine()
    assert fetched_engine is engine
    assert fetched_engine._engine_url == engine_url


def test_set_engine__raises_if_already_set(
    patch_engine_singleton: None,  # noqa ARG001
) -> None:
    """Test set_engine raises if the engine is already set."""
    engine_url = "duckdb:///:memory:"
    db_manager.set_engine(engine=DatabaseEngine(engine_url=engine_url, single_threaded=True))
    with pytest.raises(
        RuntimeError, match=r"Database engine is already set and cannot be changed."
    ):
        db_manager.set_engine(
            engine=DatabaseEngine(engine_url="duckdb:///:memory:", single_threaded=True)
        )


def test_connect(
    tmp_path: Path,
    patch_engine_singleton: None,  # noqa ARG001
) -> None:
    """Test connect function with a file database."""
    db_file = tmp_path / "test.db"
    db_manager.connect(db_file=str(db_file), cleanup_existing=True)

    engine = db_manager.get_engine()
    assert engine._engine_url == f"duckdb:///{db_file}"

    # Cannot connect again, should raise.
    with pytest.raises(
        RuntimeError, match=r"Database engine is already set and cannot be changed."
    ):
        db_manager.connect(db_file=str(db_file), cleanup_existing=True)


def test_connect__db_file_none(
    mocker: MockerFixture,
    patch_engine_singleton: None,  # noqa ARG001
) -> None:
    """Test connect function with db_file=None."""
    # Mock the class DatabaseEngine to avoid creating a real database file in the
    # current working directory.
    mock_engine_class = mocker.patch.object(db_manager, "DatabaseEngine", spec_set=DatabaseEngine)
    mock_engine = mock_engine_class.return_value

    db_manager.connect(db_file=None, cleanup_existing=True)

    engine = db_manager.get_engine()
    assert engine is mock_engine
    mock_engine_class.assert_called_once_with(
        engine_url=None,
        cleanup_existing=True,
        must_exist=False,
    )


def test_session_data_consistency(mocker: MockerFixture, tmp_path: Path) -> None:
    """Test that verifies data consistency across persistent and short-lived database sessions.

    This test ensures that:
     Data created in one session is visible in subsequent sessions.
     Session management doesn't cause data loss or inconsistency.
    """
    # Patch the db_manager to use a custom test database.
    mocker.patch.object(
        db_manager,
        "get_engine",
        return_value=db_manager.DatabaseEngine(f"duckdb:///{tmp_path}/test.db"),
    )
    # Arrange: Create initial dataset and sample using short-lived database session.
    with db_manager.session() as session:
        collection_id = create_collection(
            session=session, collection_name="test_session_dataset"
        ).collection_id
        create_image(
            session=session,
            collection_id=collection_id,
            file_path_abs="image.png",
        )
        # Session commits automatically when exiting the context manager

    dataset = ImageDataset.load(name="test_session_dataset")

    # Verify the Dataset API can see the data created via database session.
    # It uses the persistent session.
    samples = dataset.query().to_list()
    assert len(samples) == 1
    assert samples[0].file_path_abs == "image.png"

    # Create another sample and verify cross-session data visibility
    with db_manager.session() as session:
        create_image(
            session=session,
            collection_id=dataset.collection_id,
            file_path_abs="image2.png",
        )
        samples_from_resolver = image_resolver.get_all_by_collection_id(
            session=session, collection_id=dataset.collection_id
        ).samples
        assert len(samples_from_resolver) == 2

    # Verify the Dataset API can see data created in the previous session
    samples = dataset.query().order_by(OrderByField(ImageSampleField.file_path_abs).asc()).to_list()
    assert len(samples) == 2
    assert samples[0].file_path_abs == "image.png"
    assert samples[1].file_path_abs == "image2.png"


def test_session__persistent_session_commits_are_serialized(
    tmp_path: Path,
    postgres_url: str | None,
    mocker: MockerFixture,
) -> None:
    """Test that concurrent session() callers never commit the persistent session at once.

    A SQLAlchemy Session is not thread-safe. FastAPI runs the sync session dependency on
    Starlette's threadpool and three async media routes call session() on the event loop
    thread, so many threads enter session() concurrently and each commits the one shared
    persistent session. Unserialized, that raises IllegalStateChangeError.
    """
    db_url = postgres_url or f"duckdb:///{tmp_path / 'concurrency.db'}"
    # A pooled engine, not single_threaded: StaticPool hands the same connection to every
    # session, so it cannot reproduce concurrent access.
    engine = DatabaseEngine(engine_url=db_url)
    persistent_session = engine.get_persistent_session()
    original_commit = persistent_session.commit

    counter_lock = threading.Lock()
    commits_in_flight = 0
    max_commits_in_flight = 0

    def tracked_commit() -> None:
        nonlocal commits_in_flight, max_commits_in_flight
        with counter_lock:
            commits_in_flight += 1
            max_commits_in_flight = max(max_commits_in_flight, commits_in_flight)
        # Widen the window so an unserialized commit is guaranteed to overlap.
        time.sleep(0.01)
        try:
            original_commit()
        finally:
            with counter_lock:
                commits_in_flight -= 1

    # Force the commit branch. Otherwise the first caller ends the transaction and every
    # later caller skips the commit, closing the window under test.
    mocker.patch.object(persistent_session, "in_transaction", return_value=True)
    mocker.patch.object(persistent_session, "commit", tracked_commit)

    def read_in_session() -> None:
        with engine.session() as session:
            session.exec(sqlmodel.select(CollectionTable)).all()

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(read_in_session) for _ in range(24)]
            for future in futures:
                future.result()
    finally:
        engine.close()

    assert max_commits_in_flight == 1


def test_get_persistent_session__concurrent_threads_share_one_session(
    tmp_path: Path,
    postgres_url: str | None,
) -> None:
    """Test that concurrent first-time callers all receive the same persistent session.

    The lazy initialization is a check-then-set: unserialized, two threads can each build
    a Session and one is silently dropped while it still holds a pool connection.
    """
    db_url = postgres_url or f"duckdb:///{tmp_path / 'lazy_init.db'}"
    engine = DatabaseEngine(engine_url=db_url)
    thread_count = 8
    all_threads_ready = threading.Barrier(parties=thread_count)

    def get_persistent_session() -> Session:
        # Line the threads up so they race the lazy initialization.
        all_threads_ready.wait()
        return engine.get_persistent_session()

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as pool:
            futures = [pool.submit(get_persistent_session) for _ in range(thread_count)]
            sessions = [future.result() for future in futures]
    finally:
        engine.close()

    assert all(session is sessions[0] for session in sessions)


def test_close__removes_wal_and_allows_reconnect(
    tmp_path: Path,
    patch_engine_singleton: None,  # noqa ARG001
) -> None:
    """Test close removes WAL file and allows reconnecting to the database."""
    db_file = tmp_path / "test_close.db"
    db_manager.connect(db_file=str(db_file), cleanup_existing=True)

    with db_manager.session() as session:
        collection_id = create_collection(session=session).collection_id
        create_image(session=session, collection_id=collection_id, file_path_abs="image.png")

    wal_path = db_file.with_name(f"{db_file.name}.wal")

    db_manager.close()

    assert not wal_path.exists()

    db_manager.connect(db_file=str(db_file), cleanup_existing=False)
    db_manager.close()


def test_database_engine__duckdb_lock_conflict_raises_clear_error(
    tmp_path: Path,
    mocker: MockerFixture,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    """Test that a DuckDB lock conflict (another process has the file open) fails clearly."""
    lock_error = duckdb.IOException(
        f'Could not set lock on file "{tmp_path / "locked.db"}": '
        "Conflicting lock is held in /usr/bin/python (PID 1234) by user someone."
    )
    mocker.patch(
        "lightly_studio.database.db_manager.SQLModel.metadata.create_all",
        side_effect=OperationalError(statement="statement", params={}, orig=lock_error),
    )

    with pytest.raises(RuntimeError, match=r"locked by another process"):
        DatabaseEngine(engine_url=f"duckdb:///{tmp_path / 'locked.db'}", single_threaded=True)


def test_database_engine__duckdb_non_lock_operational_error_propagates(
    tmp_path: Path,
    mocker: MockerFixture,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    """Test that a non-lock OperationalError from DuckDB is not swallowed or rewritten."""
    other_error = duckdb.IOException("Disk full")
    mocker.patch(
        "lightly_studio.database.db_manager.SQLModel.metadata.create_all",
        side_effect=OperationalError(statement="statement", params={}, orig=other_error),
    )

    with pytest.raises(OperationalError, match=r"Disk full"):
        DatabaseEngine(engine_url=f"duckdb:///{tmp_path / 'other.db'}", single_threaded=True)


def test_duckdb_io_exception__is_operational_error() -> None:
    """Regression guard: _create_duckdb_schema's lock detection assumes this holds."""
    assert issubclass(duckdb.IOException, duckdb.OperationalError)


def test_detect_backend_from_url() -> None:
    """Test backend detection for DuckDB URLs."""
    assert _detect_backend_from_url("duckdb:///test.db") == DatabaseBackend.DUCKDB
    assert (
        _detect_backend_from_url("postgresql://user:pass@localhost/db")
        == DatabaseBackend.POSTGRESQL
    )
    assert (
        _detect_backend_from_url("postgres://user:pass@localhost/db") == DatabaseBackend.POSTGRESQL
    )
    with pytest.raises(ValueError, match=r"Unsupported database URL scheme"):
        _detect_backend_from_url("mysql://localhost/db")


def test_database_engine__from_env_var(
    tmp_path: Path,
    mocker: MockerFixture,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    env_url = f"duckdb:///{tmp_path / 'env_test.db'}"
    mocker.patch.object(db_manager, "LIGHTLY_STUDIO_DATABASE_URL", env_url)

    engine = DatabaseEngine(single_threaded=True)
    assert engine._engine_url == env_url


def test_database_engine__explicit_url_over_env(
    tmp_path: Path,
    mocker: MockerFixture,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    env_url = f"duckdb:///{tmp_path / 'env_test.db'}"
    mocker.patch.object(db_manager, "LIGHTLY_STUDIO_DATABASE_URL", env_url)

    explicit_url = f"duckdb:///{tmp_path / 'explicit.db'}"
    engine = DatabaseEngine(engine_url=explicit_url, single_threaded=True)
    assert engine._engine_url == explicit_url


def test_connect__with_engine_url(
    tmp_path: Path,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    engine_url = f"duckdb:///{tmp_path / 'test.db'}"
    db_manager.connect(db_url=engine_url)

    engine = db_manager.get_engine()
    assert engine._engine_url == engine_url
    db_manager.close()


def test_connect__db_file_and_db_url_raises(
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    with pytest.raises(ValueError, match=r"Cannot specify both db_file and db_url"):
        db_manager.connect(db_file="test.db", db_url="duckdb:///other.db")


def test_connect__must_exist(
    tmp_path: Path,
    postgres_url: str | None,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    """Test that must_exist=True rejects a database that does not exist yet."""
    if postgres_url is not None:
        # Testcontainers always create the database for Postgres, change the db name.
        db_url = postgres_url + "_nonexistent"
    else:
        db_url = f"duckdb:///{tmp_path / 'duck.db'}"

    # The DB does not exist yet, should raise.
    with pytest.raises(FileNotFoundError, match="Database does not exist"):
        db_manager.connect(db_url=db_url, must_exist=True)

    # must_exist=False should succeed and create the DB.
    db_manager.connect(db_url=db_url, must_exist=False)
    db_manager.close()

    # Now that the DB exists, must_exist=True should succeed.
    db_manager.connect(db_url=db_url, must_exist=True)
    db_manager.close()


def test_connect__cleanup_existing(
    tmp_path: Path,
    postgres_url: str | None,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    db_url = postgres_url or f"duckdb:///{tmp_path / 'test.db'}"

    # Create a collection
    db_manager.connect(db_url=db_url, cleanup_existing=False)
    with db_manager.session() as session:
        create_collection(session=session, collection_name="test_cleanup")
    db_manager.close()

    # Reconnect with cleanup_existing=False, collection should still be there.
    db_manager.connect(db_url=db_url, cleanup_existing=False)
    with db_manager.session() as session:
        collections = session.exec(sqlmodel.select(CollectionTable)).all()
        assert len(collections) == 1
    db_manager.close()

    # Reconnect with cleanup_existing=True, collection should be gone.
    db_manager.connect(db_url=db_url, cleanup_existing=True)
    with db_manager.session() as session:
        collections = session.exec(sqlmodel.select(CollectionTable)).all()
        assert len(collections) == 0
    db_manager.close()


def test_connect_without_migrations__checks_head(
    mocker: MockerFixture,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    create_engine_mock = mocker.patch.object(db_manager, "create_engine")
    mocker.patch.object(db_manager, "_database_exists", return_value=True)
    initialize_mock = mocker.patch.object(db_manager, "_initialize_postgres_schema")
    ensure_at_head_mock = mocker.patch.object(db_migrations, "ensure_database_at_head")

    db_manager.connect_without_migrations(db_url="postgresql://user:pass@host:5432/db")

    ensure_at_head_mock.assert_called_once_with(engine=create_engine_mock.return_value)
    initialize_mock.assert_not_called()
    assert db_manager._engine is not None


def test_connect_without_migrations__disposes_engine_on_failure(
    mocker: MockerFixture,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    create_engine_mock = mocker.patch.object(db_manager, "create_engine")
    mocker.patch.object(db_manager, "_database_exists", return_value=True)
    mocker.patch.object(
        db_migrations, "ensure_database_at_head", side_effect=RuntimeError("Schema mismatch")
    )

    with pytest.raises(RuntimeError, match=r"^Schema mismatch$"):
        db_manager.connect_without_migrations(db_url="postgresql://user:pass@host:5432/db")

    create_engine_mock.return_value.dispose.assert_called_once_with()
    assert db_manager._engine is None


def test_connect_without_migrations__duckdb_url(
    mocker: MockerFixture,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    create_engine_mock = mocker.patch.object(db_manager, "create_engine")

    with pytest.raises(ValueError, match=r"^Only a PostgreSQL database URL is supported\.$"):
        db_manager.connect_without_migrations(db_url="duckdb:///lightly_studio.db")

    create_engine_mock.assert_not_called()


@pytest.mark.postgres_only
@pytest.mark.usefixtures("_postgres_engine")
def test_connect_without_migrations__postgres_at_head(
    mocker: MockerFixture,
    postgres_url: str | None,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    assert postgres_url is not None
    run_migrations_spy = mocker.spy(db_migrations, "run_migrations")

    db_manager.connect_without_migrations(db_url=postgres_url)
    try:
        with db_manager.session() as session:
            session.exec(sqlmodel.select(CollectionTable)).all()
    finally:
        db_manager.close()

    run_migrations_spy.assert_not_called()


@pytest.mark.postgres_only
@pytest.mark.usefixtures("_postgres_engine")
def test_connect_without_migrations__postgres_other_revision(
    mocker: MockerFixture,
    postgres_url: str | None,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    assert postgres_url is not None
    database_revision = db_migrations.get_head_revision()
    mocker.patch.object(db_migrations, "get_head_revision", return_value="5d1c7e9a3b42")

    with pytest.raises(
        RuntimeError,
        match=rf"the database has schema revision {database_revision}, .* has 5d1c7e9a3b42\.",
    ):
        db_manager.connect_without_migrations(db_url=postgres_url)
    assert db_manager._engine is None


@pytest.mark.postgres_only
def test_connect_without_migrations__postgres_without_schema(
    postgres_url: str | None,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    assert postgres_url is not None
    empty_db_url = postgres_url + "_without_schema"
    sqlalchemy_utils.create_database(url=empty_db_url)
    try:
        with pytest.raises(RuntimeError, match=r"The database has no LightlyStudio schema\."):
            db_manager.connect_without_migrations(db_url=empty_db_url)
    finally:
        sqlalchemy_utils.drop_database(url=empty_db_url)


def test_database_engine__postgres_sets_keepalive_and_pool_options(
    mocker: MockerFixture,
) -> None:
    create_engine_mock = mocker.patch.object(db_manager, "create_engine")
    mocker.patch.object(db_manager, "_database_exists", return_value=True)
    mocker.patch.object(db_manager, "_initialize_postgres_schema")

    DatabaseEngine(engine_url="postgresql://user:pass@host:5432/db")

    kwargs = create_engine_mock.call_args.kwargs
    assert kwargs["pool_pre_ping"] is True
    assert kwargs["connect_args"] == {
        "keepalives": 1,
        "keepalives_idle": 30,
        "keepalives_interval": 10,
        "keepalives_count": 5,
    }


def test_database_engine__duckdb_omits_postgres_pool_options(
    mocker: MockerFixture,
    tmp_path: Path,
) -> None:
    create_engine_mock = mocker.patch.object(db_manager, "create_engine")
    mocker.patch.object(db_manager, "_create_duckdb_schema")

    DatabaseEngine(engine_url=f"duckdb:///{tmp_path / 'test.db'}")

    kwargs = create_engine_mock.call_args.kwargs
    assert "prepare_threshold" not in kwargs["connect_args"]
    assert not any(key.startswith("keepalives") for key in kwargs["connect_args"])
    assert "pool_pre_ping" not in kwargs


@pytest.mark.postgres_only
def test_database_engine__postgres_pool_options_applied_on_real_engine(
    postgres_url: str | None,
) -> None:
    assert postgres_url is not None
    engine = DatabaseEngine(engine_url=postgres_url)
    try:
        assert engine._engine.pool._pre_ping is True
        # No pool recycle (-1): a forced reconnect would re-auth as an expired temp role.
        assert engine._engine.pool._recycle == -1
    finally:
        engine.close()


def test_get_backend(
    tmp_path: Path,
    patch_engine_singleton: None,  # noqa: ARG001
) -> None:
    engine_url = f"duckdb:///{tmp_path / 'test.db'}"
    db_manager.connect(db_url=engine_url)

    assert db_manager.get_backend() == DatabaseBackend.DUCKDB
    db_manager.close()


def test_get_session_backend(tmp_path: Path) -> None:
    engine = DatabaseEngine(engine_url=f"duckdb:///{tmp_path / 'test.db'}")
    try:
        with engine.session() as session:
            assert db_manager.get_session_backend(session=session) == DatabaseBackend.DUCKDB
    finally:
        engine.close()


@pytest.mark.parametrize(
    "access", [db_manager.get_engine, db_manager.persistent_session, db_manager.connect]
)
def test_set_remote_client__blocks_database(
    mocker: MockerFixture, access: Callable[[], object]
) -> None:
    mocker.patch.object(db_manager._client_mode, "remote", False)
    db_manager.set_remote_client(remote=True)

    with pytest.raises(NotImplementedError, match="remote connection"):
        access()
    with pytest.raises(NotImplementedError, match="remote connection"), db_manager.session():
        pass
