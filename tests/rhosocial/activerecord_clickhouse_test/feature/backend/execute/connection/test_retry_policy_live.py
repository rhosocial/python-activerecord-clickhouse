# tests/rhosocial/activerecord_clickhouse_test/feature/backend/execute/connection/test_retry_policy_live.py
"""Live regression: a failed INSERT is never replayed by the retry loop.

ClickHouse has no transactions, so a statement that dies mid-flight may
already have written blocks. Replaying it duplicates them -- an
``INSERT ... SELECT`` killed mid-flight was observed executing three times and
leaving millions of duplicate rows. The server is asked to kill the statement
with ``max_execution_time``; the retry loop must run it exactly once, both by
default and with the ``retry_on_transient`` opt-in (writes are never replayed).
"""

import uuid

import pytest

pytest.importorskip("clickhouse_connect")

import support.clickhouse  # noqa: E402

from rhosocial.activerecord.backend.errors import OperationalError  # noqa: E402
from rhosocial.activerecord.backend.impl.clickhouse.backend import (  # noqa: E402
    ClickHouseBackend,
)
from rhosocial.activerecord.backend.impl.clickhouse.config import (  # noqa: E402
    ClickHouseConnectionConfig,
)


def _make_backend(**config_overrides) -> ClickHouseBackend:
    scenario_name = next(iter(support.clickhouse.SCENARIO_MAP))
    server = support.clickhouse.SCENARIO_MAP[scenario_name]
    return ClickHouseBackend(
        connection_config=ClickHouseConnectionConfig(
            **server, database="test_db", **config_overrides
        )
    )


@pytest.fixture
def live_backend():
    backend = _make_backend()
    backend.connect()
    backend.introspect_and_adapt()
    yield backend
    backend.disconnect()


def _run_killed_insert(backend: ClickHouseBackend) -> int:
    """Run one INSERT that the server aborts mid-flight; return attempt count."""
    table = f"test_retry_insert_{uuid.uuid4().hex[:8]}"
    backend.execute(f"DROP TABLE IF EXISTS {table}")
    backend.execute(f"CREATE TABLE {table} (number UInt64) ENGINE = MergeTree ORDER BY number")

    attempts = []
    original = backend._execute_query

    def counting(cursor, sql, params):
        attempts.append(sql)
        return original(cursor, sql, params)

    backend._execute_query = counting
    try:
        with pytest.raises(OperationalError) as info:
            backend.execute(
                f"INSERT INTO {table} SELECT number FROM numbers(100000000) "
                f"SETTINGS max_execution_time = 0.2",
                max_retries=2,
            )
        # The statement really was killed mid-flight, not rejected up front.
        assert info.value.transient is True
        insert_attempts = len(attempts)

        row = backend.execute(f"SELECT count() AS c, uniqExact(number) AS u FROM {table}").data[0]
        count, distinct = row["c"], row["u"]
        assert count > 0, "the killed INSERT wrote nothing; the replay check is vacuous"
        assert count == distinct, "a replay duplicated rows"
        return insert_attempts
    finally:
        backend._execute_query = original
        backend.execute(f"DROP TABLE IF EXISTS {table}")


class TestKilledInsertIsNotReplayed:
    def test_not_replayed_by_default(self, live_backend):
        assert _run_killed_insert(live_backend) == 1

    def test_not_replayed_even_when_opted_in(self, live_backend):
        live_backend.config.options["retry_on_transient"] = True
        try:
            assert _run_killed_insert(live_backend) == 1
        finally:
            live_backend.config.options.pop("retry_on_transient", None)
