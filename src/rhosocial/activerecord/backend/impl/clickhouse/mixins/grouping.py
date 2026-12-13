# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/grouping.py


class ClickHouseGroupingMixin:
    """ClickHouse advanced grouping support."""
    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_rollup(self) -> bool:
        """ROLLUP is supported using WITH ROLLUP syntax."""
        return True

    def supports_cube(self) -> bool:
        """CUBE is supported using WITH CUBE syntax."""
        return True

    def supports_grouping_sets(self) -> bool:
        """GROUPING SETS is supported."""
        return True
