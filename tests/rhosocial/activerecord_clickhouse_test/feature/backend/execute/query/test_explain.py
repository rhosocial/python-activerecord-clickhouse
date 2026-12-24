# tests/rhosocial/activerecord_clickhouse_test/feature/backend/execute/query/test_explain.py
"""
Integration tests for ClickHouseBackend.explain().

These tests require a real ClickHouse connection configured via clickhouse_scenarios.yaml.
The tests create a temporary table, run EXPLAIN, and verify the typed result objects.
"""

import pytest
from pydantic import ValidationError

from rhosocial.activerecord.backend.explain import SyncExplainBackendProtocol
from rhosocial.activerecord.backend.expression import (
    AllColumnsWildcard,
    BaseExpression,
    QueryStatement,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.expression.statements import ExplainOptions
from rhosocial.activerecord.backend.impl.clickhouse.backend import ClickHouseBackend
from rhosocial.activerecord.backend.impl.clickhouse.config import ClickHouseConnectionConfig
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.impl.clickhouse.explain import (
    ClickHouseExplainResult,
    ClickHouseExplainRow,
)

# Columns MySQL's tabular EXPLAIN exposes; ClickHouse plan text has none of them.
_MYSQL_EXPLAIN_COLUMNS = (
    "id",
    "select_type",
    "table",
    "partitions",
    "type",
    "possible_keys",
    "key",
    "key_len",
    "ref",
    "rows",
    "filtered",
    "extra",
)


def _explain_query(dialect) -> QueryStatement:
    """A typed SELECT over the fixture table, built only from expression nodes."""
    return QueryStatement(
        dialect,
        select=[AllColumnsWildcard(dialect)],
        from_=NamedRelationRef(dialect, Table(dialect, "explain_orders")),
    )


def _has_unregistered_node(node, seen=None) -> bool:
    """Whether the tree holds a node excluded from the artifact registry.

    Escape-hatch nodes that embed caller-vouched SQL text opt out of the
    registry; a typed query must not contain any of them.
    """
    if seen is None:
        seen = set()
    if id(node) in seen:
        return False
    seen.add(id(node))
    if not type(node).REGISTER_BY_DEFAULT:
        return True
    for value in vars(node).values():
        children = value if isinstance(value, (list, tuple)) else (value,)
        for child in children:
            if isinstance(child, BaseExpression) and _has_unregistered_node(child, seen):
                return True
    return False


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="function")
def indexed_backend(clickhouse_backend_single):
    """Sync backend with a small ClickHouse-native test table."""
    backend = clickhouse_backend_single
    backend.execute("DROP TABLE IF EXISTS explain_orders")
    backend.execute("""
        CREATE TABLE explain_orders (
            id UInt32,
            status String,
            amount Decimal(10, 2)
        ) ENGINE = MergeTree()
        ORDER BY id
    """)
    backend.execute(
        "INSERT INTO explain_orders (id, status, amount) VALUES (%s, %s, %s)",
        (1, "pending", 10.00),
    )
    backend.execute(
        "INSERT INTO explain_orders (id, status, amount) VALUES (%s, %s, %s)",
        (2, "shipped", 20.00),
    )
    backend.execute(
        "INSERT INTO explain_orders (id, status, amount) VALUES (%s, %s, %s)",
        (3, "pending", 30.00),
    )
    backend.execute(
        "INSERT INTO explain_orders (id, status, amount) VALUES (%s, %s, %s)",
        (4, "delivered", 40.00),
    )
    yield backend
    try:
        backend.execute("DROP TABLE IF EXISTS explain_orders")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Protocol checking
# ---------------------------------------------------------------------------


class TestExplainProtocol:
    def test_sync_backend_implements_protocol(self, clickhouse_backend_single):
        assert isinstance(clickhouse_backend_single, SyncExplainBackendProtocol)


# ---------------------------------------------------------------------------
# Offline rendering (no ClickHouse server required)
# ---------------------------------------------------------------------------


class TestExplainQueryNode:
    def test_typed_query_renders_without_escape_hatch(self):
        dialect = ClickHouseDialect()
        expr = _explain_query(dialect)

        sql, params = expr.to_sql()

        assert sql == "SELECT * FROM `explain_orders`"
        assert params == ()
        assert not _has_unregistered_node(expr)


# ---------------------------------------------------------------------------
# Offline result parsing (no ClickHouse server required)
# ---------------------------------------------------------------------------


def _offline_backend() -> ClickHouseBackend:
    """An unconnected backend: result parsing needs no server."""
    return ClickHouseBackend(connection_config=ClickHouseConnectionConfig(database="test"))


class TestExplainResultParsing:
    """Parse EXPLAIN rows offline: the shape is plan text, not MySQL columns."""

    def test_default_text_row_becomes_typed(self):
        backend = _offline_backend()
        raw = [{"explain": "ReadFromMergeTree (explain_orders)"}]
        result = backend._parse_explain_result(raw, "EXPLAIN SELECT 1", 0.0)

        assert isinstance(result, ClickHouseExplainResult)
        assert len(result.rows) == 1
        assert isinstance(result.rows[0], ClickHouseExplainRow)
        assert result.rows[0].explain == "ReadFromMergeTree (explain_orders)"
        assert result.plan_lines == ["ReadFromMergeTree (explain_orders)"]
        assert result.plan_text == "ReadFromMergeTree (explain_orders)"
        assert result.raw_rows == raw

    def test_empty_result_has_no_rows_and_empty_plan(self):
        result = _offline_backend()._parse_explain_result([], "EXPLAIN SELECT 1", 0.0)

        assert result.rows == []
        assert result.plan_lines == []
        assert result.plan_text == ""

    def test_unexpected_column_shape_raises(self):
        """EXPLAIN ESTIMATE (or a MySQL-style row) is a different schema."""
        backend = _offline_backend()
        with pytest.raises(ValidationError):
            backend._parse_explain_result(
                [{"database": "test", "table": "t", "parts": 1, "rows": 3}],
                "EXPLAIN ESTIMATE SELECT 1",
                0.0,
            )

    def test_json_document_is_kept_opaque(self):
        """json=1 arrives as text in the same column; it is not parsed here."""
        payload = '{"Plan": {"Node Type": "ReadFromMergeTree"}}'
        result = _offline_backend()._parse_explain_result(
            [{"explain": payload}], "EXPLAIN json=1 SELECT 1", 0.0
        )

        assert result.plan_lines == [payload]
        assert result.plan_text == payload

    def test_query_tree_multiline_cell_is_kept_verbatim(self):
        tree = "QUERY TREE\n  Select\n    ReadFromMergeTree"
        result = _offline_backend()._parse_explain_result(
            [{"explain": tree}], "EXPLAIN QUERY TREE SELECT 1", 0.0
        )

        assert result.plan_text == tree


# ---------------------------------------------------------------------------
# Sync explain – basic structure
# ---------------------------------------------------------------------------


class TestSyncExplainBasic:
    def test_explain_returns_clickhouse_explain_result(self, indexed_backend):
        dialect = indexed_backend.dialect
        expr = _explain_query(dialect)
        result = indexed_backend.explain(expr)
        assert isinstance(result, ClickHouseExplainResult)

    def test_result_has_rows(self, indexed_backend):
        dialect = indexed_backend.dialect
        expr = _explain_query(dialect)
        result = indexed_backend.explain(expr)
        assert len(result.rows) > 0

    def test_result_row_type(self, indexed_backend):
        dialect = indexed_backend.dialect
        expr = _explain_query(dialect)
        result = indexed_backend.explain(expr)
        for row in result.rows:
            assert isinstance(row, ClickHouseExplainRow)

    def test_result_has_sql(self, indexed_backend):
        dialect = indexed_backend.dialect
        expr = _explain_query(dialect)
        result = indexed_backend.explain(expr)
        assert "explain_orders" in result.sql.lower()
        assert result.sql.upper().startswith("EXPLAIN")

    def test_result_has_duration(self, indexed_backend):
        dialect = indexed_backend.dialect
        expr = _explain_query(dialect)
        result = indexed_backend.explain(expr)
        assert result.duration >= 0.0

    def test_result_has_raw_rows(self, indexed_backend):
        dialect = indexed_backend.dialect
        expr = _explain_query(dialect)
        result = indexed_backend.explain(expr)
        assert isinstance(result.raw_rows, list)
        assert len(result.raw_rows) == len(result.rows)

    def test_rows_carry_the_plan_text(self, indexed_backend):
        """Every typed row carries ClickHouse's ``explain`` cell."""
        dialect = indexed_backend.dialect
        expr = _explain_query(dialect)
        result = indexed_backend.explain(expr)
        assert result.plan_lines
        assert all(isinstance(line, str) and line for line in result.plan_lines)
        assert result.plan_text.strip()
        # No row is a MySQL-shaped all-None leftover: every row has its cell.
        assert all(row.explain is not None for row in result.rows)

    def test_rows_expose_no_mysql_columns(self, indexed_backend):
        """ClickHouse rows are plan text, not MySQL access-path columns."""
        dialect = indexed_backend.dialect
        expr = _explain_query(dialect)
        result = indexed_backend.explain(expr)
        assert set(ClickHouseExplainRow.model_fields) == {"explain"}
        for legacy in _MYSQL_EXPLAIN_COLUMNS:
            assert not hasattr(result.rows[0], legacy), legacy


# ---------------------------------------------------------------------------
# ClickHouse-specific EXPLAIN variants
# ---------------------------------------------------------------------------


class TestExplainVariants:
    def test_explain_analyze(self, indexed_backend):
        """EXPLAIN ANALYZE returns the plan text with a runtime header."""
        dialect = indexed_backend.dialect
        if not dialect.supports_explain_analyze():
            pytest.skip("ClickHouse version does not support EXPLAIN ANALYZE")
        expr = _explain_query(dialect)
        result = indexed_backend.explain(expr, ExplainOptions(analyze=True))
        assert isinstance(result, ClickHouseExplainResult)
        assert result.sql.upper().startswith("EXPLAIN ANALYZE")
        assert len(result.raw_rows) > 0
        assert result.plan_lines
        assert all(row.explain is not None for row in result.rows)

    def test_explain_pipeline(self, indexed_backend):
        """EXPLAIN PIPELINE rows are read through raw fetch_all, not the formatter.

        The dialect's formatter never emits the ClickHouse-only ``PIPELINE``
        keyword, so the raw statement is executed directly and its rows stay
        untyped dictionaries (the typed result type describes plan text only).
        """
        rows = indexed_backend.fetch_all("EXPLAIN PIPELINE SELECT * FROM explain_orders")
        assert isinstance(rows, list)
        assert len(rows) > 0
        assert any(
            isinstance(row, dict) and "explain" in row for row in rows
        ), "EXPLAIN PIPELINE exposes a single explain column"
