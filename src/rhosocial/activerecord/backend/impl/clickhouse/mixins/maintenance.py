# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/maintenance.py
from typing import TYPE_CHECKING, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.impl.clickhouse.expression.statements import (
        ClickHouseTableMaintenanceStatement,
    )


class ClickHouseMaintenanceMixin:
    """ClickHouse does not support the MySQL whole-table maintenance
    statement set (``ANALYZE`` / ``CHECK`` / ``CHECKSUM`` / ``REPAIR TABLE``).

    ClickHouse provides ``OPTIMIZE TABLE ... FINAL`` natively through the
    table-engine layer (see :class:`ClickHouseTableEngineMixin`), not this
    MySQL-style maintenance mixin. The MySQL ``NO_WRITE_TO_BINLOG`` modifier
    has no ClickHouse equivalent. All methods here fail fast; use
    ``SYSTEM`` commands or the table-engine OPTIMIZE path instead.
    """
    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_analyze_table(self) -> bool:
        return False

    def supports_check_table(self) -> bool:
        return False

    def supports_checksum_table(self) -> bool:
        return False

    def supports_optimize_table(self) -> bool:
        return False

    def supports_repair_table(self) -> bool:
        return False

    def format_table_maintenance_statement(
        self, expr: "ClickHouseTableMaintenanceStatement"
    ) -> Tuple[str, tuple]:
        raise UnsupportedFeatureError(
            self.name,
            "MySQL whole-table maintenance (ANALYZE/CHECK/CHECKSUM/REPAIR)",
            suggestion="Use ClickHouse OPTIMIZE TABLE ... FINAL or SYSTEM commands instead.",
        )
