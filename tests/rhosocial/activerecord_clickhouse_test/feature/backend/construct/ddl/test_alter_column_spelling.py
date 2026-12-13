# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/ddl/test_alter_column_spelling.py
"""The shared ``AlterColumnAction`` node versus ClickHouse's own spelling.

ClickHouse changes a column's type with ``MODIFY COLUMN name type``; the
SQL-standard ``ALTER COLUMN ... SET DATA TYPE`` is not its grammar (measured on
26.7: syntax error at ``SET``). The shared node carries only the new type, so
ClickHouse's formatter refuses it and ``supports_alter_column_type`` answers
False; the alter-table suggestion reaches the feature through
``ModifyColumnAction``.

Defaults use the dialect's own pair: ``ALTER COLUMN c DEFAULT expr`` and
``MODIFY COLUMN c REMOVE DEFAULT`` (measured on 26.7).
"""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    AlterColumnAction,
    AlterTableStatement,
    ColumnAlterOperation,
    ColumnDefinition,
    ModifyColumnAction,
)
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


def test_standard_type_change_is_refused():
    dialect = ClickHouseDialect()
    action = AlterColumnAction(
        dialect,
        "c",
        ColumnAlterOperation.SET_DATA_TYPE,
        new_value=IntegerType(dialect),
    )
    with pytest.raises(UnsupportedFeatureError):
        AlterTableStatement(dialect, Table(dialect, "t"), action).to_sql()


def test_modify_column_is_the_type_change_spelling():
    dialect = ClickHouseDialect()
    action = ModifyColumnAction(dialect, ColumnDefinition(dialect, "c", IntegerType(dialect)))
    sql, _ = AlterTableStatement(dialect, Table(dialect, "t"), action).to_sql()
    assert sql == "ALTER TABLE `t` MODIFY COLUMN `c` Int32"


def test_capability_probes_name_the_spellings():
    dialect = ClickHouseDialect()
    assert dialect.supports_alter_column_type() is False
    assert dialect.supports_alter_column_default() is True
    assert dialect.supports_modify_column() is True


def test_set_default_is_rendered():
    dialect = ClickHouseDialect()
    action = AlterColumnAction(
        dialect, "c", ColumnAlterOperation.SET_DEFAULT, new_value=7
    )
    sql, _ = AlterTableStatement(dialect, Table(dialect, "t"), action).to_sql()
    assert sql == "ALTER TABLE `t` ALTER COLUMN `c` DEFAULT 7"
