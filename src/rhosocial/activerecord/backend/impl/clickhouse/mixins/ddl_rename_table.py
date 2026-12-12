# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/ddl_rename_table.py
from typing import TYPE_CHECKING, Tuple

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.impl.clickhouse.expression.statements import (
        ClickHouseRenameTableStatement,
    )


class ClickHouseRenameTableMixin:
    """ClickHouse RENAME TABLE support.

    ClickHouse spells multi-table renames as one statement:

        RENAME TABLE t1 TO t2 [, t3 TO t4, ...] [ON CLUSTER cluster]

    A multi-table rename is documented as non-atomic; the suggestion layer
    reports that window rather than claiming the pairs change together.
    """
    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_rename_table(self) -> bool:
        return True

    def supports_multi_table_rename(self) -> bool:
        return True

    def format_rename_table_statement(
        self,
        expr: "ClickHouseRenameTableStatement",
    ) -> Tuple[str, tuple]:
        """Format a ClickHouse ``RENAME TABLE ...`` statement."""
        expr.validate(strict=self.strict_validation)

        parts = ["RENAME TABLE"]
        pairs = []
        for old_name, new_name in expr.renames:
            pairs.append(
                f"{self.format_identifier(old_name)} TO {self.format_identifier(new_name)}"
            )
        parts.append(", ".join(pairs))
        on_cluster = getattr(expr, "on_cluster", None)
        if on_cluster:
            parts.append(f"ON CLUSTER {self.format_identifier(on_cluster)}")
        return " ".join(parts), ()
