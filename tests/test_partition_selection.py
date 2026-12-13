# tests/test_partition_selection.py
"""ClickHouse's explicit partition selection in DML statements.

ClickHouse has no partition clause on SELECT or INSERT: reads narrow with a
predicate on the partition key (or ``_partition_id``) and writes are routed by
the row's own value. Lightweight UPDATE/DELETE take ``IN PARTITION``, placed
after the table (DELETE) or after the SET assignments (UPDATE), and address
one partition by id.
"""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    DeleteStatement,
    InsertStatement,
    NumericColumn,
    Parameter,
    QueryStatement,
    UpdateStatement,
    ValuesSource,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.query_parts import PartitionSelection
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


def _dialect() -> ClickHouseDialect:
    return ClickHouseDialect((26, 7, 1))


def _table(dialect: ClickHouseDialect) -> Table:
    return Table(dialect, "events")


def _selection(dialect: ClickHouseDialect, name: str = "202601") -> PartitionSelection:
    return PartitionSelection(dialect, names=(name,))


class TestClickHousePartitionSelection:
    """``IN PARTITION ID`` on mutations, and nowhere else."""

    def test_delete_in_partition(self):
        dialect = _dialect()
        sql, params = DeleteStatement(
            dialect,
            tables=_table(dialect),
            where=NumericColumn(dialect, "id") == Parameter(dialect, 1),
            partition=_selection(dialect),
        ).to_sql()
        assert sql == "DELETE FROM `events` IN PARTITION ID '202601' WHERE `id` = %s"
        assert params == (1,)

    def test_update_places_clause_after_set(self):
        dialect = _dialect()
        sql, params = UpdateStatement(
            dialect,
            table=_table(dialect),
            assignments={"payload": Parameter(dialect, "x")},
            where=NumericColumn(dialect, "id") == Parameter(dialect, 1),
            partition=_selection(dialect),
        ).to_sql()
        assert (
            sql == "UPDATE `events` SET `payload` = %s IN PARTITION ID '202601' "
            "WHERE `id` = %s"
        )
        assert params == ("x", 1)

    def test_select_is_refused(self):
        dialect = _dialect()
        source = NamedRelationRef(dialect, _table(dialect), partition=_selection(dialect))
        with pytest.raises(UnsupportedFeatureError, match="PARTITION selection in SELECT"):
            QueryStatement(
                dialect, select=[NumericColumn(dialect, "id")], from_=source
            ).to_sql()

    def test_insert_is_refused(self):
        dialect = _dialect()
        with pytest.raises(UnsupportedFeatureError, match="PARTITION selection in INSERT"):
            InsertStatement(
                dialect,
                into=_table(dialect),
                source=ValuesSource(dialect, values_list=[[Parameter(dialect, 1)]]),
                partition=_selection(dialect),
            ).to_sql()

    def test_key_selection_is_refused(self):
        dialect = _dialect()
        selection = PartitionSelection(dialect, for_key=(Parameter(dialect, 1),))
        with pytest.raises(UnsupportedFeatureError, match="PARTITION FOR"):
            DeleteStatement(
                dialect, tables=_table(dialect), partition=selection
            ).to_sql()

    def test_subpartition_is_refused(self):
        dialect = _dialect()
        selection = PartitionSelection(dialect, names=("sp0",), subpartition=True)
        with pytest.raises(UnsupportedFeatureError, match="SUBPARTITION"):
            DeleteStatement(
                dialect, tables=_table(dialect), partition=selection
            ).to_sql()

    def test_exactly_one_partition_id(self):
        dialect = _dialect()
        selection = PartitionSelection(dialect, names=("202601", "202602"))
        with pytest.raises(UnsupportedFeatureError, match="multiple partitions in IN PARTITION"):
            DeleteStatement(
                dialect, tables=_table(dialect), partition=selection
            ).to_sql()

    def test_id_is_escaped(self):
        dialect = _dialect()
        sql, params = _selection(dialect, name="it's").to_sql()
        assert sql == "IN PARTITION ID 'it''s'"
        assert params == ()
