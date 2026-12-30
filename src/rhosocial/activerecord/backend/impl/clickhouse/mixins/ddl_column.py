# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/ddl_column.py
from enum import Enum
from typing import TYPE_CHECKING, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.bases import BaseExpression

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements.ddl_alter import (
        AddColumnAction,
        AlterColumnAction,
        DropTableConstraintAction,
    )
    from rhosocial.activerecord.backend.impl.clickhouse.expression.operators import (
        ClickHouseAddColumnAction,
    )


class ClickHouseDDLColumnMixin:
    """ClickHouse DDL column action formatting."""
    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_add_column_if_not_exists(self) -> bool:
        """True: ``ADD COLUMN [IF NOT EXISTS] name ...``.

        Official reference, ``ALTER TABLE ... COLUMN`` (ADD COLUMN):
        https://clickhouse.com/docs/sql-reference/statements/alter/column
        """
        return True

    def supports_drop_column_if_exists(self) -> bool:
        """True: ``DROP COLUMN [IF EXISTS] name``.

        Official reference, ``ALTER TABLE ... COLUMN`` (DROP COLUMN):
        https://clickhouse.com/docs/sql-reference/statements/alter/column
        """
        return True

    def supports_drop_constraint_if_exists(self) -> bool:
        """True: ``DROP CONSTRAINT IF EXISTS`` is accepted and is a silent no-op
        when the constraint is absent.

        The official reference spells the clause itself -- ``ALTER TABLE
        [db].name [ON CLUSTER cluster] DROP CONSTRAINT [IF EXISTS]
        constraint_name`` -- on the ALTER TABLE ... CONSTRAINT page:
        https://clickhouse.com/docs/sql-reference/statements/alter/constraint

        ClickHouse 26.7.3.19 (official create), measured on the instance
        ``tests/config/clickhouse_scenarios.yaml`` names ``clickhouse_http``
        (``127.0.0.1:18682``, database ``test_db``)::

            ALTER TABLE probe_t DROP CONSTRAINT nope
            -> Code: 36. DB::Exception: Wrong constraint name.
               Cannot find constraint `nope` to drop. (BAD_ARGUMENTS)

            ALTER TABLE probe_t DROP CONSTRAINT IF EXISTS nope
            -- accepted; system.constraints unchanged, no result set, no error

        So on this backend the ``IF EXISTS`` form is **the** idempotent path,
        exactly as it is on MariaDB, PostgreSQL and SQL Server. The plain form
        is a real error, so catching Code 36 instead of spelling ``IF EXISTS``
        would be both worse and less portable -- MySQL has no
        ``DROP CONSTRAINT IF EXISTS`` at all and fails at the parser (1064).

        Declared here (and in this package) rather than left to core's
        ``DDLColumnMixin`` default of ``False``: that default is shared with the
        dummy dialect and is exactly the kind of value that can move silently.

        Core formats the clause itself, as of its ``4875ea3b`` fix (before it,
        core read this probe but never spelled the two words, and this module
        carried an override to add them; that override is gone -- keeping it
        now splices a second ``IF EXISTS`` and produces
        ``DROP CONSTRAINT IF EXISTS IF EXISTS <name>``).

        Only CHECK and ASSUME can be named here -- they are the only kinds that
        exist. The primary key is not a constraint and cannot be dropped by
        name; see
        :meth:`ClickHouseConstraintMixin.supports_drop_constraint`.
        """
        return True

    def format_drop_table_constraint_action(self, expr: "DropTableConstraintAction") -> Tuple[str, tuple]:
        """Refuse a kind-based drop; ClickHouse drops a constraint by name.

        There is exactly one ``DROP`` spelling for a constraint here --
        ``ALTER TABLE [db.]name [ON CLUSTER cluster] DROP CONSTRAINT
        [IF EXISTS] constraint_name``, the official page the switch above
        quotes. ClickHouse has no ``DROP PRIMARY KEY`` / ``DROP UNIQUE
        (<cols>)`` / ``DROP FOREIGN KEY (<cols>)``: those thirds are the
        ``Expected one of: CHECK, ASSUME`` Code 62 the constraint mixin
        records, and the primary key is an engine parameter rather than a
        constraint. A constraint is reached again only by the name
        ``system.constraints`` keys it by, so a declaration is not an
        address on this backend even when it names the one kind that exists.

        Which of the two addresses an action names is decided by core's
        :meth:`ConstraintMixin._resolve_drop_constraint_address`, not by a
        preference local to this formatter, so one action cannot mean different
        constraints in different dialects:

        * a name alone -- or a declaration that repeats it -- is a **name**
          address and formats ``DROP CONSTRAINT [IF EXISTS] <name>``. The
          declaration adds no second address when its name equals
          ``constraint_name``; it merely confirms it.
        * a declaration alone is a **kind** address, and because
          ``supports_drop_constraint_by_kind()`` stays ``False`` here (rather
          than being left to core's default), core refuses it with
          ``UnsupportedFeatureError`` naming ``DROP CONSTRAINT by kind``.
        * a name beside a declaration that carries a different name, or none,
          is an **ambiguous address**: the two disagree, and core refuses it
          with ``UnsupportedFeatureError`` naming ``DROP CONSTRAINT address``
          instead of picking one.
        * neither is a ``ValueError`` from the resolver.

        Nothing here is spelled for the kind branch: ClickHouse has exactly one
        constraint-drop grammar, so a kind address is a gap this mixin must
        state rather than a statement it can format. The ``"kind"`` check after
        the resolver is therefore unreachable while the probe above stays
        ``False``, and it exists so an override that flips the probe fails
        loudly here instead of silently delegating a name form.

        The name form is not re-spelled: it delegates to core, which formats
        ``DROP CONSTRAINT [IF EXISTS] <name>`` and gates ``IF EXISTS`` on
        ``supports_drop_constraint_if_exists`` (asserted in
        ``test_constraint_capabilities`` as the guard against splicing a
        second ``IF EXISTS``).

        Args:
            expr: The action carrying a name, a declaration, or both.

        Returns:
            The core name-form ``(sql, params)`` tuple when the resolved address
            is the name.

        Raises:
            NotImplementedError: When the resolved address is the declaration's
                kind -- a spelling this mixin does not have.
            UnsupportedFeatureError: From the resolver, when the action is
                declaration-only (``DROP CONSTRAINT by kind``) or carries an
                ambiguous pair of addresses (``DROP CONSTRAINT address``).
            ValueError: From the resolver, when neither address is given.
        """
        address = self._resolve_drop_constraint_address(expr)
        if address != "name":
            raise NotImplementedError(
                f"{self.name} drops a constraint by name only; "
                f"_resolve_drop_constraint_address answered {address!r}, which "
                f"this mixin has no spelling for."
            )
        return super().format_drop_table_constraint_action(expr)

    def supports_generated_columns(self) -> bool:
        """Whether generated columns are supported (alias for protocol)."""
        return False

    def format_add_column_action(self, expr: "AddColumnAction") -> Tuple[str, tuple]:
        column_sql, column_params = self.format_column_definition(expr.column)
        parts = []
        if expr.if_not_exists is True:
            parts.append("ADD COLUMN IF NOT EXISTS")
        else:
            parts.append("ADD COLUMN")
        parts.append(column_sql)
        # The core AddColumnAction carries no position field, so there is
        # nothing here to place. ClickHouse's ``AFTER <column>`` arrives through
        # ``ClickHouseAddColumnAction.after``, which has its own entry below.
        return " ".join(parts), column_params

    def format_clickhouse_add_column_action(
        self, expr: "ClickHouseAddColumnAction"
    ) -> Tuple[str, tuple]:
        """``ADD COLUMN ... AFTER <column>`` — the ClickHouse position clause.

        ClickHouse places a new column with ``AFTER <name>`` (also ``FIRST``);
        no other backend has the clause, which is why it lives on the derived
        node and gets its own entry rather than being probed for on the core
        action. ``after=None`` formats exactly what the core entry formats, so
        the clause is a position the caller asked for and nothing else.

        The name is a bare identifier, not a value: ``format_identifier`` quotes
        it (backticks) and warns on a reserved word rather than emitting SQL the
        server would refuse. Documented on
        ``https://clickhouse.com/docs/sql-reference/statements/alter/column``.
        """
        sql, params = self.format_add_column_action(expr)
        if expr.after is not None:
            sql = f"{sql} AFTER {self.format_identifier(expr.after)}"
        return sql, params

    def format_alter_column_action(self, expr: "AlterColumnAction") -> Tuple[str, tuple]:
        """Format ALTER TABLE ... ALTER/MODIFY COLUMN for a default change.

        ClickHouse has no ``SET DEFAULT`` / ``DROP DEFAULT`` action. What it has,
        per ``https://clickhouse.com/docs/reference/statements/alter/column`` and
        measured on 26.7.3.19:

        =====================================  ==========================================
        intent                                  ClickHouse
        =====================================  ==========================================
        set a default expression                ``ALTER COLUMN c [TYPE] DEFAULT expr``
        remove a default expression             ``MODIFY COLUMN c REMOVE DEFAULT``
        =====================================  ==========================================

        The MySQL spellings this used to emit are both rejected. Quoting the
        server, for ``ALTER TABLE t ALTER COLUMN a SET DEFAULT 5``::

            Code: 62. DB::Exception: Syntax error: failed at position 45 (SET):
            SET DEFAULT 5. Expected one of: token sequence, Dot, token, REMOVE,
            MODIFY SETTING, RESET SETTING, ADD ENUM VALUES, NULL, NOT, DEFAULT,
            MATERIALIZED, EPHEMERAL, ALIAS, AUTO_INCREMENT, TTL, PRIMARY KEY,
            COMMENT, CODEC, TYPE. (SYNTAX_ERROR)

        ``DEFAULT`` is on that list and ``SET`` is not, so the keyword ``SET`` is
        the whole difference; and for ``ALTER TABLE t ALTER COLUMN a DROP
        DEFAULT`` the same error names no ``DROP`` at all — removing a property
        is ``MODIFY COLUMN ... REMOVE``, which the reference page lists for
        ``DEFAULT``, ``ALIAS``, ``MATERIALIZED``, ``CODEC``, ``COMMENT``, ``TTL``
        and ``SETTINGS``.

        Note that ClickHouse does require a literal default expression here, so
        the value is inlined rather than parameterised.
        """
        # ``operation`` accepts the enum or its raw spelling; which one it
        # is is a type question, so it is asked with isinstance rather than
        # probed for a ``value`` attribute (the core formatter reads it the
        # same way).
        operation = (
            expr.operation.value if isinstance(expr.operation, Enum) else str(expr.operation)
        )
        col_name = self.format_identifier(expr.column_name)

        if operation == "DROP DEFAULT":
            return f"MODIFY COLUMN {col_name} REMOVE DEFAULT", ()

        if operation == "SET DEFAULT":
            new_value = expr.new_value
            if isinstance(new_value, str):
                escaped = self.escape_sql_string(new_value)
                return f"ALTER COLUMN {col_name} DEFAULT '{escaped}'", ()
            if isinstance(new_value, bool):
                return f"ALTER COLUMN {col_name} DEFAULT {1 if new_value else 0}", ()
            if new_value is None:
                raise ValueError("SET DEFAULT requires a default value")
            if isinstance(new_value, (int, float)):
                return f"ALTER COLUMN {col_name} DEFAULT {new_value}", ()
            if isinstance(new_value, BaseExpression):
                value_sql, value_params = new_value.to_sql()
                return f"ALTER COLUMN {col_name} DEFAULT {value_sql}", tuple(value_params)
            return f"ALTER COLUMN {col_name} DEFAULT {new_value}", ()

        if operation == "SET DATA TYPE":
            raise UnsupportedFeatureError(
                self.name,
                "ALTER COLUMN SET DATA TYPE",
                "ClickHouse spells a type change as MODIFY COLUMN with the "
                "column definition; ALTER COLUMN ... SET DATA TYPE is not "
                "ClickHouse grammar. The alter-table suggestion emits "
                "MODIFY COLUMN from the full declaration.",
            )

        return super().format_alter_column_action(expr)
