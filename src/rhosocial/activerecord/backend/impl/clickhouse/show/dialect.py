# src/rhosocial/activerecord/backend/impl/clickhouse/show/dialect.py
"""
ClickHouse SHOW command dialect mixin.

This module provides the ClickHouse-specific SQL generation for SHOW commands.
It implements the format_show_* methods that are called by the expression classes.

The mixin is added to ClickHouseDialect to provide SHOW command support.
All methods follow the pattern:
- Accept an expression parameter
- Read the node's declared fields and format them
- Return (sql, params) tuple

Nine of these are ClickHouse statements and produce SQL:
``SHOW CREATE TABLE``, ``SHOW CREATE VIEW``, ``SHOW [FULL] TABLES``,
``SHOW DATABASES``, ``SHOW [FULL] COLUMNS``, ``SHOW INDEX``,
``SHOW PROCESSLIST``, ``SHOW ENGINES`` and ``SHOW GRANTS`` (all nine verified
against the 26.7.3.19 scenario server; the ``SHOW`` reference page at
https://clickhouse.com/docs/reference/statements/show documents each).
The rest of the MySQL ``SHOW`` set is ClickHouse's to not have; each raises
``UnsupportedFeatureError`` naming the ClickHouse replacement, so no method
here emits SQL this server would reject.

Two places where ClickHouse's own grammar is narrower than MySQL's, and the
formatting has to respect that rather than MySQL's shape:

* ``SHOW COLUMNS`` / ``SHOW INDEX`` take the database as part of the table
  reference (``SHOW COLUMNS FROM db.t``), never as a second ``FROM``. The
  documentation lists ``[{FROM | IN} <db>]``, but 26.7.3.19 answers
  ``SHOW INDEX FROM t FROM db`` with
  ``Code: 62 ... Expected one of: ParserArrayOfJSONIdentifierDelimiter, token
  sequence, OpeningSquareBracket, Dot, token, WHERE, INTO OUTFILE, FORMAT,
  SETTINGS, ParallelWithClause, PARALLEL WITH, end of query``; the abbreviated
  ``db.t`` form is the one the server accepts.
* ``SHOW PROCESSLIST`` has no ``FULL`` variant (26.7.3.19:
  ``Code: 62 ... Expected one of: DATABASES, CLUSTERS, MERGES, FILESYSTEM
  CACHES, CLUSTER, CHANGED, SETTINGS, TEMPORARY, TABLES, DICTIONARIES, COLUMNS,
  FIELDS``), so ``full=True`` cannot be formatted and is not formatted.
"""

from typing import TYPE_CHECKING, Optional, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from ..expression.statements.show import (
        ClickHouseShowCharsetStatement,
        ClickHouseShowCollationStatement,
        ClickHouseShowColumnsStatement,
        ClickHouseShowCreateTableStatement,
        ClickHouseShowCreateTriggerStatement,
        ClickHouseShowCreateViewStatement,
        ClickHouseShowDatabasesStatement,
        ClickHouseShowEnginesStatement,
        ClickHouseShowErrorsStatement,
        ClickHouseShowGrantsStatement,
        ClickHouseShowIndexStatement,
        ClickHouseShowPluginsStatement,
        ClickHouseShowProcessListStatement,
        ClickHouseShowStatusStatement,
        ClickHouseShowTablesStatement,
        ClickHouseShowTableStatusStatement,
        ClickHouseShowTriggersStatement,
        ClickHouseShowVariablesStatement,
        ClickHouseShowWarningsStatement,
    )


class ClickHouseShowDialectMixin:
    """ClickHouse SHOW command SQL generation mixin.

    Provides format_show_* methods for generating ClickHouse SHOW command SQL.
    All methods take an expression parameter and return (sql, params) tuple.

    This mixin is added to ClickHouseDialect to provide SHOW functionality.
    """
    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    # ========== Shared helpers ==========

    def _qualified_table(self, table: str, schema: Optional[str] = None) -> str:
        """Format ``table`` or ``db.table`` as one identifier reference.

        ``SHOW COLUMNS`` and ``SHOW INDEX`` in ClickHouse take the database
        inside the table reference (``SHOW COLUMNS FROM db.t``); the two-``FROM``
        form MySQL allows is a ``SYNTAX_ERROR`` on 26.7.3.19. Measured error:
        ``Code: 62. DB::Exception: Syntax error: failed at position 34 (FROM):
        FROM test_db. Expected one of: ParserArrayOfJSONIdentifierDelimiter,
        token sequence, OpeningSquareBracket, Dot, token, WHERE, INTO OUTFILE,
        FORMAT, SETTINGS, ParallelWithClause, PARALLEL WITH, end of query.
        (SYNTAX_ERROR)``.
        """
        if schema:
            return f"{self.format_identifier(schema)}.{self.format_identifier(table)}"
        return self.format_identifier(table)

    # ========== SHOW CREATE Statements ==========

    def format_show_create_table_statement(
        self, expr: "ClickHouseShowCreateTableStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW CREATE TABLE statement.

        The name goes through ``format_table_object``, so the ``schema`` slot
        -- a ClickHouse database -- becomes the object's ``catalog_name`` and is
        formatted by the same code that formats every other qualified name.
        """
        from rhosocial.activerecord.backend.expression.objects import Table

        table = Table(self, expr.table, catalog_name=expr.schema).to_sql()[0]
        return f"SHOW CREATE TABLE {table}", ()

    def format_show_create_view_statement(
        self, expr: "ClickHouseShowCreateViewStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW CREATE VIEW statement."""
        from rhosocial.activerecord.backend.expression.objects import View

        view = View(self, expr.view_name, catalog_name=expr.schema).to_sql()[0]
        return f"SHOW CREATE VIEW {view}", ()

    def format_show_create_trigger_statement(
        self, expr: "ClickHouseShowCreateTriggerStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW CREATE TRIGGER statement.

        Note:
            MySQL-only command, not supported by ClickHouse.
        """
        raise UnsupportedFeatureError(
            self.name,
            "SHOW CREATE TRIGGER",
            suggestion="ClickHouse does not support triggers.",
        )

    # ========== SHOW COLUMNS/INDEX ==========

    def format_show_columns_statement(
        self, expr: "ClickHouseShowColumnsStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW [FULL] COLUMNS FROM <table> [LIKE <pattern>].

        ClickHouse has this statement and answers it with lower-cased column
        names — on 26.7.3.19 ``SHOW COLUMNS FROM db.t`` reports ``field``,
        ``type``, ``null``, ``key``, ``default``, ``extra``, and adds
        ``collation``, ``comment`` and ``privileges`` under ``FULL``. Bare
        ``SHOW COLUMNS`` (no table) is a ``SYNTAX_ERROR``: the server expects
        ``FROM`` or ``IN`` after the keyword.

        ``EXTENDED`` is also accepted and documented but has no effect, so it is
        not formatted.
        """
        parts = ["SHOW"]
        if expr.full:
            parts.append("FULL")
        parts.append("COLUMNS FROM")
        parts.append(self._qualified_table(expr.table, expr.schema))

        sql_params: tuple = ()
        if expr.like_pattern:
            parts.append(f"LIKE {self.p()}")
            sql_params = (expr.like_pattern,)

        return " ".join(parts), sql_params

    def format_show_index_statement(
        self, expr: "ClickHouseShowIndexStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW INDEX FROM <table>.

        ClickHouse has this statement, explicitly "for compatibility with MySQL",
        and answers it with ClickHouse's own column names — notably ``pk_col``
        where MySQL says ``Column_name``, and ``index_type`` carrying
        ``PRIMARY`` / ``MINMAX`` / ``BLOOM_FILTER`` / ``SET`` / ... rather than
        ``BTREE``. See ``https://clickhouse.com/docs/reference/statements/show``.
        """
        return f"SHOW INDEX FROM {self._qualified_table(expr.table, expr.schema)}", ()

    # ========== SHOW TABLES/DATABASES ==========

    def format_show_tables_statement(
        self, expr: "ClickHouseShowTablesStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW [FULL] TABLES statement."""
        parts = ["SHOW"]
        if expr.full:
            parts.append("FULL")
        parts.append("TABLES")
        if expr.schema:
            parts.append(f"FROM {self.format_identifier(expr.schema)}")

        sql_params: tuple = ()
        if expr.like_pattern:
            parts.append(f"LIKE {self.p()}")
            sql_params = (expr.like_pattern,)

        return " ".join(parts), sql_params

    def format_show_databases_statement(
        self, expr: "ClickHouseShowDatabasesStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW DATABASES statement."""
        if expr.like_pattern:
            return f"SHOW DATABASES LIKE {self.p()}", (expr.like_pattern,)
        return "SHOW DATABASES", ()

    def format_show_table_status_statement(
        self, expr: "ClickHouseShowTableStatusStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW TABLE STATUS statement.

        Note:
            MySQL-only command, not supported by ClickHouse.
        """
        raise UnsupportedFeatureError(
            self.name,
            "SHOW TABLE STATUS",
            suggestion="Query system.tables instead.",
        )

    # ========== SHOW TRIGGERS ==========

    def format_show_triggers_statement(
        self, expr: "ClickHouseShowTriggersStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW TRIGGERS statement.

        Note:
            MySQL-only command, not supported by ClickHouse.
        """
        raise UnsupportedFeatureError(
            self.name,
            "SHOW TRIGGERS",
            suggestion="ClickHouse does not support triggers.",
        )

    # ========== SHOW VARIABLES/STATUS ==========

    def format_show_variables_statement(
        self, expr: "ClickHouseShowVariablesStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW VARIABLES statement.

        Note:
            MySQL-only command, not supported by ClickHouse.
        """
        raise UnsupportedFeatureError(
            self.name,
            "SHOW VARIABLES",
            suggestion="Query system.settings instead.",
        )

    def format_show_status_statement(
        self, expr: "ClickHouseShowStatusStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW STATUS statement.

        Note:
            MySQL-only command, not supported by ClickHouse.
        """
        raise UnsupportedFeatureError(
            self.name,
            "SHOW STATUS",
            suggestion="Query system.metrics, system.events, or system.asynchronous_metrics instead.",
        )

    # ========== SHOW PROCESSLIST/WARNINGS/ERRORS ==========

    def format_show_process_list_statement(
        self, expr: "ClickHouseShowProcessListStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW PROCESSLIST.

        ClickHouse's ``SHOW PROCESSLIST`` is ``SELECT * FROM system.processes``:
        it answers with that table's 43 lower-cased columns (``query_id``,
        ``user``, ``address``, ``port``, ``elapsed``, ``current_database``,
        ``query``, ...). ``full`` is accepted and ignored because ClickHouse has
        no ``FULL`` variant — on 26.7.3.19 ``SHOW FULL PROCESSLIST`` is
        ``Code: 62 ... Expected one of: DATABASES, CLUSTERS, MERGES, FILESYSTEM
        CACHES, CLUSTER, CHANGED, SETTINGS, TEMPORARY, TABLES, DICTIONARIES,
        COLUMNS, FIELDS. (SYNTAX_ERROR)``, and the statement already reports
        the full query text in ``query``.
        """
        return "SHOW PROCESSLIST", ()

    def format_show_warnings_statement(
        self, expr: "ClickHouseShowWarningsStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW WARNINGS statement.

        Note:
            MySQL-only command, not supported by ClickHouse.
        """
        raise UnsupportedFeatureError(
            self.name,
            "SHOW WARNINGS",
            suggestion="Query system.query_log or system.text_log instead.",
        )

    def format_show_errors_statement(
        self, expr: "ClickHouseShowErrorsStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW ERRORS statement.

        Note:
            MySQL-only command, not supported by ClickHouse.
        """
        raise UnsupportedFeatureError(
            self.name,
            "SHOW ERRORS",
            suggestion="Query system.errors or system.query_log instead.",
        )

    # ========== SHOW ENGINES/CHARSET/COLLATION ==========

    def format_show_engines_statement(
        self, expr: "ClickHouseShowEnginesStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW ENGINES.

        ClickHouse's ``SHOW ENGINES`` is ``SELECT * FROM system.table_engines``.
        Its columns are its own, not MySQL's: ``name`` plus eight
        ``supports_*`` flags (``supports_settings``,
        ``supports_skipping_indices``, ``supports_projections``,
        ``supports_sort_order``, ``supports_ttl``, ``supports_replication``,
        ``supports_deduplication``, ``supports_parallel_insert``) and then
        ``description``, ``syntax``, ``examples``, ``introduced_in`` and
        ``related``. MySQL's ``Engine`` / ``Support`` / ``Transactions`` / ``XA``
        / ``Savepoints`` appear nowhere in that list.
        """
        return "SHOW ENGINES", ()

    def format_show_charset_statement(
        self, expr: "ClickHouseShowCharsetStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW CHARACTER SET statement.

        Note:
            MySQL-only command, not supported by ClickHouse.
        """
        raise UnsupportedFeatureError(
            self.name,
            "SHOW CHARACTER SET",
            suggestion="ClickHouse does not support MySQL character sets; query system.character_sets instead.",
        )

    def format_show_collation_statement(
        self, expr: "ClickHouseShowCollationStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW COLLATION statement.

        Note:
            MySQL-only command, not supported by ClickHouse.
        """
        raise UnsupportedFeatureError(
            self.name,
            "SHOW COLLATION",
            suggestion="ClickHouse does not support MySQL collations; query system.collations instead.",
        )

    # ========== SHOW GRANTS/PLUGINS ==========

    def format_show_grants_statement(
        self, expr: "ClickHouseShowGrantsStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW GRANTS [FOR <user>].

        ClickHouse's grammar is ``SHOW GRANTS [FOR user1 [, user2 ...]] [WITH
        IMPLICIT] [FINAL]`` — a comma-separated list of access-entity names,
        with **no** ``user@host`` form: ``SHOW GRANTS FOR root@localhost`` on
        26.7.3.19 is ``Code: 511. DB::Exception: There is no role
        `root@localhost` in `user directories`. (UNKNOWN_ROLE)``, because
        ClickHouse identifies access entities by role name alone. A supplied
        ``host`` is therefore not formatted; ``FOR <user>`` is the whole
        statement. ``SHOW GRANTS FOR CURRENT USER`` is also a ``SYNTAX_ERROR``
        here; omitting ``FOR`` is how the current user's grants are read.
        """
        if not expr.user:
            return "SHOW GRANTS", ()
        return f"SHOW GRANTS FOR {self.format_identifier(expr.user)}", ()

    def format_show_plugins_statement(
        self, expr: "ClickHouseShowPluginsStatement"
    ) -> Tuple[str, tuple]:
        """Format SHOW PLUGINS statement.

        Note:
            MySQL-only command, not supported by ClickHouse.
        """
        raise UnsupportedFeatureError(
            self.name,
            "SHOW PLUGINS",
            suggestion="Query system.functions for user-defined functions instead.",
        )
