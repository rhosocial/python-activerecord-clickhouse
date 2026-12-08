# tests/rhosocial/activerecord_clickhouse_test/feature/backend/execute/connection/test_reconnect_guards_unit.py
"""Database-free tests for the ClickHouse reconnect, retry and lock guards.

The core helpers under test:

- ``ensure_reconnect_allowed`` refuses to replace a connection that an active
  transaction owns (``ConnectionLostError``);
- ``retry_allowed`` is the explicit ``retry_on_transient`` opt-in.

The ClickHouse policy adds two rules on top of the core helpers: a statement
is replayed only when it is read-only (the execution options say DQL), and
connect/disconnect/reconnect/ping are serialised by one re-entrant lock.
The fakes below model a session that died; no ClickHouse server is needed.
"""

import threading
from unittest.mock import MagicMock

import pytest

pytest.importorskip("clickhouse_connect")

from clickhouse_connect.driver.exceptions import Error as ClickHouseDriverError  # noqa: E402

from rhosocial.activerecord.backend.base import retry_allowed  # noqa: E402
from rhosocial.activerecord.backend.base.execution import ExecutionMixin  # noqa: E402
from rhosocial.activerecord.backend.errors import (  # noqa: E402
    ConnectionLostError,
    OperationalError,
    attach_diagnostics,
)
from rhosocial.activerecord.backend.impl.clickhouse.backend import (  # noqa: E402
    ClickHouseBackend,
)
from rhosocial.activerecord.backend.impl.clickhouse.config import (  # noqa: E402
    ClickHouseConnectionConfig,
)
from rhosocial.activerecord.backend.result import QueryResult  # noqa: E402


def _make_backend(**overrides) -> ClickHouseBackend:
    """Build a sync backend without opening a connection."""
    return ClickHouseBackend(
        connection_config=ClickHouseConnectionConfig(
            host="localhost", database="reconnect_guard_db", **overrides
        )
    )


def _transient_error() -> OperationalError:
    """A lost connection, as the ClickHouse mapper reports it."""
    return attach_diagnostics(
        OperationalError("Timeout exceeded while waiting for server response"),
        operation="execute",
        driver_code=159,
        backend="clickhouse",
        transient=True,
    )


class _DeadCursor:
    """Cursor whose every statement fails like a dead session."""

    def __init__(self, error: Exception):
        self.error = error
        self.closed = False

    def execute(self, *args, **kwargs):
        raise self.error

    def fetchone(self):
        raise self.error

    def close(self):
        self.closed = True


class _DeadConnection:
    """Connection that is no longer usable."""

    def __init__(self, error: Exception = None):
        self.error = error or ClickHouseDriverError("Connection reset by peer")
        self.closed = False

    def cursor(self):
        return _DeadCursor(self.error)

    def close(self):
        self.closed = True


class _LiveCursor:
    def __init__(self):
        self.closed = False

    def execute(self, *args, **kwargs):
        pass

    def fetchone(self):
        return None

    def close(self):
        self.closed = True


class _LiveConnection:
    def __init__(self):
        self.closed = False

    def cursor(self):
        return _LiveCursor()

    def close(self):
        self.closed = True


class _Manager:
    """Transaction manager double with an explicit active flag."""

    def __init__(self, is_active: bool = False):
        self.is_active = is_active
        self.rollback_calls = 0

    def rollback(self):
        self.rollback_calls += 1


class TestCursorReconnectGuard:
    """The pre-ping must never replace a transaction's connection."""

    def test_get_cursor_refuses_reconnect_inside_transaction(self):
        backend = _make_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend._get_cursor()

        # The dead connection is still installed: replacing it would split
        # the caller's transaction across two sessions.
        assert backend._connection is connection
        assert connection.closed is False

    def test_ping_refuses_reconnect_inside_transaction(self):
        backend = _make_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend.ping(reconnect=True)

        assert backend._connection is connection
        assert connection.closed is False

    def test_reconnect_refuses_inside_transaction(self):
        backend = _make_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend._reconnect()

        assert backend._connection is connection
        assert connection.closed is False

    def test_get_cursor_reconnects_when_idle(self):
        backend = _make_backend()
        backend._connection = _DeadConnection()
        live = _LiveConnection()

        def fake_reconnect():
            backend._connection = live
            return True

        backend._reconnect = fake_reconnect

        cursor = backend._get_cursor()

        assert isinstance(cursor, _LiveCursor)
        assert backend._connection is live


class TestConnectionLock:
    """connect/disconnect/reconnect/ping share one re-entrant lock."""

    def test_connection_lock_is_reentrant(self):
        backend = _make_backend()
        lock = backend._connection_lock

        assert lock.acquire(blocking=False)
        try:
            # Re-entrancy is what lets ping() call connect()/disconnect() and
            # _reconnect() while already holding the lock.
            assert lock.acquire(blocking=False)
            lock.release()
        finally:
            lock.release()

    def test_concurrent_connect_opens_one_connection(self, monkeypatch):
        backend = _make_backend()
        opened = []

        def fake_connect(**params):  # noqa: ARG001
            opened.append(params)
            return _LiveConnection()

        monkeypatch.setattr(
            "rhosocial.activerecord.backend.impl.clickhouse.backend.backend."
            "clickhouse_connect_dbapi_connect",
            fake_connect,
        )

        workers = 4
        barrier = threading.Barrier(workers)
        errors = []

        def worker():
            try:
                barrier.wait(timeout=10)
                backend.connect()
            except BaseException as exc:  # noqa: BLE001 - reported below
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)

        assert errors == []
        # Without the lock (and its early return) every thread opened its own
        # connection and all but the last were leaked.
        assert len(opened) == 1
        assert backend._connection is not None


class TestExecuteRetryPolicy:
    """Replaying a statement requires an opt-in AND a read-only statement."""

    def _install(self, monkeypatch, outcomes):
        calls = []

        def fake_execute(self, sql, params=None, *, options=None):  # noqa: ARG001
            calls.append(sql)
            outcome = outcomes[min(len(calls) - 1, len(outcomes) - 1)]
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        monkeypatch.setattr(ExecutionMixin, "execute", fake_execute)
        return calls

    def test_no_retry_by_default(self, monkeypatch):
        backend = _make_backend()
        backend._reconnect = MagicMock(return_value=True)
        error = _transient_error()
        calls = self._install(monkeypatch, [error])

        with pytest.raises(OperationalError) as info:
            backend.execute("SELECT 1", max_retries=2)

        assert info.value is error
        assert len(calls) == 1
        backend._reconnect.assert_not_called()

    @pytest.mark.parametrize(
        "sql",
        [
            "INSERT INTO t VALUES (1)",
            "CREATE TABLE t (id Int64) ENGINE = MergeTree() ORDER BY id",
            "ALTER TABLE t ADD COLUMN name String",
            "DROP TABLE t",
        ],
    )
    def test_write_is_never_retried_even_when_opted_in(self, monkeypatch, sql):
        backend = _make_backend(options={"retry_on_transient": True})
        backend._reconnect = MagicMock(return_value=True)
        error = _transient_error()
        calls = self._install(monkeypatch, [error])

        with pytest.raises(OperationalError) as info:
            backend.execute(sql, max_retries=2)

        assert info.value is error
        assert len(calls) == 1
        backend._reconnect.assert_not_called()

    def test_read_is_not_retried_without_the_opt_in(self, monkeypatch):
        backend = _make_backend()
        backend._reconnect = MagicMock(return_value=True)
        error = _transient_error()
        calls = self._install(monkeypatch, [error])

        with pytest.raises(OperationalError):
            backend.execute("SELECT 1", max_retries=2)

        assert len(calls) == 1
        backend._reconnect.assert_not_called()

    def test_read_retries_with_the_opt_in(self, monkeypatch):
        backend = _make_backend(options={"retry_on_transient": True})
        backend._reconnect = MagicMock(return_value=True)
        calls = self._install(
            monkeypatch,
            [_transient_error(), QueryResult(affected_rows=1, duration=0.0)],
        )

        result = backend.execute("SELECT 1", max_retries=1)

        assert result.affected_rows == 1
        assert len(calls) == 2
        backend._reconnect.assert_called_once()

    def test_retry_stops_when_reconnect_fails(self, monkeypatch):
        backend = _make_backend(options={"retry_on_transient": True})
        backend._reconnect = MagicMock(return_value=False)
        error = _transient_error()
        calls = self._install(monkeypatch, [error])

        with pytest.raises(OperationalError) as info:
            backend.execute("SELECT 1", max_retries=2)

        assert info.value is error
        assert len(calls) == 1


class TestConfigOptIn:
    """The opt-in travels through the constructor into the config options."""

    def test_constructor_options_reach_the_config(self):
        backend = ClickHouseBackend(
            host="localhost",
            database="reconnect_guard_db",
            options={"retry_on_transient": True},
        )

        assert retry_allowed(backend) is True
