# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/upsert.py


class ClickHouseUpsertMixin:
    """ClickHouse upsert support check."""
    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_on_conflict_clause(self) -> bool:
        """Whether INSERT can carry an ON CONFLICT style clause."""
        return False

    def supports_on_conflict_target(self) -> bool:
        return False

    def supports_on_conflict_do_nothing(self) -> bool:
        return False

    def supports_on_conflict_do_update(self) -> bool:
        return False

    def supports_on_conflict_update_where(self) -> bool:
        return False

    def supports_multiple_on_conflict_clauses(self) -> bool:
        return False
