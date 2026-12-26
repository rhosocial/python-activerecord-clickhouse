# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/ddl/test_ttl_and_materialize.py
"""ClickHouse ALTER TABLE TTL and MATERIALIZE statements.

Pure-construction tests: no database connection is required.

References:
https://clickhouse.com/docs/sql-reference/statements/alter/ttl
https://clickhouse.com/docs/sql-reference/statements/alter/column
https://clickhouse.com/docs/sql-reference/statements/alter/skipping-index
"""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.column_types.column import Column
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.impl.clickhouse.expression import (
    ClickHouseMaterializeColumnStatement,
    ClickHouseMaterializeIndexStatement,
    ClickHouseModifyTTLStatement,
    ClickHouseRemoveTTLStatement,
    ClickHouseTTLExpression,
)
from rhosocial.activerecord.backend.impl.clickhouse.expression.ddl import (
    ClickHouseMaterializeColumnStatement as DDLMaterializeColumnStatement,
    ClickHouseMaterializeIndexStatement as DDLMaterializeIndexStatement,
    ClickHouseModifyConstraintStatement as DDLModifyConstraintStatement,
    ClickHouseModifyTTLStatement as DDLModifyTTLStatement,
    ClickHouseRemoveTTLStatement as DDLRemoveTTLStatement,
)


@pytest.fixture
def dialect():
    return ClickHouseDialect((26, 7, 0))


class TestDDLExports:
    def test_new_statements_exported_from_ddl(self):
        assert DDLModifyTTLStatement is ClickHouseModifyTTLStatement
        assert DDLRemoveTTLStatement is ClickHouseRemoveTTLStatement
        assert DDLMaterializeColumnStatement is ClickHouseMaterializeColumnStatement
        assert DDLMaterializeIndexStatement is ClickHouseMaterializeIndexStatement
        # Existing statement that must also be reachable from the migration DDL surface.
        assert DDLModifyConstraintStatement.__name__ == "ClickHouseModifyConstraintStatement"


class TestModifyTTL:
    def test_basic(self, dialect):
        ttl = ClickHouseTTLExpression(
            dialect, Column(dialect, "ts"), interval=30, unit="DAY"
        )
        sql, params = ClickHouseModifyTTLStatement(dialect, "events", ttl).to_sql()
        assert sql == "ALTER TABLE `events` MODIFY TTL `ts` + INTERVAL 30 DAY"
        assert params == ()

    def test_schema_and_on_cluster(self, dialect):
        ttl = ClickHouseTTLExpression(
            dialect, Column(dialect, "ts"), interval=3, unit="MONTH"
        )
        sql, params = ClickHouseModifyTTLStatement(
            dialect, "events", ttl, schema="db", on_cluster="cluster1"
        ).to_sql()
        assert sql == (
            "ALTER TABLE `db`.`events` ON CLUSTER `cluster1` MODIFY TTL `ts` + INTERVAL 3 MONTH"
        )
        assert params == ()

    def test_requires_expression_node(self, dialect):
        with pytest.raises(TypeError, match="expression node"):
            ClickHouseModifyTTLStatement(dialect, "events", "ts + INTERVAL 1 DAY").to_sql()

    def test_rejects_bind_params(self, dialect):
        from rhosocial.activerecord.backend.expression.value_types.parameter import Parameter
        from rhosocial.activerecord.backend.expression.predicates import ComparisonPredicate

        bound = ComparisonPredicate(
            dialect, "gt", Column(dialect, "ts"), Parameter(dialect, 1)
        )
        with pytest.raises(TypeError, match="no bind parameters"):
            ClickHouseModifyTTLStatement(dialect, "events", bound).to_sql()

    def test_empty_table_rejected(self, dialect):
        ttl = ClickHouseTTLExpression(
            dialect, Column(dialect, "ts"), interval=1, unit="DAY"
        )
        with pytest.raises(TypeError, match="non-empty table name"):
            ClickHouseModifyTTLStatement(dialect, " ", ttl).to_sql()


class TestRemoveTTL:
    def test_basic(self, dialect):
        sql, params = ClickHouseRemoveTTLStatement(dialect, "events").to_sql()
        assert sql == "ALTER TABLE `events` REMOVE TTL"
        assert params == ()

    def test_schema_and_on_cluster(self, dialect):
        sql, params = ClickHouseRemoveTTLStatement(
            dialect, "events", schema="db", on_cluster="cluster1"
        ).to_sql()
        assert sql == "ALTER TABLE `db`.`events` ON CLUSTER `cluster1` REMOVE TTL"
        assert params == ()

    def test_empty_table_rejected(self, dialect):
        with pytest.raises(TypeError, match="non-empty table name"):
            ClickHouseRemoveTTLStatement(dialect, "").to_sql()


class TestMaterializeColumn:
    def test_basic(self, dialect):
        sql, params = ClickHouseMaterializeColumnStatement(
            dialect, "events", "payload"
        ).to_sql()
        assert sql == "ALTER TABLE `events` MATERIALIZE COLUMN `payload`"
        assert params == ()

    def test_with_partition_id(self, dialect):
        sql, params = ClickHouseMaterializeColumnStatement(
            dialect, "events", "payload", partition_id="202601"
        ).to_sql()
        assert sql == (
            "ALTER TABLE `events` MATERIALIZE COLUMN `payload` IN PARTITION ID '202601'"
        )
        assert params == ()

    def test_schema_and_on_cluster(self, dialect):
        sql, params = ClickHouseMaterializeColumnStatement(
            dialect,
            "events",
            "payload",
            partition_id="202601",
            schema="db",
            on_cluster="cluster1",
        ).to_sql()
        assert sql == (
            "ALTER TABLE `db`.`events` ON CLUSTER `cluster1` "
            "MATERIALIZE COLUMN `payload` IN PARTITION ID '202601'"
        )
        assert params == ()

    def test_if_exists_refused(self, dialect):
        with pytest.raises(UnsupportedFeatureError) as excinfo:
            ClickHouseMaterializeColumnStatement(
                dialect, "events", "payload", if_exists=True
            ).to_sql()
        assert excinfo.value.feature_name == "MATERIALIZE COLUMN IF EXISTS"

    def test_empty_table_rejected(self, dialect):
        with pytest.raises(TypeError, match="non-empty table name"):
            ClickHouseMaterializeColumnStatement(dialect, "", "payload").to_sql()

    def test_empty_column_rejected(self, dialect):
        with pytest.raises(TypeError, match="non-empty column name"):
            ClickHouseMaterializeColumnStatement(dialect, "events", " ").to_sql()


class TestMaterializeIndex:
    def test_basic(self, dialect):
        sql, params = ClickHouseMaterializeIndexStatement(
            dialect, "events", "idx_payload"
        ).to_sql()
        assert sql == "ALTER TABLE `events` MATERIALIZE INDEX `idx_payload`"
        assert params == ()

    def test_if_exists(self, dialect):
        sql, params = ClickHouseMaterializeIndexStatement(
            dialect, "events", "idx_payload", if_exists=True
        ).to_sql()
        assert sql == "ALTER TABLE `events` MATERIALIZE INDEX IF EXISTS `idx_payload`"
        assert params == ()

    def test_with_partition_id(self, dialect):
        sql, params = ClickHouseMaterializeIndexStatement(
            dialect, "events", "idx_payload", partition_id="202601"
        ).to_sql()
        assert sql == (
            "ALTER TABLE `events` MATERIALIZE INDEX `idx_payload` IN PARTITION ID '202601'"
        )
        assert params == ()

    def test_schema_and_on_cluster(self, dialect):
        sql, params = ClickHouseMaterializeIndexStatement(
            dialect,
            "events",
            "idx_payload",
            partition_id="202601",
            schema="db",
            on_cluster="cluster1",
            if_exists=True,
        ).to_sql()
        assert sql == (
            "ALTER TABLE `db`.`events` ON CLUSTER `cluster1` "
            "MATERIALIZE INDEX IF EXISTS `idx_payload` IN PARTITION ID '202601'"
        )
        assert params == ()

    def test_empty_table_rejected(self, dialect):
        with pytest.raises(TypeError, match="non-empty table name"):
            ClickHouseMaterializeIndexStatement(dialect, " ", "idx").to_sql()

    def test_empty_name_rejected(self, dialect):
        with pytest.raises(TypeError, match="non-empty index name"):
            ClickHouseMaterializeIndexStatement(dialect, "events", "").to_sql()
