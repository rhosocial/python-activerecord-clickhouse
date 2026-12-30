# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/ddl_table.py
from typing import TYPE_CHECKING, Any, List, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.types import DataType

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements import (
        ColumnDefinition,
        CreateTableAsStatement,
        CreateTableCloneStatement,
        CreateTableStatement,
        CreateTableLikeStatement,
        IndexDefinition,
        TableConstraint,
    )

from rhosocial.activerecord.backend.expression.statements import (
    ColumnDefinition,
    ColumnNotNullConstraint,
    ColumnNullableConstraint,
    ColumnPrimaryKeyConstraint,
    ColumnUniqueConstraint,
    TablePrimaryKeyConstraint,
    TableUniqueConstraint,
)

from .ddl_table_engine import ClickHouseTableEngineMixin

#: Table settings the fallback storage clause turns on.
#:
#: A portable declaration only names columns and a key, but the framework's
#: save/update path issues ``UPDATE ... SET ... WHERE`` and ``DELETE ... WHERE``,
#: and ClickHouse refuses both on a MergeTree table without a materialized
#: block-number column (``Code: 48. Lightweight updates are not supported``).
#: The offset column is the companion ClickHouse asks for alongside it; this
#: backend's own fixtures have declared both since before the suite moved to
#: portable tables.
_LIGHTWEIGHT_MUTATION_SETTINGS = (
    "SETTINGS enable_block_number_column = 1, enable_block_offset_column = 1"
)


class ClickHouseTableMixin(ClickHouseTableEngineMixin):
    """ClickHouse table DDL implementation.

    The storage clause formatters (``ENGINE``, ``ORDER BY``, ``SETTINGS`` and
    their nodes) are the tail of ``CREATE TABLE``, so they live in
    :class:`ClickHouseTableEngineMixin` and this class inherits them: the
    table DDL protocol describes one surface, and the conformance suite pairs
    it with one mixin.
    """
    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    #: Formatted types an auto-generated primary key does not fit in.
    #:
    #: The backend generates a 64-bit snowflake id for an auto-generated
    #: integer key (:mod:`.id_generator`), so a key column declared at 32 bits
    #: or less cannot hold it. ClickHouse's SQL path does not reject the
    #: overflow -- it truncates the value to the column's width -- so the
    #: mismatch is silent at write time and the row simply cannot be found by
    #: its id afterwards. Widening the column is therefore part of projecting a
    #: portable declaration into ``CREATE TABLE``, not a separate migration:
    #: values up to ``2**63-1`` are exactly what the generator produces, and
    #: the signed/unsigned family is preserved.
    _NARROW_KEY_TYPES = {
        "Int8": "Int64",
        "Int16": "Int64",
        "Int32": "Int64",
        "UInt8": "UInt64",
        "UInt16": "UInt64",
        "UInt32": "UInt64",
    }

    #: Formatted types that cannot sit inside ``Nullable``.
    #:
    #: ClickHouse answers ``Code: 43. Nested type Array(Int32) cannot be inside
    #: Nullable type`` for each of the container families; an array or map is
    #: already empty-or-not, and a ``Nullable`` is already nullable, so neither
    #: needs (or accepts) wrapping.
    _NON_NULLABLE_CONTAINER_PREFIXES = ("Array(", "Map(", "Tuple(", "Nullable(")

    def supports_create_table_like(self) -> bool:
        """ClickHouse expresses a structure copy with ``AS <source>``, not ``LIKE``.

        The capability exists; only the keyword differs, so the probe still
        answers ``True`` and the formatter in
        :meth:`format_create_table_like_statement` overrides the generic form.
        """
        return True

    def supports_create_table_as_bind_parameters(self) -> bool:
        """ClickHouse accepts bind parameters in a CTAS body.

        Measured on 26.7.3: ``CREATE TABLE t AS SELECT %s FROM s`` is
        accepted and the table is created. ClickHouse's "parameters" are
        interpolated client-side, so the value is baked into the text.
        """
        return True

    def supports_create_table_clone(self) -> bool:
        """ClickHouse has ``CREATE TABLE target CLONE AS source``."""
        return True

    def supports_create_or_replace_table(self) -> bool:
        return True

    def supports_inline_index(self) -> bool:
        return True

    def supports_table_comment(self) -> bool:
        """Whether inline ``COMMENT 'text'`` on ``CREATE TABLE`` is supported.

        ClickHouse formats the table comment as an inline clause (and the
        column comment inside the column definition), so both capabilities
        advertise True and the inline path is the formatting path.
        """
        return True

    def supports_column_comment(self) -> bool:
        """Whether inline ``COMMENT 'text'`` in a column definition is
        supported. ClickHouse formats it natively."""
        return True

    def supports_storage_engine_option(self) -> bool:
        return True

    def supports_charset_option(self) -> bool:
        return True

    def format_create_table_statement(self, expr: "CreateTableStatement") -> Tuple[str, tuple]:
        """Format CREATE TABLE statement for ClickHouse.

        The target is read from ``expr.table`` as a schema object and formatted by
        ``format_table_object``. Reading a bare name instead would take the name
        only and drop whatever database the object carried, so a statement aimed
        at ``other_db.users`` would create ``users`` in the connection's own
        database.

        Two things this formatter supplies that the portable declaration cannot:

        * **A storage clause.** ClickHouse refuses a table without an engine
          (``Code: 62 ... Engine must be specified`` unless the server's
          ``default_table_engine`` setting happens to cover it), so a
          statement that declares no ``ClickHouseCreateTableOptions`` storage
          options gets ``ENGINE = MergeTree()`` plus a sort key. The sort key
          is the primary key -- a table-level ``PRIMARY KEY`` or the columns
          carrying the ``PRIMARY KEY`` modifier -- because the column list's
          ``PRIMARY KEY`` is an engine parameter and the server rejects a key
          that is not a prefix of the sorting key (``Code: 36``). With no
          primary key the sort key is ``tuple()``, the empty key. The clause
          also turns on the block-number settings the framework's
          ``UPDATE`` / ``DELETE`` path needs (see
          :data:`_LIGHTWEIGHT_MUTATION_SETTINGS`).
        * **Capability-based omission of markers ClickHouse cannot honour.**
          ``AUTO_INCREMENT`` is not formatted at all (core never formats the
          flag; this backend generates the value client-side, see
          :mod:`id_generator`), and ``UNIQUE`` -- at either level -- is
          dropped when :meth:`supports_unique_constraint` is ``False``, which
          it is here. Uniqueness in ClickHouse is an engine characteristic
          that deduplicates at merge time and never rejects a write, so a
          ``UNIQUE`` clause is not a weaker guarantee but a syntax error;
          formatting it would make every portable table declaration
          unrepresentable. The strict per-constraint formatters still refuse
          it when called directly, so a caller that asks for one clause gets
          the refusal.

        Raises:
            TypeError: ``CreateTableStatement.table`` is not a Table. Any other
                object kind carries its own ``format_method``, so the dialect
                would call that kind's formatter and format a well-formed
                ``CREATE TABLE`` whose name is a view, an index or a sequence.
        """
        if not isinstance(expr.table, Table):
            raise TypeError(
                f"CreateTableStatement.table must be a Table, " f"got {type(expr.table).__name__}"
            )
        if expr.tablespace:
            raise UnsupportedFeatureError(
                self.name,
                "TABLESPACE",
                "ClickHouse does not support table tablespaces.",
            )
        if expr.inherits:
            raise UnsupportedFeatureError(
                self.name,
                "table INHERITS",
                "ClickHouse does not support table inheritance.",
            )
        if expr.storage_options is not None:
            raise UnsupportedFeatureError(
                self.name,
                "STORAGE OPTIONS",
                "ClickHouse has no generic storage-options clause. Declare the "
                "clauses on ClickHouseCreateTableOptions(table_storage_options=...) "
                "instead.",
            )
        all_params: List[Any] = []

        options_part = ""
        if expr.table_options is not None:
            options_sql, options_params = expr.table_options.to_sql()
            if options_sql:
                options_part = options_sql
            all_params.extend(options_params)
        parts = ["CREATE"]
        if options_part:
            parts.append(options_part)
        if expr.temporary:
            parts.append("TEMPORARY")
        parts.append("TABLE")
        if expr.if_not_exists:
            parts.append("IF NOT EXISTS")
        parts.append(expr.table.to_sql()[0])

        # ``ON CLUSTER`` follows the table name, before the column list -- it is
        # not a header qualifier and cannot come from
        # ``format_clickhouse_create_table_options``.
        on_cluster = (
            vars(expr.table_options).get("on_cluster", None)
            if expr.table_options is not None
            else None
        )
        if on_cluster is not None:
            parts.append(f"ON CLUSTER {self.format_identifier(on_cluster)}")

        primary_key_columns = tuple(self._primary_key_columns(expr))
        key_columns = tuple(
            dict.fromkeys(
                primary_key_columns + tuple(self._declared_key_columns(expr.table_options))
            )
        )
        # ClickHouse has no AUTO_INCREMENT: a single-column integer primary key
        # is generated client-side as a snowflake Int64 (see ``backend.insert``),
        # and a narrow column would truncate it silently. Widen narrow integer
        # columns only when such a key exists -- a table with no key (or a
        # composite key) never takes the generated-id path, so it keeps the
        # declared widths and the width-sensitive type contracts stay intact.
        widen_integers = len(primary_key_columns) == 1
        column_parts = []
        for col_def in expr.columns:
            # CREATE TABLE formats a *projection* of the portable column: the
            # ClickHouse-only omissions / widening / nullability are applied to
            # a new node here, not carried as flags into a shared formatter. The
            # projected node is then formatted by ``format_column_definition``,
            # the one formatter for this node kind.
            projected = self._project_column_definition(
                col_def,
                key_columns=key_columns,
                widen_integers=widen_integers,
            )
            col_sql, col_params = self.format_column_definition(projected)
            column_parts.append(col_sql)
            all_params.extend(col_params)

        for t_const in expr.table_constraints:
            if (
                isinstance(t_const.branch, TableUniqueConstraint)
                and not self.supports_unique_constraint()
            ):
                continue
            const_sql, const_params = self.format_table_constraint(t_const)
            column_parts.append(const_sql)
            all_params.extend(const_params)

        for idx_def in expr.indexes:
            idx_sql, idx_params = self.format_index_definition(idx_def)
            if idx_sql:
                column_parts.append(idx_sql)

        parts.append(f"({', '.join(column_parts)})")

        storage_sql, storage_params = self._format_table_storage_clauses(expr.table_options)
        if storage_sql:
            parts.append(storage_sql)
            all_params.extend(storage_params)
        else:
            default_storage = self._format_minimal_storage_clause(expr)
            if default_storage:
                parts.append(default_storage)

        if expr.table_options is not None and expr.table_options.comment is not None:
            comment_sql, _ = self.format_table_comment_clause(expr.table_options.comment)
            parts.append(comment_sql.strip())

        if expr.partition is not None:
            partition_sql, partition_params = expr.partition.to_sql()
            if partition_sql:
                parts.append(partition_sql.strip())
                all_params.extend(partition_params)

        return " ".join(parts), tuple(all_params)

    def _format_minimal_storage_clause(self, expr: "CreateTableStatement") -> str:
        """Format the fallback storage clause for a portable declaration.

        Used only when the statement declares no ClickHouse storage options:
        such a statement names columns and a key but not an engine, and
        ClickHouse cannot create a table without one. The sort key follows the
        primary key so the column list's ``PRIMARY KEY`` modifier (an engine
        parameter, not a constraint) stays a prefix of it; with no primary key
        the key is ``tuple()``.
        """
        primary_key = self._primary_key_columns(expr)
        if primary_key:
            body = ", ".join(self.format_identifier(column) for column in primary_key)
            return f"ENGINE = MergeTree() ORDER BY ({body}) " f"{_LIGHTWEIGHT_MUTATION_SETTINGS}"
        return f"ENGINE = MergeTree() ORDER BY tuple() {_LIGHTWEIGHT_MUTATION_SETTINGS}"

    @staticmethod
    def _primary_key_columns(expr: "CreateTableStatement") -> List[str]:
        """Collect the primary-key columns in declaration order.

        Both spellings of a portable declaration count: the column-level
        ``PRIMARY KEY`` modifier and the table-level ``PRIMARY KEY (cols)``
        constraint. A column named twice is listed once.
        """
        columns: List[str] = []

        def add(name: str) -> None:
            if name not in columns:
                columns.append(name)

        for col_def in expr.columns:
            for constraint in col_def.constraints:
                if isinstance(constraint.branch, ColumnPrimaryKeyConstraint):
                    add(col_def.name)
                    break
        for t_const in expr.table_constraints:
            branch = t_const.branch
            if isinstance(branch, TablePrimaryKeyConstraint):
                for column in branch.columns:
                    add(column)
        return columns

    def _format_table_storage_clauses(self, table_options: Any) -> Tuple[str, tuple]:
        """Format the storage clause run a ClickHouse options node declares.

        The order is the grammar's, not the caller's: clauses are sorted by
        :attr:`ClickHouseStorageOptionKind.rank` before formatting, so a caller
        that declares them out of order still gets ClickHouse's order.
        """
        clauses = (
            vars(table_options).get("table_storage_options", ())
            if table_options is not None
            else ()
        )
        if not clauses:
            return "", ()
        params: List[Any] = []
        formatted: List[str] = []
        for clause in sorted(clauses, key=lambda item: item.option.rank):
            clause_sql, clause_params = clause.to_sql()
            formatted.append(clause_sql)
            params.extend(clause_params)
        return " ".join(formatted), tuple(params)

    def format_create_table_like_statement(
        self, expr: "CreateTableLikeStatement"
    ) -> Tuple[str, tuple]:
        """Format ClickHouse ``CREATE TABLE target AS source``.

        ClickHouse has no ``LIKE`` keyword: a structure copy is spelled ``AS``.
        ``CREATE TABLE target CLONE AS source`` -- which also copies data -- is
        a *different* statement and lives in
        :meth:`format_create_table_clone_statement`, driven by
        ``CreateTableCloneStatement``. It used to be mentioned in this
        docstring as if it were something this method could emit; it never was.

        Raises:
            TypeError: ``CreateTableLikeStatement.table`` or ``.like_table`` is
                not a Table. Either one would otherwise format its own name as
                the target or the copied table's.
            UnsupportedFeatureError: The form is not available.
        """
        if not isinstance(expr.table, Table):
            raise TypeError(
                f"CreateTableLikeStatement.table must be a Table, "
                f"got {type(expr.table).__name__}"
            )
        if not isinstance(expr.like_table, Table):
            raise TypeError(
                f"CreateTableLikeStatement.like_table must be a Table, "
                f"got {type(expr.like_table).__name__}"
            )
        if not self.supports_create_table_like():
            raise UnsupportedFeatureError(self.name, "CREATE TABLE ... AS <source>")

        parts = ["CREATE"]
        if expr.temporary:
            parts.append("TEMPORARY")
        parts.append("TABLE")
        if expr.if_not_exists:
            parts.append("IF NOT EXISTS")
        target = expr.table.to_sql()[0]
        source = expr.like_table.to_sql()[0]
        parts.append(target)
        parts.append(f"AS {source}")
        return " ".join(parts), ()

    def format_create_table_as_statement(self, expr: "CreateTableAsStatement") -> Tuple[str, tuple]:
        """Format ClickHouse ``CREATE TABLE ... AS <query>``.

        ClickHouse's CTAS always populates the new table and has no
        ``WITH [NO] DATA`` clause: each spelling is refused by name (measured:
        Code 62) instead of being formatted, and the unspecified state formats
        the plain statement through the generic formatter.

        Raises:
            UnsupportedFeatureError: ``WITH DATA`` or ``WITH NO DATA``, neither
                of which ClickHouse spells this way.
        """
        if expr.with_data:
            raise UnsupportedFeatureError(
                self.name,
                "CREATE TABLE ... WITH DATA",
                "ClickHouse CTAS always populates the new table; there is no " "WITH DATA clause.",
            )
        if expr.no_data:
            raise UnsupportedFeatureError(
                self.name,
                "CREATE TABLE ... WITH NO DATA",
                "ClickHouse CTAS cannot create an unpopulated table; there is "
                "no WITH NO DATA clause.",
            )
        return super().format_create_table_as_statement(expr)

    def format_create_table_clone_statement(
        self, expr: "CreateTableCloneStatement"
    ) -> Tuple[str, tuple]:
        """Format ClickHouse ``CREATE TABLE target CLONE AS source``.

        ClickHouse's zero-copy clone is ``CLONE AS``: the one engine where the
        keyword is neither bare ``CLONE`` nor ``COPY``, and neither
        ``COPY GRANTS`` nor the time-travel suffixes the generic form carries.
        The generic formatter is therefore overridden rather than reused.

        Reference:
        https://clickhouse.com/docs/sql-reference/statements/create/table#create-table-clone-as

        Raises:
            TypeError: ``CreateTableCloneStatement.table`` or ``.source_table``
                is not a Table. Either one would otherwise format its own name
                as the target or the cloned table's.
            UnsupportedFeatureError: A clause ClickHouse's ``CLONE AS`` has no
                form for, or the form is not available.
        """
        if not isinstance(expr.table, Table):
            raise TypeError(
                f"CreateTableCloneStatement.table must be a Table, "
                f"got {type(expr.table).__name__}"
            )
        if not isinstance(expr.source_table, Table):
            raise TypeError(
                f"CreateTableCloneStatement.source_table must be a Table, "
                f"got {type(expr.source_table).__name__}"
            )
        if not self.supports_create_table_clone():
            raise UnsupportedFeatureError(self.name, "CREATE TABLE ... CLONE AS")
        for unsupported, flag in (
            ("CREATE TABLE CLONE COPY GRANTS", expr.copy_grants),
            ("CREATE TABLE CLONE AT", expr.at),
            ("CREATE TABLE CLONE BEFORE", expr.before),
        ):
            if flag:
                raise UnsupportedFeatureError(
                    self.name,
                    unsupported,
                    "ClickHouse's CLONE AS has no such clause.",
                )

        parts = ["CREATE"]
        if expr.temporary:
            parts.append("TEMPORARY")
        parts.append("TABLE")
        if expr.if_not_exists:
            parts.append("IF NOT EXISTS")
        target = expr.table.to_sql()[0]
        source = expr.source_table.to_sql()[0]
        parts.append(target)
        parts.append(f"CLONE AS {source}")
        return " ".join(parts), ()

    def format_column_definition(self, expr: "ColumnDefinition") -> Tuple[str, tuple]:
        """The one formatter for ``ColumnDefinition`` -- no context flags.

        Direct callers, node dispatch and the ``CREATE TABLE`` path all reach
        this method with a single node. ``CREATE TABLE`` does not pass flags:
        :meth:`_project_column_definition` applies the ClickHouse omissions /
        widening / nullability to a new node first, so whatever reaches here
        already says exactly what to format.

        Accepts both the generic ``ColumnDefinition`` and the ClickHouse
        ``ClickHouseColumnDefinition``; the latter's ClickHouse-only attributes
        (``codec`` / ``materialized`` / ``alias`` / ``ttl``) are formatted here.

        Raises:
            TypeError: ``expr.data_type`` is not a DataType. The generic
                constructor already refuses one, but a caller may assign a
                ``str`` to the field afterwards and that would otherwise
                format as a column of literal text.
        """
        if not isinstance(expr.data_type, DataType):
            raise TypeError(
                f"{type(expr).__name__}.data_type must be a DataType, "
                f"got {type(expr.data_type).__name__}"
            )
        from rhosocial.activerecord.backend.impl.clickhouse.expression.column_types import (
            ClickHouseColumnDefinition,
        )

        type_sql, type_params = expr.data_type.to_sql()
        parts = [self.format_identifier(expr.name), type_sql]
        params: List[Any] = list(type_params)

        for constraint in expr.constraints:
            suffix, cp = self.format_column_constraint(constraint)
            constraint_text = suffix.strip()
            if constraint_text:
                parts.append(constraint_text)
            params.extend(list(cp))

        attr_sql, attr_params = self.format_column_attributes(expr)
        if attr_sql:
            parts.append(attr_sql.strip())
        params.extend(attr_params)

        if isinstance(expr, ClickHouseColumnDefinition):
            if expr.materialized is not None:
                mat_sql, mat_params = expr.materialized.to_sql()
                parts.append(f"MATERIALIZED {mat_sql}")
                params.extend(mat_params)
            if expr.alias is not None:
                alias_sql, alias_params = expr.alias.to_sql()
                parts.append(f"ALIAS {alias_sql}")
                params.extend(alias_params)
            if expr.codec:
                parts.append(f"CODEC({', '.join(expr.codec)})")
            if expr.ttl is not None:
                ttl_sql, ttl_params = expr.ttl.to_sql()
                parts.append(f"TTL {ttl_sql}")
                params.extend(ttl_params)

        if expr.comment is not None:
            comment_sql, _ = self.format_column_comment_clause(expr.comment)
            parts.append(comment_sql.strip())

        return " ".join(parts), tuple(params)

    def _project_column_definition(
        self,
        col_def: "ColumnDefinition",
        *,
        key_columns: Tuple[str, ...],
        widen_integers: bool,
    ) -> "ColumnDefinition":
        """Project a portable column onto the one ``CREATE TABLE`` can format.

        This is the contextual step the formatter no longer carries. It returns
        a **new node** (never SQL): a ``ColumnDefinition`` with the same name,
        comment, attributes and ClickHouse extras, but with constraints the
        engine cannot honour removed and an adjusted ``data_type``. No SQL is
        stored on the node -- the widened / nullable type is created from the
        existing ClickHouse type classes, using the same formatted-type
        decisions the formatter used when these flags lived on it:

        * ``UNIQUE`` is dropped (no engine enforces it at write time);
        * ``NOT NULL`` / ``NULL`` are dropped because nullability is spelled in
          the type on ClickHouse, and a plain type coerces ``NULL`` to a
          default. An optional, non-key column therefore becomes
          ``Nullable(T)``, left plain when the declaration said ``NOT NULL``
          or the column is in the key;
        * ``Array`` / ``Map`` / ``Tuple`` / ``Nullable`` cannot sit inside
          ``Nullable`` and are left alone, while ``LowCardinality`` is wrapped
          from the inside;
        * with a single auto-generated integer key, narrow integer columns are
          widened to 64 bits so they can hold the generated snowflake id.

        Raises:
            TypeError: ``col_def.data_type`` is not a DataType. Checked here as
                well as in :meth:`format_column_definition` so the error names
                the original node before it is rebuilt.
        """
        from rhosocial.activerecord.backend.impl.clickhouse.expression.column_types import (
            ClickHouseColumnDefinition,
        )
        from rhosocial.activerecord.backend.impl.clickhouse.expression.types import (
            ClickHouseInt64Type,
            ClickHouseLowCardinalityType,
            ClickHouseNullableType,
            ClickHouseUInt64Type,
        )

        if not isinstance(col_def.data_type, DataType):
            raise TypeError(
                f"{type(col_def).__name__}.data_type must be a DataType, "
                f"got {type(col_def.data_type).__name__}"
            )

        type_sql = col_def.data_type.to_sql()[0]
        dialect = vars(col_def.data_type).get("_dialect", None)

        data_type = col_def.data_type
        if widen_integers:
            widened = self._NARROW_KEY_TYPES.get(type_sql)
            if widened == "Int64":
                data_type = ClickHouseInt64Type(dialect)
            elif widened == "UInt64":
                data_type = ClickHouseUInt64Type(dialect)

        if col_def.name not in key_columns and not self._declares_not_null(col_def):
            if type_sql.startswith("LowCardinality("):
                data_type = ClickHouseLowCardinalityType(
                    dialect,
                    inner_type=ClickHouseNullableType(dialect, inner_type=data_type.inner_type),
                )
            elif not type_sql.startswith(self._NON_NULLABLE_CONTAINER_PREFIXES):
                data_type = ClickHouseNullableType(dialect, inner_type=data_type)

        constraints = [
            constraint
            for constraint in col_def.constraints
            if not isinstance(
                constraint.branch,
                (
                    ColumnUniqueConstraint,
                    ColumnNotNullConstraint,
                    ColumnNullableConstraint,
                ),
            )
        ]
        common = {
            "name": col_def.name,
            "data_type": data_type,
            "constraints": constraints,
            "comment": col_def.comment,
            "generated_expression": col_def.generated_expression,
            "attributes": col_def.attributes,
        }
        if isinstance(col_def, ClickHouseColumnDefinition):
            return ClickHouseColumnDefinition(
                dialect,
                **common,
                codec=col_def.codec,
                materialized=col_def.materialized,
                alias=col_def.alias,
                ttl=col_def.ttl,
            )
        return ColumnDefinition(dialect, **common)

    @staticmethod
    def _declared_key_columns(table_options: Any) -> List[str]:
        """Names the caller's own storage clauses sort or key on.

        ``ORDER BY`` / ``PRIMARY KEY`` declared through
        ``ClickHouseCreateTableOptions`` may name columns the column list
        formats as nullable; ClickHouse refuses a nullable sorting key
        (``Code: 44 ... Sorting key contains nullable column``). A clause that
        names a column is proof the caller wants it in the key, so those
        columns are excluded from the portable nullability wrapping.
        """
        from rhosocial.activerecord.backend.expression.column_types import ColumnBase

        from ..expression.query_parts.storage_option import ClickHouseStorageOptionKind

        names: List[str] = []
        clauses = (
            vars(table_options).get("table_storage_options", ())
            if table_options is not None
            else ()
        )
        for clause in clauses:
            if clause.option not in (
                ClickHouseStorageOptionKind.ORDER_BY,
                ClickHouseStorageOptionKind.PRIMARY_KEY,
            ):
                continue
            value = clause.value
            items = value if isinstance(value, (list, tuple)) else [value]
            for item in items:
                if isinstance(item, ColumnBase):
                    name = vars(item).get("name", None)
                    if isinstance(name, str):
                        names.append(name)
        return names

    @staticmethod
    def _declares_not_null(col_def: "ColumnDefinition") -> bool:
        """Whether the column's own declaration says ``NOT NULL``."""
        return any(
            isinstance(constraint.branch, ColumnNotNullConstraint)
            for constraint in col_def.constraints
        )

    def format_table_constraint(self, expr: "TableConstraint") -> Tuple[str, tuple]:
        """Format a table-level constraint, narrowing on the branch class.

        Core's S3 split moved the kind out of a ``constraint_type`` tag and into
        the branch node, so the dispatch here reads the branch's class instead
        of comparing a tag: ``constraint_type`` is gone as a field, and what
        the production keeps in its place is a property that raises
        ``AttributeError`` and names the branch. That is the point of the split
        -- the kind is a class, so it cannot be misspelled.

        ClickHouse has two table-level constraint forms and neither is in the
        SQL-standard set this used to dispatch on: ``CONSTRAINT name CHECK
        <expr>`` and ``CONSTRAINT name ASSUME <expr>``
        (https://clickhouse.com/docs/reference/statements/create/table#constraints).
        Only ``PRIMARY KEY`` is formatted from the standard set.

        ``UNIQUE``, ``FOREIGN KEY`` and ``EXCLUDE`` refuse rather than emit, and
        the reasons are not symmetric:

        * ``UNIQUE (col)`` is a ``SYNTAX_ERROR`` on 26.7.3.19 -- ``Code: 62.
          Syntax error: failed at position 50 ((): (col)). Expected one of: NULL,
          NOT, DEFAULT, MATERIALIZED, EPHEMERAL, ALIAS, AUTO_INCREMENT, TTL,
          PRIMARY KEY, data type, identifier. (SYNTAX_ERROR)`` -- so formatting it
          would be an error the caller sees immediately.
        * ``FOREIGN KEY`` **without** a ``CONSTRAINT`` name is *accepted and
          silently discarded*, and that is why it refuses. Measured on
          26.7.3.19: ``CREATE TABLE c (id UInt32, pid UInt32, FOREIGN KEY (pid)
          REFERENCES p(id)) ENGINE = MergeTree ORDER BY id`` succeeds, but
          ``SHOW CREATE TABLE c`` reports no foreign key,
          ``system.tables.create_table_query`` does not contain the string
          ``FOREIGN``, an orphan row inserts and reads back fine, and dropping
          the referenced parent also succeeds. (The *named* form ``CONSTRAINT fk
          FOREIGN KEY ...`` is a ``SYNTAX_ERROR`` expecting ``CHECK`` or
          ``ASSUME``, as are the inline column-level ``REFERENCES p(id)`` and
          the form written after the storage clauses.)

          So emitting it would be the worst of the three outcomes: no error at
          DDL time, no record in the schema, and no enforcement at write time.
          The referential-integrity bug would surface in production data with
          nothing in the server's metadata to explain it. Refusing turns that
          into an ``UnsupportedFeatureError`` at the point of declaration.

        Raises:
            TypeError: the FOREIGN KEY branch's referenced object is not a
                :class:`Table`. The check runs before the kind dispatch so the
                error names the wrong type rather than reporting FOREIGN KEY as
                unsupported, which is a different mistake and sends the caller
                looking in the wrong place.
        """
        from rhosocial.activerecord.backend.expression.statements import (
            TableCheckConstraint,
            TableExcludeConstraint,
            TableForeignKeyConstraint,
            TablePrimaryKeyConstraint,
            TableUniqueConstraint,
        )

        branch = expr.branch
        if isinstance(branch, TableForeignKeyConstraint):
            foreign_key_table = branch.references[0]
            if foreign_key_table is not None and not isinstance(foreign_key_table, Table):
                raise TypeError(
                    f"TableForeignKeyConstraint.references must pair a Table with "
                    f"its columns, got {type(foreign_key_table).__name__}"
                )

        parts: List[str] = []
        params: List[Any] = []

        if expr.name:
            parts.append(f"CONSTRAINT {self.format_identifier(expr.name)}")

        if isinstance(branch, TablePrimaryKeyConstraint):
            if branch.columns:
                cols_str = ", ".join(self.format_identifier(c) for c in branch.columns)
                parts.append(f"PRIMARY KEY ({cols_str})")
        elif isinstance(branch, TableCheckConstraint):
            branch_sql, branch_params = self.format_table_check_constraint(branch)
            parts.append(branch_sql)
            params.extend(branch_params)
        elif isinstance(branch, TableUniqueConstraint):
            raise UnsupportedFeatureError(
                self.name,
                "UNIQUE table constraint",
                suggestion="ClickHouse does not support UNIQUE constraints.",
            )
        elif isinstance(branch, TableForeignKeyConstraint):
            raise UnsupportedFeatureError(
                self.name,
                "FOREIGN KEY constraint",
                suggestion=(
                    "ClickHouse does not support FOREIGN KEY constraints, and an "
                    "unnamed FOREIGN KEY (...) REFERENCES ... clause is accepted and "
                    "then silently discarded, so emitting one would produce a schema "
                    "with no foreign key and no enforcement. Maintain referential "
                    "integrity in the application, or use CONSTRAINT ... CHECK."
                ),
            )
        elif isinstance(branch, TableExcludeConstraint):
            raise UnsupportedFeatureError(
                self.name,
                "EXCLUDE table constraint",
                suggestion=(
                    "ClickHouse's table-constraint grammar is CHECK and ASSUME; the "
                    "server prints 'Expected one of: CHECK, ASSUME.' for every third "
                    "kind (Code 62, measured on 26.7.3.19)."
                ),
            )

        # The production-level traits. ClickHouse has no spelling for either, so
        # both refuse here rather than being dropped silently; formatting them
        # explicitly is what keeps the override faithful to core's shape.
        if (
            expr.deferrable
            or expr.not_deferrable
            or expr.initially_deferred
            or expr.initially_immediate
        ):
            raise UnsupportedFeatureError(self.name, "DEFERRABLE / INITIALLY table constraint")
        enforcement = self.format_constraint_enforcement(expr)
        if enforcement:
            parts.append(enforcement)

        return " ".join(parts), tuple(params)

    def format_index_definition(self, expr: "IndexDefinition") -> Tuple[str, tuple]:
        """Format an inline data-skipping INDEX definition (ClickHouse-specific).

        Formats ``INDEX <name> (<columns>) TYPE <type> GRANULARITY <n>``; the
        granularity is taken from :class:`ClickHouseIndexDefinition` and defaults
        to 1 for a plain ``IndexDefinition``.
        """
        from ..expression.objects.index import ClickHouseIndexDefinition

        if expr.unique:
            raise UnsupportedFeatureError(
                self.name, "UNIQUE index", suggestion="ClickHouse cannot enforce unique indexes."
            )
        parts = ["INDEX", self.format_identifier(expr.name)]
        cols_str = ", ".join(self.format_identifier(c) for c in expr.columns)
        parts.append(f"({cols_str})")
        idx_type = expr.type if expr.type else "minmax"
        parts.append(f"TYPE {idx_type}")
        granularity = expr.granularity if isinstance(expr, ClickHouseIndexDefinition) else 1
        parts.append(f"GRANULARITY {granularity}")
        return " ".join(parts), ()

    def supports_if_not_exists_table(self) -> bool:
        """True: ``CREATE TABLE [IF NOT EXISTS] [db.]name ...``.

        Official reference (CREATE TABLE):
        https://clickhouse.com/docs/sql-reference/statements/create/table
        """
        return True

    def supports_if_exists_table(self) -> bool:
        """True: ``DROP TABLE [IF EXISTS] [db.]name ...``.

        Official reference (DROP, DROP TABLE):
        https://clickhouse.com/docs/sql-reference/statements/drop
        """
        return True

    def supports_drop_table_cascade(self) -> bool:
        """ClickHouse DROP TABLE has no CASCADE spelling (measured: Code 62).

        Declared here, on the mixin that precedes core's ``TableMixin`` in the
        MRO: declared on ``ClickHouseConstraintMixin`` (which follows it) the
        answer would be shadowed by the generic ``True`` and the formatter
        would format SQL the server rejects.
        """
        return False

    def supports_drop_table_restrict(self) -> bool:
        """ClickHouse DROP TABLE has no RESTRICT spelling (measured: Code 62)."""
        return False

    def supports_temporary_table(self) -> bool:
        """Whether CREATE TEMPORARY TABLE is supported."""
        return True

    def supports_rename_table(self) -> bool:
        """Whether RENAME TABLE is supported."""
        return True

    # ``supports_rename_column`` is not declared here: ``ClickHouseDialect``
    # owns it as a version gate (``version_at_least((21, 1, 0))``). A plain
    # ``True`` on this mixin would be a second, contradicting home for the same
    # probe, and the dialect's class-body method is the one the MRO resolves.
    # Official reference, ``ALTER TABLE ... RENAME COLUMN [IF EXISTS] name TO
    # new_name``: https://clickhouse.com/docs/sql-reference/statements/alter/column

    def supports_ilike(self) -> bool:
        """ClickHouse supports ILIKE operator."""
        return True
