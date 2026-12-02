# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/window.py


class ClickHouseWindowMixin:
    """ClickHouse window function support."""
    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_window_functions(self) -> bool:
        """Window functions are supported in ClickHouse."""
        return True

    def supports_window_frame_clause(self) -> bool:
        """Whether window frame clauses (ROWS/RANGE/GROUPS) are supported."""
        return True
