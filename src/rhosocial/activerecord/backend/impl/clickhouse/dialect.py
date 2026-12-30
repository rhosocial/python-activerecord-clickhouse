# src/rhosocial/activerecord/backend/impl/clickhouse/dialect.py
"""
ClickHouse backend SQL dialect implementation.

This dialect implements protocols for features that ClickHouse actually supports,
based on the ClickHouse version provided at initialization.
"""

from typing import List, Optional, Tuple

from rhosocial.activerecord.backend.dialect.base import SQLDialectBase

# The object tree: each *NameMixin formats one object kind and inherits
# NamespaceMixin for the namespace levels, so they precede it.
# ColumnAttributeSupport gained two members that no longer come from
# DDLColumnMixin. Compose core's standalone mixin so ClickHouseDialect still
# satisfies the protocol structurally; it precedes DDLColumnMixin's
# format_column_attributes() caller in the MRO.
# ``LPAD``/``RPAD``/``REPEAT`` are nodes with default formatters, and ClickHouse
# spells all three natively -- the aliases ``lpad``/``rpad`` of
# ``leftPad``/``rightPad`` (21.8+) and ``repeat`` (20.1+) -- so the shared
# defaults are the answer for those three and no override is needed.
# ``TRIM`` is the one that differs; see ClickHouseTrimMixin.
from rhosocial.activerecord.backend.dialect.mixins import (
    ArrayMixin,
    AutoIncrementColumnMixin,
    CollationMixin,
    ColumnAttributeMixin,
    ConstraintMixin,
    CTEMixin,
    DatabaseNameMixin,
    DateTimeMixin,
    DDLColumnMixin,
    DMLMixin,
    DomainMixin,
    DQLMixin,
    ExplainMixin,
    ExpressionMixin,
    ForeignTableObjectMixin,
    GraphMixin,
    IdentityColumnMixin,
    IndexMixin,
    IndexObjectMixin,
    IntrospectionMixin,
    JoinMixin,
    JSONMixin,
    LateralJoinMixin,
    LpadMixin,
    MaterializedViewObjectMixin,
    MergeMixin,
    NamespaceMixin,
    PartitionMixin,
    PredicateMixin,
    PropertyGraphNameMixin,
    RelationSourceMixin,
    RepeatMixin,
    RoutineObjectMixin,
    RpadMixin,
    SchemaNameMixin,
    SequenceObjectMixin,
    SetOperationMixin,
    SynonymObjectMixin,
    TableMixin,
    TableObjectMixin,
    TemporalTableMixin,
    TransactionControlMixin,
    TriggerMixin,
    TriggerObjectMixin,
    TrimMixin,
    TruncateMixin,
    TypeObjectMixin,
    UpsertMixin,
    UserDefinedTypeMixin,
    ViewMixin,
    ViewObjectMixin,
    WindowFunctionMixin,
)

# New feature-specific ClickHouse mixins. ``ClickHouseMaterializedViewMixin``
# overrides ``ClickHouseViewMixin`` and core's ``ViewMixin`` for MV DDL.
# TRIM differs and is overridden by ClickHouseTrimMixin (above): the direction
# is the function name, and the no-characters ANSI form the default formats is
# a syntax error here.
from .mixins import (
    ClickHouseMaterializedViewMixin,  # MV DDL overrides ClickHouseViewMixin and ViewMixin
)
from .mixins import (
    ClickHouseAdminCommandMixin,
    ClickHouseArrayMixin,
    ClickHouseAutoIncrementColumnMixin,
    ClickHouseCollationMixin,
    ClickHouseColumnTypeMixin,
    ClickHouseCommentMixin,
    ClickHouseConstraintMixin,
    ClickHouseCTEMixin,
    ClickHouseDatabaseMixin,
    ClickHouseDateTimeMixin,
    ClickHouseDDLColumnMixin,
    ClickHouseDMLOperationMixin,
    ClickHouseDQLMixin,
    ClickHouseExplainMixin,
    ClickHouseFullTextSearchMixin,
    ClickHouseFunctionMixin,
    ClickHouseGroupingMixin,
    ClickHouseIndexMixin,
    ClickHouseIntrospectionMixin,
    ClickHouseJoinMixin,
    ClickHouseJsonDualityViewMixin,
    ClickHouseJSONFunctionMixin,
    ClickHouseLiteralValueMixin,
    ClickHouseLoadXMLLMixin,
    ClickHouseLockingMixin,
    ClickHouseMaintenanceMixin,
    ClickHouseMicrosecondTimestampMixin,
    ClickHouseModifyColumnMixin,
    ClickHouseModifyConstraintMixin,
    ClickHouseTTLMixin,
    ClickHouseMaterializeMixin,
    ClickHouseNamespaceMixin,
    ClickHouseOptimizerHintMixin,
    ClickHousePartitionMixin,
    ClickHousePartitionSelectionMixin,
    ClickHouseQualifyClauseMixin,
    ClickHouseQueryClauseMixin,
    ClickHouseRenameTableMixin,
    ClickHouseReturningMixin,
    ClickHouseRoutineMixin,
    ClickHouseSequenceMixin,
    ClickHouseSetOperationMixin,
    ClickHouseSpatialMixin,
    ClickHouseStatusQueryMixin,
    ClickHouseTableEngineMixin,
    ClickHouseTableMixin,
    ClickHouseTableStatementMixin,
    ClickHouseTransactionMixin,
    ClickHouseTriggerMixin,
    ClickHouseTrimMixin,
    ClickHouseTruncateMixin,
    ClickHouseTypeSupportMixin,
    ClickHouseUpsertMixin,
    ClickHouseViewMixin,
    ClickHouseWildcardMixin,
    ClickHouseWindowMixin,
)
from .reserved_words import CLICKHOUSE_RESERVED_WORDS
from .show.dialect import ClickHouseShowDialectMixin
from .suggestion import (
    ClickHouseBatchLimitsSuggestionMixin,
    ClickHouseColumnReorderSuggestionMixin,
    ClickHouseCreateTableLayoutSuggestionMixin,
    ClickHouseCreateTableSuggestionMixin,
    ClickHouseAlterTableSuggestionMixin,
    ClickHouseDataTypeSuggestionsMixin,
    ClickHouseDMLReturningSuggestionMixin,
    ClickHouseUpsertSuggestionMixin,
    ClickHouseDropTableSuggestionMixin,
    ClickHouseGeneratedKeySuggestionMixin,
    ClickHouseIndexTypeSuggestionMixin,
    ClickHouseOLAPMaterializedViewSuggestionMixin,
    ClickHouseOLAPMutationCostSuggestionMixin,
    ClickHouseOLAPPartitionOrderSuggestionMixin,
    ClickHousePartitionAddSuggestionMixin,
    ClickHousePartitionAttachSuggestionMixin,
    ClickHousePartitionBuildSuggestionMixin,
    ClickHousePartitionDetachSuggestionMixin,
    ClickHousePartitionDropSuggestionMixin,
    ClickHousePartitionMergeSuggestionMixin,
    ClickHousePartitionMoveSuggestionMixin,
    ClickHousePartitionRemovePartitioningSuggestionMixin,
    ClickHousePartitionRetentionSuggestionMixin,
    ClickHousePartitionSchemeChangeSuggestionMixin,
    ClickHousePartitionSplitSuggestionMixin,
    ClickHousePartitionTableDropSuggestionMixin,
    ClickHouseStringConcatenationSuggestionMixin,
    ClickHouseTableConstraintChangeSuggestionMixin,
    ClickHouseTableIndexChangeSuggestionMixin,
    ClickHouseTableReshapeSuggestionMixin,
)


def _escape_backticks(identifier: str) -> str:
    """Double each backtick in a single identifier atom, by character scan."""
    escaped: List[str] = []
    for char in identifier:
        escaped.append("``" if char == "`" else char)
    return "".join(escaped)


class ClickHouseDialect(
    # Backend suggestions first: no core mixin may shadow their answers. The
    # eight partition-suggestion mixins are the sole owners of ClickHouse's
    # ``suggest_partition_*`` "how" answers (one per lifecycle point, mirroring
    # the firebird/sqlite suggestion package layout). The four change-point
    # mixins answer the migration planner's column-reorder, constraint-change,
    # index-change and partition-scheme-change points. The layout mixin reads
    # the same capability switches the table mixin answers further down, the
    # generated-key mixin reports that a snowflake id is carried by the plain
    # integer column type (no server-side identity clause exists) and refuses a
    # server-side preference outright, and the DML-returning mixin reports the
    # injected id for a generated key and refuses a read-back for any other key,
    # because the engine has neither RETURNING nor a transaction to make a
    # follow-up stable. The batch-limits mixin states no static ceiling: the
    # engine's bounds are runtime settings (query size and AST size), not a
    # portable parameter count.
    ClickHouseBatchLimitsSuggestionMixin,
    ClickHouseColumnReorderSuggestionMixin,
    ClickHouseTableConstraintChangeSuggestionMixin,
    ClickHouseTableIndexChangeSuggestionMixin,
    ClickHousePartitionSchemeChangeSuggestionMixin,
    ClickHouseGeneratedKeySuggestionMixin,
    ClickHouseIndexTypeSuggestionMixin,
    ClickHouseDMLReturningSuggestionMixin,
    # The conflict question: the engine enforces no uniqueness, so there is no
    # INSERT conflict to answer and the refusal names no route at all.
    ClickHouseUpsertSuggestionMixin,
    ClickHouseCreateTableLayoutSuggestionMixin,
    ClickHouseStringConcatenationSuggestionMixin,
    ClickHousePartitionBuildSuggestionMixin,
    ClickHousePartitionTableDropSuggestionMixin,
    ClickHousePartitionRemovePartitioningSuggestionMixin,
    ClickHousePartitionAddSuggestionMixin,
    ClickHousePartitionAttachSuggestionMixin,
    ClickHousePartitionDropSuggestionMixin,
    ClickHousePartitionDetachSuggestionMixin,
    ClickHousePartitionMoveSuggestionMixin,
    ClickHousePartitionSplitSuggestionMixin,
    ClickHousePartitionMergeSuggestionMixin,
    ClickHousePartitionRetentionSuggestionMixin,
    ClickHouseCreateTableSuggestionMixin,
    ClickHouseAlterTableSuggestionMixin,
    ClickHouseDropTableSuggestionMixin,
    # The reshape, swap and copy answers own ClickHouse's shadow-rebuild route.
    # Listed here, ahead of every core mixin, because no core mixin supplies
    # these methods and a backend placed after the class it overrides never wins.
    ClickHouseTableReshapeSuggestionMixin,
    # The bases below come in bundles: a backend mixin, then the core bundle
    # it stands in for. The backend's answer has to come first -- a mixin
    # placed after the class it overrides never wins -- so a new mixin goes
    # immediately before the core mixin it overrides, and the pairing is read
    # off the list. Two positions sit outside that pairing and are called out
    # where they occur: a mixin that overrides a method ``SQLDialectBase``
    # defines has to precede the base, and a mixin that subclasses a core
    # mixin has to precede it too (C3: a subclass precedes its base).
    # Ahead of SQLDialectBase, unlike every other mixin in this list. Those
    # add methods the base does not have, so their position is a readability
    # choice; this one overrides ``format_literal`` -- ClickHouse's two
    # tier-2 spellings, unhex for bytes and the bare quoted text for UUID --
    # and a mixin placed after the class it overrides never wins.
    ClickHouseLiteralValueMixin,
    # Overrides the microsecond-timestamp switch SQLDialectBase declares, and
    # carries the group's one-check gate validator the protocol now requires.
    ClickHouseMicrosecondTimestampMixin,
    SQLDialectBase,
    # ClickHouse's own answer to the row-source capabilities core's
    # RelationSourceMixin supplies. It precedes that mixin because a mixin
    # placed after the class it overrides never wins -- and this one was
    # after it, so the override was dead code and core's default answered
    # for ClickHouse.
    ClickHouseTableStatementMixin,
    RelationSourceMixin,
    # The object tree: each *NameMixin formats one object kind and inherits
    # NamespaceMixin for the namespace levels, so they precede it. Both sit
    # ahead of the DDL mixins because naming an object and changing one are
    # independent capabilities.
    TableObjectMixin,
    ViewObjectMixin,
    MaterializedViewObjectMixin,
    ForeignTableObjectMixin,
    IndexObjectMixin,
    SequenceObjectMixin,
    TriggerObjectMixin,
    RoutineObjectMixin,
    TypeObjectMixin,
    SynonymObjectMixin,
    SchemaNameMixin,
    DatabaseNameMixin,
    PropertyGraphNameMixin,
    # ClickHouse has a database and no inner schema, so the catalog switches
    # answer True and ``supports_schema_qualification`` keeps its default
    # False: a name carrying a schema is reported rather than formatted as a
    # namespace ClickHouse does not have.
    #
    # ORDER IS LOAD-BEARING. This mixin also spells the name in
    # this mixin answers the two catalog switches True -- rather than core's
    # default False -- and spells the one level it has in
    # ``format_qualified_name``. C3 linearisation gives the earlier name in
    # this list priority, so it must stay AHEAD of ``NamespaceMixin``, whose
    # defaults are no catalog and a two-slot spelling. Listed after it,
    # ``CREATE TABLE analytics.users`` silently formats as ``users``: the
    # statement is still well-formed, so nothing about the SQL looks wrong and
    # only a test asserting the qualified spelling catches it.
    ClickHouseNamespaceMixin,
    NamespaceMixin,
    # ClickHouse-specific mixins (must come before corresponding global mixins to override)
    ClickHouseCollationMixin,
    CollationMixin,
    ClickHouseCTEMixin,
    CTEMixin,
    ClickHouseWindowMixin,
    WindowFunctionMixin,
    ClickHouseJSONFunctionMixin,
    JSONMixin,
    ClickHouseGroupingMixin,
    ClickHouseArrayMixin,
    ArrayMixin,
    ClickHouseExplainMixin,
    ExplainMixin,
    GraphMixin,
    ClickHouseLockingMixin,
    MergeMixin,
    # QUALIFY is its own domain in core (``QualifyClauseMixin``), split out of
    # ``TemporalTableMixin`` when the two stopped answering the same question.
    # The backend mixin is listed beside the generic pair it answers for.
    ClickHouseQualifyClauseMixin,
    TemporalTableMixin,
    ClickHouseFullTextSearchMixin,
    ClickHouseTriggerMixin,
    TriggerMixin,
    ClickHouseDMLOperationMixin,
    ClickHouseUpsertMixin,
    UpsertMixin,
    LateralJoinMixin,
    ClickHouseJoinMixin,
    JoinMixin,
    ClickHouseMaterializedViewMixin,  # MV DDL must precede ClickHouseViewMixin and ViewMixin
    ClickHouseViewMixin,
    ViewMixin,
    ClickHouseDatabaseMixin,
    ClickHouseIndexMixin,
    IndexMixin,
    # No core SequenceMixin here, and its absence is deliberate rather than an
    # oversight: ClickHouse has no sequence object, so CREATE / DROP / ALTER
    # SEQUENCE is not a statement the server parses -- and the core formatters
    # never consult supports_sequence(), so inheriting them would format
    # well-formed SQL ClickHouse would refuse rather than refuse it here.
    # Leaving the mixin out makes the absence structural: the dispatch finds no
    # formatter and raises UnsupportedFeatureError naming the dialect and the
    # statement. ClickHouseSequenceMixin just below stays, because the two
    # switches it answers are the ones ClickHouse states for itself; and
    # SequenceObjectMixin above stays too, because naming an object and creating
    # one are different jobs -- a Sequence is still accepted as an identifier
    # and Sequence(dialect, "s").to_sql() keeps formatting.
    ClickHouseSequenceMixin,
    ClickHouseAutoIncrementColumnMixin,
    AutoIncrementColumnMixin,
    # IdentityColumnMixin carries the fail-closed identity formatter and the
    # seven probes; ClickHouse answers the mechanism probe False above, so the
    # clause is refused by name instead of formatted and rejected by the server.
    # Added after the namespace pair on purpose: it cannot disturb the MRO
    # order that keeps ClickHouseNamespaceMixin ahead of NamespaceMixin.
    IdentityColumnMixin,
    ClickHousePartitionMixin,
    ClickHousePartitionSelectionMixin,
    PartitionMixin,
    ClickHouseTransactionMixin,
    ClickHouseTableMixin,
    ClickHouseRenameTableMixin,
    ClickHouseCommentMixin,
    ClickHouseModifyConstraintMixin,
    ClickHouseTTLMixin,
    ClickHouseMaterializeMixin,
    # Before TableMixin, and the position is load-bearing rather than tidy:
    # core's TableMixin answers supports_add_column_if_not_exists,
    # supports_drop_column_if_exists and supports_drop_constraint_if_exists
    # False, while ClickHouse parses all three (see ClickHouseDDLColumnMixin,
    # which quotes the reference for each). C3 linearisation gives the earlier
    # name in this list priority, so a backend mixin placed after the core one
    # never wins -- which is how this one came to be listed below and those
    # three probes resolved to core's defaults, reporting an engine that refuses
    # clauses it accepts.
    ClickHouseConstraintMixin,
    ClickHouseDDLColumnMixin,
    TableMixin,
    ClickHouseTruncateMixin,
    TruncateMixin,
    ConstraintMixin,
    ClickHouseSpatialMixin,
    ClickHouseIntrospectionMixin,
    ClickHouseStatusQueryMixin,
    ClickHouseShowDialectMixin,
    ClickHouseModifyColumnMixin,
    ClickHouseJsonDualityViewMixin,
    # Suggested data types: the DDL half of the type answer. Ahead of the
    # mixin that supplies the DataType defaults, so this dialect's answers win
    # the C3 lookup instead of core's NotImplementedError.
    ClickHouseDataTypeSuggestionsMixin,
    # The three proprietary OLAP advice points: storage-model decisions this
    # backend owns. No core mixin answers these, so their position here is a
    # readability choice rather than a C3 override.
    ClickHouseOLAPPartitionOrderSuggestionMixin,
    ClickHouseOLAPMutationCostSuggestionMixin,
    ClickHouseOLAPMaterializedViewSuggestionMixin,
    ClickHouseTypeSupportMixin,
    UserDefinedTypeMixin,
    DomainMixin,
    ClickHouseOptimizerHintMixin,
    ClickHouseMaintenanceMixin,
    ClickHouseRoutineMixin,
    ClickHouseLoadXMLLMixin,
    ClickHouseAdminCommandMixin,
    ClickHouseTableEngineMixin,
    ClickHouseQueryClauseMixin,
    IntrospectionMixin,
    # Global new mixins
    PredicateMixin,
    # Before ExpressionMixin: the wildcard split gave the row-count position its
    # own formatter, and ClickHouse spells ``COUNT(DISTINCT *)`` where core
    # spells ``*``. C3 gives the earlier name in this list priority, so this must
    # stay ahead of ``ExpressionMixin`` or the override would never be reached.
    ClickHouseWildcardMixin,
    # Before ExpressionMixin for the same reason: this carries ClickHouse's
    # ``lengthUTF8`` answer for ``CHAR_LENGTH`` (the engine's LENGTH counts
    # bytes), and ExpressionMixin inherits the core's FunctionCallMixin
    # whose ``LENGTH`` default it replaces. Listed after it, the override
    # would be dead code -- which is what it was until the MRO was checked.
    ClickHouseFunctionMixin,
    ExpressionMixin,
    ClickHouseDateTimeMixin,
    DateTimeMixin,
    ClickHouseDQLMixin,
    DQLMixin,
    # ClickHouseDDLColumnMixin is not repeated here: it is listed further up,
    # ahead of TableMixin, because the probes it overrides are TableMixin's.
    DDLColumnMixin,
    ColumnAttributeMixin,
    # ClickHouse's DML grammar has no RETURNING clause, and three of the core
    # ReturningMixin defaults are True. This must precede DMLMixin, which
    # brings ReturningMixin in; a mixin placed after the class it overrides
    # never wins.
    ClickHouseReturningMixin,
    DMLMixin,
    TransactionControlMixin,
    ClickHouseSetOperationMixin,
    SetOperationMixin,
    # Column types: core deleted the old column-type mixin, so this backend mixin now
    # stands alone as the sole answer for the twenty-four-entry table.
    ClickHouseColumnTypeMixin,
    # TRIM is the one of the four string nodes ClickHouse spells differently:
    # the direction lives in the function name, so ClickHouseTrimMixin must
    # outrank core's TrimMixin in the MRO. LPAD, RPAD and REPEAT are the
    # shared spellings verbatim here.
    ClickHouseTrimMixin,
    LpadMixin,
    RepeatMixin,
    RpadMixin,
    TrimMixin,
):
    """
    ClickHouse dialect implementation that adapts to the ClickHouse version.

    ClickHouse features and support:
    - Native JSON type and JSONExtract function family
    - Window functions and window frame clauses
    - CTEs (Common Table Expressions), recursive and materialized
    - Native Array / Map / Tuple types with array constructor and access
    - Advanced grouping (WITH ROLLUP / WITH CUBE / GROUPING SETS)
    - UNION / UNION ALL / INTERSECT / EXCEPT set operations
    - Materialized views, table partitioning, skip indexes
    - INSERT ... RETURNING (no UPDATE/DELETE RETURNING)
    - QUALIFY clause, ILIKE operator

    Not supported (reported via supports_* = False, callers fail fast):
    - Transactions (BEGIN/COMMIT/ROLLBACK, savepoints)
    - FOREIGN KEY / UNIQUE constraints, CHECK constraints
    - Triggers, sequences, UPSERT / ON CONFLICT / INSERT IGNORE / REPLACE
    - FOR UPDATE row locking, LATERAL JOIN, MERGE, generated columns
    """

    #: This class is the composition skeleton; it aggregates statement kinds.
    __capability_kind__ = "container"

    #: Optional cluster name carried into ``ON CLUSTER`` DDL when set. The
    #: suggestion layer reads it instead of guessing at a request field.
    on_cluster: Optional[str] = None

    def __init__(self, version: Optional[Tuple[int, int, int]] = None):
        """
        Initialize ClickHouse dialect with specific version.

        Args:
            version: ClickHouse version tuple (major, minor, patch).
                If None, the dialect must be adapted via
                backend.introspect_and_adapt() before version-dependent
                features can be used.
        """
        super().__init__()
        self._reserved_words = CLICKHOUSE_RESERVED_WORDS
        if version is not None:
            self.version = version

    def get_parameter_placeholder(self, position: int = 0) -> str:
        """ClickHouse uses '%s' for placeholders."""
        return "%s"

    def get_server_version(self) -> Tuple[int, int, int]:
        """Return the ClickHouse version this dialect is configured for."""
        return self.version

    def create_schema_differ(self):
        """Return the ClickHouse schema differ (ordinal-position aware)."""
        from rhosocial.activerecord.backend.impl.clickhouse.schema.differ import (
            ClickHouseSchemaDiffer,
        )

        return ClickHouseSchemaDiffer()

    def escape_sql_string(self, value: str) -> str:
        """Escape string for ClickHouse.

        ClickHouse by default treats backslash as an escape character.
        This method properly escapes backslashes first, then single quotes.

        Args:
            value: The string value to escape

        Returns:
            Escaped string safe for use in ClickHouse SQL statements
        """
        value = value.replace("\\", "\\\\")
        value = value.replace("'", "''")
        return value

    def supports_json_type(self) -> bool:
        """ClickHouse has a native JSON type."""
        return True

    def format_identifier(self, identifier: str, need_quote: bool = True) -> str:
        """
        Format identifier using ClickHouse's backtick quoting mechanism.

        Args:
            identifier: Raw identifier string
            need_quote: Whether the identifier needs quoting

        Returns:
            Quoted identifier with escaped internal backticks
        """
        if not need_quote:
            if self.is_reserved_word(identifier):
                import warnings

                from rhosocial.activerecord.backend.warnings import IdentifierQuotingWarning

                warnings.warn(
                    f"Identifier '{identifier}' is a reserved word in {self.name} "
                    f"and may cause SQL errors without quoting.",
                    IdentifierQuotingWarning,
                    stacklevel=2,
                )
            return identifier
        escaped = _escape_backticks(identifier)
        return f"`{escaped}`"

    def supports_drop_column(self) -> bool:
        """ClickHouse supports ``ALTER TABLE ... DROP COLUMN``.

        Core's ``ConstraintMixin`` answers False by default, which made the
        shared testsuite's unconditional plain-form DROP COLUMN formatting test
        fail. The engine has supported the clause on every version this backend
        targets, so the honest answer is True; the dialect's core formatter
        then formats it. Declared here, ahead of ``ConstraintMixin`` in the
        MRO, because placing it on a backend mixin below it would be dead code.
        """
        return True

    def supports_alter_column_type(self) -> bool:
        """Whether ClickHouse accepts the SQL-standard ``ALTER COLUMN ... SET DATA TYPE``.

        It does not: ClickHouse spells a type change as ``MODIFY COLUMN name
        type``. The intent "a type can be changed" is answered True by
        ``supports_modify_column``; this probe names the standard spelling the
        shared ``AlterColumnAction`` node formats, so it answers False here and
        the formatter refuses instead of emitting grammar ClickHouse rejects.
        """
        return False

    def supports_rename_column(self) -> bool:
        """``ALTER TABLE ... RENAME COLUMN`` exists from ClickHouse 21.1."""
        return self.version_at_least((21, 1, 0))

    def supports_alter_column_default(self) -> bool:
        """ClickHouse spells defaults ``ALTER COLUMN c DEFAULT expr`` / ``MODIFY COLUMN c REMOVE DEFAULT``."""
        return True

    def supports_alter_column_nullability(self) -> bool:
        """ClickHouse has no ``SET/DROP NOT NULL`` clause; nullability is a type (``Nullable(T)``)."""
        return False

    def supports_alter_table_index_actions(self) -> bool:
        """False for the shared AddIndexAction/DropIndexAction spelling.

        ClickHouse has ``ALTER TABLE ... ADD/DROP INDEX``, but ADD takes an
        expression plus TYPE/GRANULARITY rather than MySQL's ``name (columns)``
        body. The alter-table suggestion supplies the dedicated
        ``ClickHouseAddIndexStatement`` / ``ClickHouseDropIndexStatement``; the
        shared action is not a spelling this backend accepts.
        """
        return False

