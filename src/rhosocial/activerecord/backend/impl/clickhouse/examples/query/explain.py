"""
EXPLAIN and Query Plan analysis - ClickHouse.

This example demonstrates:
1. Using EXPLAIN to analyze query execution
2. Reading the plan text ClickHouse returns (a single ``explain`` column)
3. Interpreting the plan nodes carried by the typed result
"""

# ============================================================
# SECTION: Setup (necessary for execution, reference only)
# ============================================================
from rhosocial.activerecord.backend.expression.objects import Table, Index
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
import os
from rhosocial.activerecord.backend.impl.clickhouse.backend import ClickHouseBackend
from rhosocial.activerecord.backend.impl.clickhouse.config import ClickHouseConnectionConfig
from rhosocial.activerecord.backend.expression import (
    CreateTableStatement,
    InsertStatement,
    ValuesSource,
    QueryStatement,
    CreateIndexStatement,
    DropTableStatement,
)
from rhosocial.activerecord.backend.expression.value_types.parameter import Parameter
from rhosocial.activerecord.backend.expression.column_types.column import Column
from rhosocial.activerecord.backend.expression.statements import (
    ColumnDefinition,
    ColumnConstraint,
    ColumnPrimaryKeyConstraint, ColumnNotNullConstraint,
)
from rhosocial.activerecord.backend.expression.statements.explain import ExplainOptions
from rhosocial.activerecord.backend.expression.predicates import ComparisonPredicate

if __name__ == "__main__":
    config = ClickHouseConnectionConfig(
        host=os.getenv("CLICKHOUSE_HOST", "localhost"),
        port=int(os.getenv("CLICKHOUSE_PORT", 8123)),
        database=os.getenv("CLICKHOUSE_DATABASE", "test"),
        username=os.getenv("CLICKHOUSE_USER", "root"),
        password=os.getenv("CLICKHOUSE_PASSWORD", ""),
    )
    backend = ClickHouseBackend(connection_config=config)
    backend.connect()
    dialect = backend.dialect

    drop_table = DropTableStatement(dialect=dialect, table=Table(dialect, "users"), if_exists=True)
    sql, params = drop_table.to_sql()
    backend.execute(sql, params)

    create_table = CreateTableStatement(
        dialect=dialect,
        table=Table(dialect, "users"),
        columns=[
            ColumnDefinition(
                "id",
                "UInt32",
                constraints=[
                    ColumnConstraint(dialect, branch=ColumnPrimaryKeyConstraint(dialect)),
                    ColumnConstraint(dialect, branch=ColumnNotNullConstraint(dialect)),
                ],
            ),
            ColumnDefinition(
                "name",
                "String",
                constraints=[
                    ColumnConstraint(dialect, branch=ColumnNotNullConstraint(dialect)),
                ],
            ),
            ColumnDefinition("email", "String"),
        ],
        if_not_exists=True,
    )
    sql, params = create_table.to_sql()
    backend.execute(sql, params)

    # Create a skip index on email column
    create_index = CreateIndexStatement(
        dialect=dialect,
        index=Index(dialect, "idx_users_email"),
        table=Table(dialect, "users"),
        columns=["email"],
    )
    sql, params = create_index.to_sql()
    backend.execute(sql, params)

    users = [
        ("Alice", "alice@example.com"),
        ("Bob", "bob@example.com"),
        ("Charlie", "charlie@example.com"),
    ]
    for name, email in users:
        insert_expr = InsertStatement(
            dialect=dialect,
            into=Table(dialect, "users"),
            columns=["name", "email"],
            source=ValuesSource(dialect, [[Parameter(dialect, name), Parameter(dialect, email)]]),
        )
        sql, params = insert_expr.to_sql()
        backend.execute(sql, params)

    # ============================================================
    # SECTION: Business Logic (the pattern to learn)
    # ============================================================

    # 1. EXPLAIN for a simple query: ClickHouse returns the plan as text
    query1 = QueryStatement(
        dialect=dialect,
        select=[Column(dialect, "*")],
        from_=NamedRelationRef(dialect, Table(dialect, "users")),
        where=ComparisonPredicate(
            dialect,
            "=",
            Column(dialect, "name"),
            Parameter(dialect, "Alice"),
        ),
    )
    result = backend.explain(query1)
    print("1. EXPLAIN for query on 'name' column:")
    print(f"SQL: {result.sql}")
    print("Plan text (one entry per plan-node row):")
    for line in result.plan_lines:
        print(f"  {line}")
    print("Full server rows (one dict per row, as returned by the server):")
    for row in result.raw_rows:
        print(f"  {row}")

    # 2. plan_text joins every non-empty explain cell with newlines
    query2 = QueryStatement(
        dialect=dialect,
        select=[Column(dialect, "*")],
        from_=NamedRelationRef(dialect, Table(dialect, "users")),
        where=ComparisonPredicate(
            dialect,
            "=",
            Column(dialect, "email"),
            Parameter(dialect, "alice@example.com"),
        ),
    )
    result = backend.explain(query2)
    print("\n2. EXPLAIN for query on 'email' column:")
    print(f"SQL: {result.sql}")
    print(result.plan_text)

    # 3. EXPLAIN json=1 is returned as one opaque JSON document per row
    result = backend.explain(query2, ExplainOptions(format="JSON"))
    print("\n3. EXPLAIN json=1:")
    print(f"SQL: {result.sql}")
    print("JSON document (kept as text; parse it yourself if needed):")
    print(result.plan_text)

    # ============================================================
    # SECTION: Teardown (necessary for execution, reference only)
    # ============================================================
    drop_table = DropTableStatement(dialect=dialect, table=Table(dialect, "users"), if_exists=True)
    sql, params = drop_table.to_sql()
    backend.execute(sql, params)
    backend.disconnect()

    # ============================================================
    # SECTION: Summary
    # ============================================================
    # Key points:
    # 1. ClickHouse EXPLAIN shows execution plan without executing the query
    # 2. The plan arrives as text in a single 'explain' column; plan_lines and
    #    plan_text read it from the typed ClickHouseExplainResult
    # 3. raw_rows keeps the full server rows; json=1 is opaque JSON text, not
    #    MySQL-style structured columns
