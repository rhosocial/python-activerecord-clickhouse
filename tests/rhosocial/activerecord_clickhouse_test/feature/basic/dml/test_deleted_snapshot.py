# tests/rhosocial/activerecord_clickhouse_test/feature/basic/dml/test_deleted_snapshot.py
"""Delete snapshots need a stable pre-read, which ClickHouse cannot provide.

ActiveRecord produces the snapshot by reading the full row before the DELETE
inside one transaction. ClickHouse has neither a transaction nor a row lock,
so the dialect answers ``NONE`` for the delete read-back and the write path
refuses ``keep_snapshot=True``. The shared contract cannot hold here, so it is
skipped as a whole rather than weakened test by test.
"""

import pytest
from rhosocial.activerecord.testsuite.feature.basic.dml.test_deleted_snapshot import *  # noqa: F401,F403

pytestmark = pytest.mark.skip(
    reason="ClickHouse has no transaction or row lock; a delete snapshot needs a stable pre-read"
)
