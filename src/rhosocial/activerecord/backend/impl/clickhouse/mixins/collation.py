# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/collation.py
from typing import TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.functions import CollateFunction


class ClickHouseCollationMixin:
    """ClickHouse collation validation."""
    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_column_collation(self) -> bool:
        """ClickHouse has no per-column collations.

        ``COLLATE`` in a column definition is parsed only for MySQL
        migration compatibility and is otherwise rejected with
        ``NOT_IMPLEMENTED`` unless ``compatibility_ignore_collation_in_create_table``
        is set; ``SHOW COLUMNS`` reports the collation as always ``NULL``.
        """
        return False

    def validate_collation_name(self, expr: "CollateFunction") -> bool:
        """One check: ClickHouse refuses COLLATE options."""
        if expr.collation_options:
            unsupported = ", ".join(sorted(expr.collation_options))
            raise UnsupportedFeatureError(self.name, f"COLLATE options: {unsupported}")
        from rhosocial.activerecord.backend.impl.clickhouse.collation import (
            validate_clickhouse_collation_name,
        )

        validate_clickhouse_collation_name(expr.collation_name, vars(self).get("version", None))
        return True

    def format_collation_name(self, expr: "CollateFunction") -> str:
        """Spell the validated ClickHouse collation name as written."""
        from rhosocial.activerecord.backend.impl.clickhouse.collation import (
            validate_clickhouse_collation_name,
        )

        return validate_clickhouse_collation_name(
            expr.collation_name, vars(self).get("version", None)
        )
