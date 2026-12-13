# docs/examples/ar-migration/01_partition_build.py
"""Offline example: declaring a partitioned table on ClickHouse.

ClickHouse has no declarative partition *strategy* to choose from. A partition is
declared inline on ``CREATE TABLE`` as a ``PARTITION BY <expr>`` storage clause,
so this example passes a real ``Column`` expression as a request key and renders
the clause via ``expr.to_sql()``. No connection and no ``ctx.apply()`` are
involved: the suggestion layer only answers the "how" question with expression
nodes.

Run with (from the repository root)::

    PYTHONPATH=src python docs/examples/ar-migration/01_partition_build.py
"""

from rhosocial.activerecord.backend.expression import Column
from rhosocial.activerecord.backend.expression.statements import PartitionByRangeClause
from rhosocial.activerecord.backend.suggestion import PartitionBuildRequest

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


def show(label, suggestion):
    """Render one decision: the expression nodes, or the decision's state."""
    operations = suggestion.operations
    if not operations:
        print(f"  {label}: {suggestion.status.value} / {suggestion.state.value}")
        return
    for expr in operations:
        print(f"  {label}: {expr.to_sql()[0]}")


def main():
    dialect = ClickHouseDialect()
    # The strategy is ignored by ClickHouse -- the expression is what matters.
    strategy = PartitionByRangeClause(dialect, [Column(dialect, "created_at")])

    print("== build: PARTITION BY <expr> ==")
    key = Column(dialect, "created_at")
    request = PartitionBuildRequest(strategy, keys=(key,))
    show("build", dialect.suggest_partition_build(request))

    print("\n== a request with no key expression is declined ==")
    show("build(empty)", dialect.suggest_partition_build(PartitionBuildRequest(strategy)))


if __name__ == "__main__":
    main()
