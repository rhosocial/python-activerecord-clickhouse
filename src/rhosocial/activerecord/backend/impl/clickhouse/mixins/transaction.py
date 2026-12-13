# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/transaction.py
import logging
from typing import Dict, Optional, Tuple

from rhosocial.activerecord.backend.transaction import IsolationLevel


class ClickHouseTransactionMixin:
    """ClickHouse transaction common functionality."""
    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    _ISOLATION_LEVELS: Dict[IsolationLevel, str] = {
        IsolationLevel.READ_UNCOMMITTED: "READ UNCOMMITTED",
        IsolationLevel.READ_COMMITTED: "READ COMMITTED",
        IsolationLevel.REPEATABLE_READ: "REPEATABLE READ",
        IsolationLevel.SERIALIZABLE: "SERIALIZABLE",
    }

    @property
    def isolation_level(self) -> Optional[IsolationLevel]:
        """Get current transaction isolation level."""
        return self._isolation_level

    @isolation_level.setter
    def isolation_level(self, level: Optional[IsolationLevel]):
        """Set transaction isolation level.

        ClickHouse has no ACID transactions (``transaction()`` is a no-op), so
        no level can be requested: every ``IsolationLevel`` is refused by name
        through the core validator. A value that is not an ``IsolationLevel``
        keeps raising ``IsolationLevelError``.
        """
        from rhosocial.activerecord.backend.errors import UnsupportedIsolationLevelError
        from rhosocial.activerecord.backend.transaction import IsolationLevelError

        self.log(logging.DEBUG, f"Setting isolation level to {level}")
        if self.is_active:
            raise IsolationLevelError("Cannot change isolation level during active transaction")

        if level is not None and not isinstance(level, IsolationLevel):
            raise IsolationLevelError(f"Unsupported isolation level: {level}")

        validator = getattr(self, "_validate_isolation_level", None)
        if validator is not None:
            validator(level)
        elif level is not None:
            # A standalone mixin has no dialect to ask; refuse by the backend
            # name it is written for rather than accepting the level silently.
            raise UnsupportedIsolationLevelError(level.name, "ClickHouse")

        self._isolation_level = level
        self.log(logging.DEBUG, f"Isolation level set to {level}")

    def _build_set_isolation_sql(self, level: IsolationLevel) -> Tuple[str, tuple]:
        """Build SET TRANSACTION ISOLATION LEVEL SQL statement."""
        from rhosocial.activerecord.backend.transaction import IsolationLevelError

        level_str = self._ISOLATION_LEVELS.get(level)
        if not level_str:
            raise IsolationLevelError(f"Unsupported isolation level: {level}")
        return f"SET TRANSACTION ISOLATION LEVEL {level_str}", ()

    def supports_transaction_mode(self) -> bool:
        """ClickHouse does not support transactions."""
        return False

    # No isolation level can be requested: ClickHouse has no ACID
    # transactions, so ``transaction()`` is a no-op and a requested level
    # would be recorded and never applied. Every per-level switch answers
    # False; the inherited ``suggest_isolation_levels()`` therefore derives
    # the empty set and the manager refuses every level by name.
    def supports_isolation_level_read_uncommitted(self) -> bool:
        return False

    def supports_isolation_level_read_committed(self) -> bool:
        return False

    def supports_isolation_level_repeatable_read(self) -> bool:
        return False

    def supports_isolation_level_serializable(self) -> bool:
        return False

    def supports_isolation_level_snapshot(self) -> bool:
        return False

    def supports_isolation_level_in_begin(self) -> bool:
        return False

    def supports_read_only_transaction(self) -> bool:
        return False

    def supports_deferrable_transaction(self) -> bool:
        return False

    def supports_savepoint(self) -> bool:
        return False

    def supports_transaction_wait(self) -> bool:
        """ClickHouse has no ``WAIT`` / ``NO WAIT`` transaction clause.

        Measured on ClickHouse 26.7.3.19: ``BEGIN TRANSACTION`` is Code 48
        (NOT_IMPLEMENTED), ``SET TRANSACTION`` accepts only ``SNAPSHOT``, and
        both ``SET TRANSACTION WAIT`` and ``SET TRANSACTION NO WAIT`` are Code
        62. The probe is declared so the protocol stub cannot answer ``None``.
        """
        return False

    def _reject_wait_clause(self, expr) -> None:
        """Refuse a requested ``WAIT`` / ``NO WAIT`` spelling by name.

        The clause is refused before the blanket statement refusal so the
        error names the spelling that was asked for, never leaving a caller
        to read a rendered statement with the clause silently dropped.
        """
        from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

        params = expr.get_params()
        if params.get("wait") or params.get("no_wait"):
            feature = "WAIT" if params.get("wait") else "NO WAIT"
            raise UnsupportedFeatureError(
                self.name,
                f"transaction {feature}",
                f"ClickHouse does not support the {feature} transaction clause.",
            )

    def format_set_transaction_statement(self, expr) -> Tuple[str, tuple]:
        """ClickHouse does not support transactions."""
        from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

        self._reject_wait_clause(expr)
        raise UnsupportedFeatureError(
            self.name, "transactions",
            "ClickHouse does not support SET TRANSACTION."
        )

    def format_begin_transaction_statement(self, expr) -> Tuple[str, tuple]:
        """ClickHouse does not support transactions."""
        from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

        self._reject_wait_clause(expr)
        raise UnsupportedFeatureError(
            self.name, "transactions",
            "ClickHouse does not support START TRANSACTION."
        )
