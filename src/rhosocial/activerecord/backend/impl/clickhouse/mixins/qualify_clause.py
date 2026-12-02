# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/qualify_clause.py
"""ClickHouse's answer to the QUALIFY clause question.

The core splits this domain out of ``TemporalTableMixin`` into a module of its
own (``backend/dialect/mixins/qualify_clause_mixin.py``): QUALIFY is a query
clause and has nothing to do with system-versioned temporal tables, so the two
answered different questions under one name. The mixin that answers for
ClickHouse lives here too, for the same reason -- a capability group's name is
read from the module path, so the group this mixin contributes to is spelled
``clickhouse:qualify_clause`` (the domain it answers) instead of borrowing
``temporal`` from the generic ``TemporalTableMixin`` and mislabelling a query
clause as a temporal-table feature.
"""


class ClickHouseQualifyClauseMixin:
    """ClickHouse supports the QUALIFY clause."""
    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_qualify_clause(self) -> bool:
        """Whether QUALIFY clause is supported in ClickHouse."""
        return True
