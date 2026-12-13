# docs/examples/ar-migration/02_partition_lifecycle.py
"""Offline example: ClickHouse partition lifecycle after the table exists.

ClickHouse has no ``ADD PARTITION`` -- a partition appears automatically the
first time a row lands in it, so ``suggest_partition_add`` answers ``absent``
("no action"). Maintenance is by the server-assigned partition id exposed in
``system.parts.partition_id``: ``DROP PARTITION ID`` for a single id, and a
chain of those for retention. There is no ``REORGANIZE``/``COALESCE`` verb, so
split and merge refuse and point at BUILD; removing partitioning in place is
refused and points at REBUILD.

Every call takes that operation's own request class; the table is a field and
the ids are ``names`` (single drop) or ``definitions`` (the explicit retention
list). Everything is rendered offline via ``expr.to_sql()`` -- no connection,
no ``ctx.apply()``.
"""

from rhosocial.activerecord.backend.expression import Column
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import PartitionByRangeClause
from rhosocial.activerecord.backend.suggestion import (
    PartitionAddRequest,
    PartitionDropRequest,
    PartitionMergeRequest,
    PartitionRemovePartitioningRequest,
    PartitionRetentionRequest,
    PartitionSplitRequest,
    PartitionTableDropRequest,
)

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


def show(label, suggestion):
    """Render one decision: the expression nodes, or the decision's state."""
    operations = suggestion.operations
    if not operations:
        alternatives = ", ".join(item.value for item in suggestion.alternatives)
        tail = f" -> {alternatives}" if alternatives else ""
        print(f"  {label}: {suggestion.status.value} / {suggestion.state.value}{tail}")
        return
    for expr in operations:
        print(f"  {label}: {expr.to_sql()[0]}")


def main():
    dialect = ClickHouseDialect()
    strategy = PartitionByRangeClause(dialect, [Column(dialect, "created_at")])

    print("== table drop: ClickHouse has no REMOVE PARTITIONING ==")
    show(
        "table_drop",
        dialect.suggest_partition_table_drop(
            PartitionTableDropRequest(strategy, table=Table(dialect, "visits"))
        ),
    )

    print("\n== add: a partition appears with its first row, so no ADD ==")
    show("add", dialect.suggest_partition_add(PartitionAddRequest(strategy, table="visits")))

    print("\n== drop one partition by server-assigned id ==")
    show(
        "drop",
        dialect.suggest_partition_drop(
            PartitionDropRequest(strategy, table="visits", names=("202601",))
        ),
    )

    print("\n== retention: drop an explicit list of ids, in order ==")
    show(
        "retention",
        dialect.suggest_partition_retention(
            PartitionRetentionRequest(strategy, table="visits", definitions=["202601", "202602"])
        ),
    )

    print("\n== retention with no explicit ids is conservative (no action) ==")
    show(
        "retention(without ids)",
        dialect.suggest_partition_retention(PartitionRetentionRequest(strategy, table="visits")),
    )

    print("\n== split / merge / remove_partitioning are unavailable ==")
    show(
        "remove_partitioning",
        dialect.suggest_partition_remove_partitioning(
            PartitionRemovePartitioningRequest(strategy, table="visits")
        ),
    )
    show(
        "split",
        dialect.suggest_partition_split(PartitionSplitRequest(strategy, table="visits")),
    )
    show(
        "merge",
        dialect.suggest_partition_merge(PartitionMergeRequest(strategy, table="visits")),
    )


if __name__ == "__main__":
    main()
