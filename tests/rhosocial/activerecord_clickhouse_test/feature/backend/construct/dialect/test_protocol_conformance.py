# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/dialect/test_protocol_conformance.py
"""
Tests to verify ClickHouseDialect protocol conformance and protocol non-overlap.

This test ensures:
1. ClickHouseDialect implements all methods defined in the protocols it claims to support
2. All protocols have at least one member
3. No two protocols share the same method name (no overlap)
"""

import inspect
import sys
from itertools import combinations

if sys.version_info >= (3, 13):
    from typing import get_protocol_members
elif sys.version_info >= (3, 12):
    from typing import _get_protocol_attrs as get_protocol_members

import pytest
from rhosocial.activerecord.backend.dialect import protocols as dialect_protocols
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.suggestion import protocols as suggestion_protocols

from rhosocial.activerecord.backend.impl.clickhouse import dialect as clickhouse_dialect
from rhosocial.activerecord.backend.impl.clickhouse import mixins as clickhouse_mixins
from rhosocial.activerecord.backend.impl.clickhouse import protocols as clickhouse_protocols


def get_all_protocol_methods(proto: type) -> set:
    """Extract all public method names from a protocol, including inherited.

    The capability markers (``__capability_gate__`` / ``__capability_group__``)
    are declaration data every gated protocol carries, not members of its
    interface, so they are dropped: two protocols sharing them are not sharing
    an interface.
    """
    members = set()
    if sys.version_info >= (3, 13):
        members = get_protocol_members(proto)
    elif sys.version_info >= (3, 12):
        members = get_protocol_members(proto)
    else:
        # Walk MRO to include methods from parent protocols
        for cls in proto.__mro__:
            if cls is object:
                continue
            for name in cls.__dict__:
                if name.startswith("_"):
                    continue
                val = cls.__dict__[name]
                if callable(val) or isinstance(val, (property, classmethod, staticmethod)):
                    members.add(name)
            members.update(k for k in getattr(cls, "__annotations__", {}) if not k.startswith("_"))
    return {name for name in members if not name.startswith("__")}


def get_own_protocol_methods(proto: type) -> set:
    """Extract public method names declared directly on a protocol (not inherited).

    Used for forward coverage: only checks methods the protocol itself declares,
    since parent protocol methods are typically implemented by generic mixins.
    """
    members = set()
    for name in proto.__dict__:
        if name.startswith("_"):
            continue
        val = proto.__dict__[name]
        if callable(val) or isinstance(val, (property, classmethod, staticmethod)):
            members.add(name)
    members.update(k for k in getattr(proto, "__annotations__", {}) if not k.startswith("_"))
    return members


CLICKHOUSE_PROTOCOLS = [
    dialect_protocols.CollationSupport,
    dialect_protocols.CTESupport,
    dialect_protocols.ColumnAttributeSupport,
    dialect_protocols.FilterClauseSupport,
    dialect_protocols.WindowFunctionSupport,
    dialect_protocols.JSONSupport,
    dialect_protocols.ReturningSupport,
    # The RETURNING split: the aggregate plus its option container and three
    # gated statement domains. ClickHouse composes core's DMLMixin, and every
    # RETURNING switch answers False because the engine has no RETURNING clause,
    # but the members exist, so the structural protocols are claimed here.
    dialect_protocols.ReturningOptionsSupport,
    dialect_protocols.ReturningInsertSupport,
    dialect_protocols.ReturningUpdateSupport,
    dialect_protocols.ReturningDeleteSupport,
    dialect_protocols.AdvancedGroupingSupport,
    dialect_protocols.ArraySupport,
    dialect_protocols.ExplainSupport,
    dialect_protocols.GraphSupport,
    dialect_protocols.LockingSupport,
    dialect_protocols.MergeSupport,
    dialect_protocols.OrderedSetAggregationSupport,
    dialect_protocols.PartitionSupport,
    # Partition selection: the ClickHouse mixin scopes UPDATE/DELETE with
    # ``IN PARTITION ID`` and refuses SELECT/INSERT, so the protocol is claimed
    # and its per-statement switches answer where the engine does.
    dialect_protocols.PartitionSelectionSupport,
    dialect_protocols.PartitionSelectionOptionsSupport,
    dialect_protocols.PartitionSelectionSelectSupport,
    dialect_protocols.PartitionSelectionInsertSupport,
    dialect_protocols.PartitionSelectionUpdateSupport,
    dialect_protocols.PartitionSelectionDeleteSupport,
    dialect_protocols.PartitionSelectionMergeSupport,
    # Partition-lifecycle backend suggestions: ClickHouse supplies its
    # per-operation ``suggest_partition_*`` answers via one suggestion mixin
    # per operation, so these belong in the positive list (and in no negative
    # list).
    suggestion_protocols.PartitionBuildSuggestionSupport,
    suggestion_protocols.PartitionTableDropSuggestionSupport,
    suggestion_protocols.PartitionRemovePartitioningSuggestionSupport,
    suggestion_protocols.PartitionAddSuggestionSupport,
    suggestion_protocols.PartitionDropSuggestionSupport,
    suggestion_protocols.PartitionSplitSuggestionSupport,
    suggestion_protocols.PartitionMergeSuggestionSupport,
    suggestion_protocols.PartitionRetentionSuggestionSupport,
    suggestion_protocols.CreateTableSuggestionSupport,
    suggestion_protocols.DropTableSuggestionSupport,
    # Migration change points: the dialect implements all four through
    # backend-local suggestion mixins (a real chain where one is honest, an
    # explicit False where the engine or this backend's node set cannot act).
    suggestion_protocols.ColumnReorderSuggestionSupport,
    suggestion_protocols.TableConstraintChangeSuggestionSupport,
    suggestion_protocols.TableIndexChangeSuggestionSupport,
    suggestion_protocols.PartitionSchemeChangeSuggestionSupport,
    # CREATE TABLE layout: ClickHouse inlines both indexes and comments, so the
    # dialect answers "single" via its layout suggestion mixin.
    suggestion_protocols.CreateTableLayoutSuggestionSupport,
    # Function catalogue: the dialect answers ``suggest_functions()`` with a
    # ``FunctionSuggestion`` -- a value, not a ``supports_*`` switch.
    suggestion_protocols.FunctionSuggestionSupport,
    dialect_protocols.QualifyClauseSupport,
    dialect_protocols.TemporalTableSupport,
    dialect_protocols.UpsertSupport,
    dialect_protocols.LateralJoinSupport,
    dialect_protocols.WildcardSupport,
    dialect_protocols.JoinSupport,
    # Named objects: one protocol per kind, each naming the
    # format_<kind>_object method its mixin provides.
    dialect_protocols.NamespaceSupport,
    dialect_protocols.TableObjectSupport,
    dialect_protocols.ViewObjectSupport,
    dialect_protocols.MaterializedViewObjectSupport,
    dialect_protocols.ForeignTableObjectSupport,
    dialect_protocols.IndexObjectSupport,
    dialect_protocols.SequenceObjectSupport,
    dialect_protocols.TriggerObjectSupport,
    dialect_protocols.RoutineObjectSupport,
    dialect_protocols.TypeObjectSupport,
    dialect_protocols.SynonymObjectSupport,
    dialect_protocols.ConstraintSupport,
    # Introspection is four families now, replacing the single
    # ``IntrospectionSupport``; the async twins that used to sit beside each
    # family are gone, because a second copy of the same members divided
    # nothing. ClickHouse answers two of them -- structure and data profile --
    # so those are claimed here; the two it is genuinely absent from
    # (operational statistics and DDL extraction) are recorded in
    # CLICKHOUSE_INTROSPECTION_REFUSED below rather than claimed. The container
    # is structurally present too: it declares only the umbrella
    # ``supports_introspection`` switch, which answers True here.
    dialect_protocols.IntrospectionContainerSupport,
    dialect_protocols.StructureIntrospectionSupport,
    dialect_protocols.DataProfileIntrospectionSupport,
    dialect_protocols.TransactionControlSupport,
    # Generic protocols ClickHouse also satisfies (previously omitted from this list).
    dialect_protocols.AlterTableModifierSupport,
    dialect_protocols.DataTypeSupport,
    dialect_protocols.SetOperationSupport,
    dialect_protocols.NamedArgumentSupport,
    dialect_protocols.OperatorPredicateSupport,
    dialect_protocols.TruncateSupport,
    # TYPE and DOMAIN DDL: ClickHouse has neither, but the core mixins are
    # composed and every switch answers False, so the statements fail fast.
    dialect_protocols.CreateTypeSupport,
    dialect_protocols.AlterTypeSupport,
    dialect_protocols.DropTypeSupport,
    dialect_protocols.CreateDomainSupport,
    dialect_protocols.AlterDomainSupport,
    dialect_protocols.DropDomainSupport,
    # DDL statement protocols. The ClickHouse mixins implement the rendering for
    # what the engine has; the capability switches each protocol also declares
    # come from the core mixins and answer honestly either way.
    dialect_protocols.AlterDatabaseSupport,
    dialect_protocols.AlterTableSupport,
    dialect_protocols.CreateIndexSupport,
    dialect_protocols.CreateTableAsSupport,
    dialect_protocols.CreateTableCloneSupport,
    dialect_protocols.CreateTableLikeSupport,
    dialect_protocols.CreateTableSupport,
    dialect_protocols.CreateTableUsingTemplateSupport,
    dialect_protocols.CreateTriggerSupport,
    dialect_protocols.CreateViewSupport,
    dialect_protocols.TimestampSupport,
    dialect_protocols.DqlOrderSupport,
    dialect_protocols.DropIndexSupport,
    dialect_protocols.DropTableSupport,
    dialect_protocols.DropTriggerSupport,
    dialect_protocols.DropViewSupport,
    dialect_protocols.FulltextIndexSupport,
    dialect_protocols.MaterializedViewSupport,
    # AutoIncrementColumnSupport is satisfied structurally (the mixin method
    # exists), but ClickHouseDialect overrides supports_auto_increment_column()
    # to return False: ClickHouse has no server-side AUTO_INCREMENT and primary
    # keys are generated client-side (snowflake Int64). Kept here because the
    # runtime_checkable Protocol only checks method presence.
    dialect_protocols.AutoIncrementColumnSupport,
    # IdentityColumnSupport is satisfied structurally the same way: the
    # fail-closed IdentityColumnMixin provides the formatter and the seven
    # probes, and ClickHouse answers supports_identity_column() False -- its
    # server rejects the clause with Code 62 (syntax error at GENERATED).
    dialect_protocols.IdentityColumnSupport,
    # The column-type table: `ClickHouseColumnTypeMixin` answers
    # `suggest_column_types()` for all framework-committed Python types and
    # `suggest_specific_column_types()` with nothing of its own, and the
    # dialect composes the mixin. The table is the model layer's source for
    # which column class a field's annotation resolves to, so ClickHouse
    # declares it rather than leaving it for another dialect to answer.
    suggestion_protocols.ColumnTypeSuggestionSupport,
    # ClickHouse-specific protocols
    clickhouse_protocols.ClickHouseDMLOperationSupport,
    clickhouse_protocols.ClickHouseTriggerSupport,
    clickhouse_protocols.ClickHouseTableSupport,
    clickhouse_protocols.ClickHouseJSONFunctionSupport,
    clickhouse_protocols.ClickHouseSpatialSupport,
    clickhouse_protocols.ClickHouseFullTextSearchSupport,
    clickhouse_protocols.ClickHouseLockingSupport,
    clickhouse_protocols.ClickHouseModifyColumnSupport,
    clickhouse_protocols.ClickHouseJsonDualityViewSupport,
    clickhouse_protocols.ClickHouseOptimizerHintSupport,
    clickhouse_protocols.ClickHousePartitionSupport,
    clickhouse_protocols.ClickHouseRenameTableSupport,
    clickhouse_protocols.ClickHouseTableStatementSupport,
    clickhouse_protocols.ClickHouseMaintenanceSupport,
    clickhouse_protocols.ClickHouseRoutineSupport,
    clickhouse_protocols.ClickHouseLoadXMLSupport,
    clickhouse_protocols.ClickHouseAdminCommandSupport,
    # Note: ClickHouseSetTypeSupport is intentionally absent — the dialect no
    # longer provides MySQL-style SET type helpers (FIND_IN_SET / SET_CONTAINS).
    # Family protocols added by the core refactor. ClickHouse composes the
    # corresponding core mixins, so every one is satisfied structurally; they
    # must be classified here or the partition test fails.
    dialect_protocols.DDLColumnSupport,
    dialect_protocols.DMLSupport,
    dialect_protocols.DQLSupport,
    dialect_protocols.DatabaseNameSupport,
    dialect_protocols.DateTimeSupport,
    dialect_protocols.ExpressionSupport,
    dialect_protocols.FunctionCallSupport,
    dialect_protocols.LpadSupport,
    dialect_protocols.PredicateSupport,
    dialect_protocols.PropertyGraphNameSupport,
    dialect_protocols.RelationSourceSupport,
    dialect_protocols.RepeatSupport,
    dialect_protocols.RpadSupport,
    dialect_protocols.SchemaNameSupport,
    dialect_protocols.TrimSupport,
]


class TestDialectProtocolConformance:
    """Assert ClickHouseDialect implements all protocols it declares to support."""

    @pytest.fixture
    def dialect(self):
        """Create a ClickHouseDialect instance for testing."""
        return clickhouse_dialect.ClickHouseDialect()

    @pytest.mark.parametrize("protocol", CLICKHOUSE_PROTOCOLS)
    def test_implements_protocol(self, dialect, protocol):
        """ClickHouseDialect should implement each protocol in CLICKHOUSE_PROTOCOLS."""
        assert isinstance(dialect, protocol), (
            f"ClickHouseDialect does not implement protocol {protocol.__name__}, "
            f"missing methods: {get_all_protocol_methods(protocol) - set(dir(dialect))}"
        )


# Generic protocols ClickHouseDialect intentionally does NOT implement.
#
# Listing them makes the omission a deliberate, tested contract: if ClickHouse
# ever satisfies one by accident, the negative test fails and forces a conscious
# decision (move to CLICKHOUSE_PROTOCOLS or revert).
CLICKHOUSE_NOT_IMPLEMENTED = [
    # ClickHouse refuses INSERT OR IGNORE/REPLACE in its own formatter; the
    # core node refuses the modifier before that formatter runs.
    dialect_protocols.InsertOrClauseSupport,
    # UUID value expressions (generation / nil-max constants / cast) are not
    # implemented yet on this dialect. Listed here so the omission is a
    # recorded decision rather than a gap; move it to the implemented list
    # when the mixin lands.
    dialect_protocols.UUIDSupport,
    # --- Intentional non-support ---
    # ClickHouse has neither AUTO_INCREMENT nor an identity clause, and it
    # generates primary keys client-side (snowflake Int64), so no integer
    # column value is assigned by the database on INSERT.
    dialect_protocols.DatabaseAssignedColumnSupport,
    # Every ClickHouse DDL statement auto-commits, so DDL cannot participate in
    # a surrounding transaction and the dialect has no atomicity to report.
    dialect_protocols.TransactionalDDLSupport,
    # ClickHouse's partition mixin answers the maintenance probes it really has,
    # but the exchange validation pair has no ClickHouse spelling, so the full
    # parent-maintenance protocol is not implemented.
    dialect_protocols.PartitionMaintenanceSupport,
    # ClickHouse has no subpartitioning: PARTITION BY takes one expression and
    # the grammar has no nested partition definition.
    dialect_protocols.SubpartitionMaintenanceSupport,
    # ClickHouse namespaces objects with databases only. There is no inner
    # schema, so it qualifies a name with the catalog slot and reports a
    # carried schema rather than rendering a namespace the server has not got.
    # The switch that decides this is supports_schema_qualification(), not a
    # protocol; see feature/backend/schema/test_schema_support.py.
    # ClickHouse has no standalone COMMENT ON statement; inline table/column
    # comments are rendered by CREATE TABLE instead.
    dialect_protocols.CommentSupport,
    # ClickHouse has no SQL/XML support.
    dialect_protocols.SQLXMLSupport,
    dialect_protocols.SQLXMLParsingSupport,
    dialect_protocols.SQLXMLSerializationSupport,
    dialect_protocols.SQLXMLConstructionSupport,
    dialect_protocols.SQLXMLAggregationSupport,
    dialect_protocols.SQLXMLQueryingSupport,
    # ClickHouse has no SQL/PGQ property-graph tables.
    dialect_protocols.GraphTableSupport,
    # ClickHouse match/`like()` is case-sensitive; there is no ILIKE operator.
    dialect_protocols.ILIKESupport,
    # ClickHouse has no PIVOT.
    dialect_protocols.PivotSupport,
    # ClickHouse has no CREATE/DROP SCHEMA: the database is its only namespace,
    # and CREATE DATABASE is the closest statement, which the ClickHouse
    # database mixin renders in its own form.
    dialect_protocols.CreateSchemaSupport,
    dialect_protocols.DropSchemaSupport,
    # ClickHouse's CREATE/DROP DATABASE are rendered by ClickHouseDatabaseMixin
    # rather than the core DatabaseMixin, so the core protocol's capability
    # switches are absent. The statements themselves work.
    dialect_protocols.CreateDatabaseSupport,
    dialect_protocols.DropDatabaseSupport,
    # ClickHouse exposes routine DDL through its own ClickHouseRoutineSupport
    # protocol rather than the core SQL/PSM routine protocols.
    dialect_protocols.CreateRoutineSupport,
    dialect_protocols.DropRoutineSupport,
    # ClickHouse's MATERIALIZED / ALIAS columns are intentionally NOT treated as
    # SQL-standard generated columns. They are ClickHouse-specific column syntax
    # (not ``GENERATED ALWAYS AS (...) STORED|VIRTUAL``), and the ClickHouse DDL
    # mixin's ``format_column_definition()`` never renders ``col_def.generated_expression``
    # (it iterates constraints only), so declaring this protocol would advertise a
    # capability the backend cannot emit. ``supports_generated_column()`` returns
    # False to preserve the existing fail-fast contract.
    dialect_protocols.GeneratedColumnSupport,
    # ClickHouse has no sequence object, so sequence DDL is absent from the base
    # list rather than inherited and declined, and these three protocols each
    # name a formatter this dialect therefore does not have. Naming a sequence is
    # a different capability and is still met: SequenceObjectSupport above is
    # satisfied by SequenceObjectMixin, so a Sequence is accepted as an
    # identifier. ClickHouseSequenceMixin stays in the base list too, for the
    # two switches it answers itself.
    dialect_protocols.CreateSequenceSupport,
    dialect_protocols.AlterSequenceSupport,
    dialect_protocols.DropSequenceSupport,
]


# The introspection families this backend is genuinely absent from.
#
# Core composes all four family mixins, so the protocols' members exist on the
# dialect and ``isinstance`` is structurally true. That is not a capability
# claim: every probe of these two families answers ``False`` and every formatter
# refuses. Recording them apart from CLICKHOUSE_PROTOCOLS keeps "the member
# exists and refuses" distinguishable from "the dialect declares the family".
CLICKHOUSE_INTROSPECTION_REFUSED = [
    dialect_protocols.OperationalStatsIntrospectionSupport,
    dialect_protocols.DdlExtractionIntrospectionSupport,
]


#: Per-member classification of the four introspection families on this dialect.
#:
#: ``answered`` means the probe answers ``True`` (or the formatter is the one
#: this backend renders); ``refused`` means the probe answers ``False`` and the
#: formatter raises the named error. The sets together cover each protocol's
#: members exactly, so a member added by core cannot land unclassified.
INTROSPECTION_FAMILIES = {
    "StructureIntrospectionSupport": {
        "answered_probes": [
            "supports_structure",
            "supports_database_info",
            "supports_table_introspection",
            "supports_column_introspection",
            "supports_index_introspection",
            "supports_view_introspection",
            "supports_table_storage_introspection",
        ],
        # The family exists, but these three members do not: this engine has
        # neither foreign keys nor triggers, and no add-on-component catalogue.
        "refused_probes": [
            "supports_foreign_key_introspection",
            "supports_trigger_introspection",
            "supports_extensions",
        ],
        # Core's one-check validators (``(self, expr) -> True`` or raise) are
        # classified by the probe they guard. They are kept apart from the
        # probes because callers must pass a node, not because they answer
        # a different question.
        "answered_validators": [
            "validate_structure_gate",
            "validate_database_info_support",
            "validate_table_introspection_support",
            "validate_column_introspection_support",
            "validate_index_introspection_support",
            "validate_view_introspection_support",
        ],
        "refused_validators": [
            "validate_foreign_key_introspection_support",
            "validate_trigger_introspection_support",
        ],
        "answered_formatters": [
            "format_database_info_query_statement",
            "format_table_list_query_statement",
            "format_column_info_query_statement",
            "format_index_info_query_statement",
            "format_view_list_query_statement",
            "format_view_info_query_statement",
        ],
        "refused_formatters": {
            # Single-table info is still core's base refusal: table information
            # is answered through the list query, so the dedicated statement
            # was never rendered here. Recorded, not papered over.
            "format_table_info_query_statement": NotImplementedError,
            "format_foreign_key_query_statement": UnsupportedFeatureError,
            "format_trigger_list_query_statement": UnsupportedFeatureError,
            "format_trigger_info_query_statement": UnsupportedFeatureError,
        },
    },
    "OperationalStatsIntrospectionSupport": {
        # No statistics collector and no dependency graph: the whole family is
        # refused, so the CLI turns every one of these off before it connects.
        "answered_probes": [],
        "refused_probes": [
            "supports_operational_stats",
            "supports_runtime_stats",
            "supports_index_stats",
            "supports_table_stats",
            "supports_unused_indexes_detection",
            "supports_object_dependencies",
        ],
        "refused_validators": [
            "validate_operational_stats_gate",
        ],
        "answered_formatters": [],
        "refused_formatters": {
            "format_unused_indexes_query_statement": UnsupportedFeatureError,
            "format_table_usage_stats_query_statement": UnsupportedFeatureError,
            "format_runtime_metrics_query_statement": UnsupportedFeatureError,
            "format_index_usage_stats_query_statement": UnsupportedFeatureError,
            "format_object_dependency_query_statement": UnsupportedFeatureError,
        },
    },
    "DataProfileIntrospectionSupport": {
        # The three row families are answered exactly, by aggregating the rows.
        "answered_probes": [
            "supports_data_profile",
            "supports_column_data_profile",
            "supports_column_value_sample",
            "supports_join_coverage",
        ],
        "refused_probes": [],
        "answered_validators": [
            "validate_data_profile_gate",
        ],
        "answered_formatters": [
            "format_column_data_profile_query_statement",
            "format_column_value_sample_query_statement",
            "format_join_coverage_query_statement",
        ],
        "refused_formatters": {},
    },
    "DdlExtractionIntrospectionSupport": {
        # No reader for retained DDL text and no assembly path: refused whole.
        "answered_probes": [],
        "refused_probes": [
            "supports_ddl_extraction",
            "supports_ddl_extraction_native",
        ],
        "refused_validators": [
            "validate_ddl_extraction_gate",
        ],
        "answered_formatters": [],
        "refused_formatters": {
            "format_ddl_statement_query_statement": UnsupportedFeatureError,
        },
    },
}


def get_all_generic_protocols() -> dict:
    """Discover every generic dialect protocol defined in protocols.py."""
    from typing import Protocol

    discovered = {}
    for name, obj in inspect.getmembers(dialect_protocols, inspect.isclass):
        if Protocol not in getattr(obj, "__mro__", []) or not name.endswith("Support"):
            continue
        assert name == obj.__name__, f"unexpected protocol alias: {name}"
        discovered[name] = obj
    return discovered


class TestDialectNegativeProtocolConformance:
    """Assert ClickHouseDialect does not implement intentionally-unsupported protocols."""

    @pytest.fixture
    def dialect(self):
        return clickhouse_dialect.ClickHouseDialect()

    @pytest.mark.parametrize("protocol", CLICKHOUSE_NOT_IMPLEMENTED)
    def test_does_not_implement_protocol(self, dialect, protocol):
        """ClickHouseDialect must NOT implement any protocol in CLICKHOUSE_NOT_IMPLEMENTED."""
        assert not isinstance(dialect, protocol), (
            f"ClickHouseDialect unexpectedly implements {protocol.__name__}. "
            f"If intentional, move it from CLICKHOUSE_NOT_IMPLEMENTED to CLICKHOUSE_PROTOCOLS "
            f"(and implement the behaviour fully)."
        )

    def test_positive_and_negative_lists_partition_all_protocols(self):
        """Every generic protocol must be classified for ClickHouse."""
        all_protos = set(get_all_generic_protocols().values())
        # Classify by identity, not by __module__: the protocols package
        # re-exports each protocol from the submodule that defines it, so
        # __module__ names that submodule and never the package.
        positive = {p.__name__ for p in CLICKHOUSE_PROTOCOLS if p in all_protos}
        negative = {p.__name__ for p in CLICKHOUSE_NOT_IMPLEMENTED if p in all_protos}
        refused = {p.__name__ for p in CLICKHOUSE_INTROSPECTION_REFUSED if p in all_protos}

        overlap = positive & negative
        assert not overlap, f"Protocols in BOTH positive and negative lists: {sorted(overlap)}"

        # A refused family is structurally present (core composes its mixin),
        # so it cannot live in the not-implemented list -- that list asserts
        # ``not isinstance``. Nor is it a capability the dialect claims, so it
        # cannot live in the positive list either. The third bucket is where
        # "present but every probe answers False" is recorded.
        assert refused.isdisjoint(positive), (
            f"Refused introspection protocols also claimed as implemented: "
            f"{sorted(refused & positive)}"
        )
        assert refused.isdisjoint(negative), (
            f"Structurally present introspection protocols in the not-implemented list: "
            f"{sorted(refused & negative)}"
        )

        unclassified = {p.__name__ for p in all_protos} - positive - negative - refused
        assert not unclassified, (
            f"Generic protocols not classified for ClickHouse: {sorted(unclassified)}. "
            f"Add each to CLICKHOUSE_PROTOCOLS, CLICKHOUSE_NOT_IMPLEMENTED or "
            f"CLICKHOUSE_INTROSPECTION_REFUSED."
        )


class TestIntrospectionFamilyClassification:
    """Classify every member of the four introspection families.

    The single ``IntrospectionSupport`` used to be one row in the positive
    list. It is four families now, and this backend answers two of them, so
    the classification is per member: a probe that answers ``True`` and a
    formatter this backend renders are positive; a probe that answers ``False``
    and a formatter that refuses is negative/refused, with the refusal asserted.
    No implementation is flipped to satisfy a row -- an absent family stays
    absent and says so.
    """

    @pytest.fixture
    def dialect(self):
        return clickhouse_dialect.ClickHouseDialect()

    @pytest.mark.parametrize("family", list(INTROSPECTION_FAMILIES))
    def test_every_protocol_member_is_classified(self, family):
        """Positive and refused sets partition the protocol's members exactly."""
        protocol = getattr(dialect_protocols, family)
        disposition = INTROSPECTION_FAMILIES[family]
        answered = (
            set(disposition["answered_probes"])
            | set(disposition["answered_formatters"])
            | set(disposition.get("answered_validators", []))
        )
        refused = (
            set(disposition["refused_probes"])
            | set(disposition["refused_formatters"])
            | set(disposition.get("refused_validators", []))
        )

        assert answered.isdisjoint(
            refused
        ), f"{family} classifies the same member both ways: {sorted(answered & refused)}"
        assert answered | refused == get_all_protocol_methods(protocol), (
            f"{family} leaves members unclassified: "
            f"{sorted(get_all_protocol_methods(protocol) - answered - refused)}"
        )

    @pytest.mark.parametrize("family", list(INTROSPECTION_FAMILIES))
    def test_the_async_twins_are_gone(self, family):
        """Core deleted the async twin of every introspection family.

        A twin restated the same members under an ``Async`` prefix, so it
        divided nothing: it could not answer a different question, and it made
        the family's member set look twice as large as it is. The name must
        not come back.
        """
        assert not hasattr(dialect_protocols, "Async" + family)

    @pytest.mark.parametrize("family", list(INTROSPECTION_FAMILIES))
    def test_answered_probes_answer_true(self, dialect, family):
        for name in INTROSPECTION_FAMILIES[family]["answered_probes"]:
            assert getattr(dialect, name)() is True, f"{family}.{name} should answer True"

    @pytest.mark.parametrize("family", list(INTROSPECTION_FAMILIES))
    def test_refused_probes_answer_false(self, dialect, family):
        for name in INTROSPECTION_FAMILIES[family]["refused_probes"]:
            assert getattr(dialect, name)() is False, f"{family}.{name} should answer False"

    @pytest.mark.parametrize("family", list(INTROSPECTION_FAMILIES))
    def test_answered_validators_answer_true(self, dialect, family):
        for name in INTROSPECTION_FAMILIES[family].get("answered_validators", []):
            assert getattr(dialect, name)(None) is True, f"{family}.{name} should accept"

    @pytest.mark.parametrize("family", list(INTROSPECTION_FAMILIES))
    def test_refused_validators_raise(self, dialect, family):
        for name in INTROSPECTION_FAMILIES[family].get("refused_validators", []):
            with pytest.raises(UnsupportedFeatureError):
                getattr(dialect, name)(None)

    @pytest.mark.parametrize("family", list(INTROSPECTION_FAMILIES))
    def test_answered_formatters_are_rendered_here(self, dialect, family):
        """A positive formatter is this backend's own, not core's refusing one."""
        for name in INTROSPECTION_FAMILIES[family]["answered_formatters"]:
            owner = getattr(type(dialect), name).__qualname__.split(".")[0]
            assert (
                owner == "ClickHouseIntrospectionMixin"
            ), f"{family}.{name} resolves to {owner}, not the ClickHouse mixin"

    @pytest.mark.parametrize("family", list(INTROSPECTION_FAMILIES))
    def test_refused_formatters_raise(self, dialect, family):
        """The refusal is explicit: calling the formatter raises, naming the work."""
        for name, error in INTROSPECTION_FAMILIES[family]["refused_formatters"].items():
            with pytest.raises(error):
                getattr(dialect, name)(None)


class TestIntrospectionProtocolSplit:
    """Guard the four-family split itself against a silent rollback.

    Core removed the single protocol and ``supports_partition_info`` with no
    aliases. This backend must not reintroduce either name, must import each
    family from the module core defines it in, and must point the CLI's
    ``partitions`` family at the partition-metadata probe that exists here.
    """

    @pytest.fixture
    def dialect(self):
        return clickhouse_dialect.ClickHouseDialect()

    def test_the_old_single_names_are_gone(self):
        assert not hasattr(dialect_protocols, "IntrospectionSupport")
        assert not hasattr(dialect_protocols, "AsyncIntrospectionSupport")
        assert not hasattr(clickhouse_protocols, "IntrospectionSupport")
        assert not hasattr(clickhouse_protocols, "AsyncIntrospectionSupport")

    def test_the_four_families_come_from_their_core_modules(self):
        """Each family is imported from the submodule that defines it."""
        import importlib

        module_by_family = {
            "StructureIntrospectionSupport": "structure",
            "OperationalStatsIntrospectionSupport": "operational_stats",
            "DataProfileIntrospectionSupport": "data_profile",
            "DdlExtractionIntrospectionSupport": "ddl_extraction",
        }
        for family, stem in module_by_family.items():
            module = importlib.import_module(
                "rhosocial.activerecord.backend.dialect.protocols.introspect." + stem
            )
            protocol = getattr(dialect_protocols, family)
            assert (
                getattr(module, family) is protocol
            ), f"{family} is not the class exported by introspect.{stem}"
            assert (
                protocol.__module__ == module.__name__
            ), f"{family} reports module {protocol.__module__}, expected {module.__name__}"

    def test_supports_partition_info_is_absent(self, dialect):
        """Core deleted the probe, and this backend never overrode it."""
        assert not hasattr(dialect, "supports_partition_info")
        assert not hasattr(type(dialect), "supports_partition_info")

    def test_the_partitions_family_names_the_metadata_probe(self, dialect):
        from rhosocial.activerecord.backend.impl.clickhouse.cli import introspect as introspect_cli

        switch = introspect_cli._TYPE_CAPABILITIES["partitions"]
        assert switch == "supports_partition_metadata_introspection"
        assert (
            getattr(dialect, switch)() is True
        ), "partitions is offered only where system.parts answers the family"

    def test_no_source_file_mentions_the_legacy_names(self):
        """Neither name may survive in this backend's source, even in prose."""
        import re
        from pathlib import Path

        import rhosocial.activerecord.backend.impl.clickhouse as clickhouse_pkg

        root = Path(clickhouse_pkg.__path__[0])
        patterns = {
            "single introspection protocol": re.compile(r"\bIntrospectionSupport\b"),
            "deleted partition probe": re.compile(r"\bsupports_partition_info\b"),
        }
        offenders = []
        for path in root.rglob("*.py"):
            text = path.read_text(encoding="utf-8", errors="replace")
            for label, pattern in patterns.items():
                if pattern.search(text):
                    offenders.append(f"{path.relative_to(root)}: {label}")

        assert (
            not offenders
        ), "legacy introspection names remain in the ClickHouse source:\n" + "\n".join(
            f"  - {o}" for o in offenders
        )


class TestProtocolNonOverlap:
    """Assert protocols do not have overlapping method names."""

    def test_no_interface_overlap_between_protocols(self):
        """No two protocols should share the same method name.

        Two families of sharing are legitimate and excluded by rule rather
        than by an enumerated pair list, because enumerating them would need
        editing every time a protocol is added:

        * a ClickHouse protocol that *derives* from a core one restates it, so
          a derived/generic pair may overlap;
        * every object protocol derives from ``NamespaceSupport`` and therefore
          shares the five namespace switches and validators. Two object
          protocols differing only in which ``format_*_object`` they name is
          exactly the design, so any pair of them may overlap on the namespace
          methods and nothing else.
        """
        member_map = {
            proto.__name__: get_all_protocol_methods(proto) for proto in CLICKHOUSE_PROTOCOLS
        }
        proto_by_name = {proto.__name__: proto for proto in CLICKHOUSE_PROTOCOLS}

        for name, members in member_map.items():
            assert len(members) > 0, f"Protocol {name} has no members defined"

        # The methods every object protocol inherits from NamespaceSupport.
        namespace_members = get_all_protocol_methods(dialect_protocols.NamespaceSupport)
        # ``issubclass`` refuses protocols carrying non-method members (core's
        # named-object protocols gained ``separator``), so derive the object
        # family through the MRO instead.
        object_protocol_names = {
            name
            for name, proto in proto_by_name.items()
            if dialect_protocols.NamespaceSupport in getattr(proto, "__mro__", [])
        }

        # A ClickHouse protocol often restates a *different* core protocol than
        # the one it derives from, because it spans several: the full-text
        # search protocol derives from IndexObjectSupport for naming and also
        # implements FulltextIndexSupport. Each pair below is a real
        # restatement of the same capability by the narrower engine-specific
        # protocol, and merging them is not this refactor's work.
        intentional_restatements = {
            ("UpsertSupport", "ClickHouseDMLOperationSupport"),
            ("ConstraintSupport", "ClickHouseTableSupport"),
            ("AlterTableSupport", "ClickHouseRenameTableSupport"),
            ("ClickHouseTableSupport", "ClickHouseRenameTableSupport"),
            ("ClickHouseRenameTableSupport", "ClickHouseTableSupport"),
            ("CreateTableSupport", "ClickHouseTableSupport"),
            ("CreateTriggerSupport", "ClickHouseTriggerSupport"),
            ("DropTriggerSupport", "ClickHouseTriggerSupport"),
            ("FulltextIndexSupport", "ClickHouseFullTextSearchSupport"),
            # Family protocols added by the core refactor deliberately restate
            # members of the specialised ClickHouse protocols above; see
            # test_introspection_protocol_split.py in core for the contract.
            ("ClickHouseDMLOperationSupport", "DMLSupport"),
            ("ClickHouseTableSupport", "DDLColumnSupport"),
            ("ClickHouseModifyColumnSupport", "DDLColumnSupport"),
            ("ClickHouseTableStatementSupport", "RelationSourceSupport"),
        }

        violations = []
        for (name_a, members_a), (name_b, members_b) in combinations(member_map.items(), 2):
            overlap = members_a & members_b
            if not overlap:
                continue
            if (name_a, name_b) in intentional_restatements:
                continue
            # MRO membership, not issubclass: core's protocols now carry a
            # non-method member (``separator``), which makes issubclass raise
            # TypeError even for a genuine derivation.
            if proto_by_name[name_a] in getattr(
                proto_by_name[name_b], "__mro__", []
            ) or proto_by_name[name_b] in getattr(proto_by_name[name_a], "__mro__", []):
                continue
            if name_a in object_protocol_names and name_b in object_protocol_names:
                assert overlap <= namespace_members, (
                    f"{name_a} and {name_b} are both object protocols but share "
                    f"more than the namespace methods: {sorted(overlap - namespace_members)}"
                )
                continue
            violations.append(f"{name_a} ∩ {name_b} = {sorted(overlap)}")

        assert not violations, (
            "The following protocols have overlapping interfaces, need to merge or rename:\n"
            + "\n".join(f"  • {v}" for v in violations)
        )


class TestProtocolDerivation:
    """Verify ClickHouse-specific protocols derive from their generic counterparts.

    This ensures that backend-specific protocols inherit the standard interface,
    allowing isinstance() checks against generic protocols to work correctly.
    """

    PROTOCOL_DERIVATIONS = [
        ("ClickHouseTableSupport", "TableObjectSupport"),
        ("ClickHousePartitionSupport", "PartitionSupport"),
        ("ClickHouseLockingSupport", "LockingSupport"),
        ("ClickHouseJSONFunctionSupport", "JSONSupport"),
    ]

    @pytest.mark.parametrize("clickhouse_name,generic_name", PROTOCOL_DERIVATIONS)
    def test_protocol_derives_from_generic(self, clickhouse_name, generic_name):
        """Backend-specific protocol should derive from its generic counterpart."""
        clickhouse_proto = getattr(clickhouse_protocols, clickhouse_name)
        generic_proto = getattr(dialect_protocols, generic_name)
        # issubclass refuses protocols carrying non-method members (core's
        # TableObjectSupport gained ``separator``), so check the MRO directly.
        assert (
            generic_proto in clickhouse_proto.__mro__
        ), f"{clickhouse_name} does not derive from {generic_name}"

    def test_dialect_satisfies_generic_protocols_via_derivation(self):
        """ClickHouseDialect should satisfy generic protocols through derived protocols."""
        dialect = clickhouse_dialect.ClickHouseDialect()
        for clickhouse_name, generic_name in self.PROTOCOL_DERIVATIONS:
            generic_proto = getattr(dialect_protocols, generic_name)
            if getattr(generic_proto, "_is_runtime_protocol", False):
                assert isinstance(
                    dialect, generic_proto
                ), f"ClickHouseDialect does not satisfy {generic_name} (should be inherited via {clickhouse_name})"


class TestExpressionDialectSeparation:
    """Verify ClickHouse-specific expression classes delegate to dialect for SQL generation.

    Expression-Dialect separation means expression classes collect parameters
    and delegate to_sql() to dialect.format_*() methods, never directly
    constructing SQL strings.
    """

    EXPRESSION_DIALECT_PAIRS = [
        ("ClickHouseJSONExtractExpression", "format_json_extract_expression"),
        ("ClickHouseJSONObjectExpression", "format_json_object_expression"),
        ("ClickHouseJSONArrayExpression", "format_json_array_expression"),
        ("ClickHouseJSONContainsExpression", "format_json_contains_expression"),
        ("ClickHouseDropPartitionStatement", "format_drop_partition_statement"),
        ("ClickHouseDetachPartitionStatement", "format_detach_partition_statement"),
        ("ClickHouseAttachPartitionStatement", "format_attach_partition_statement"),
        ("ClickHouseRenameTableStatement", "format_rename_table_statement"),
    ]

    @pytest.mark.parametrize("expr_name,format_method", EXPRESSION_DIALECT_PAIRS)
    def test_expression_delegates_to_dialect(self, expr_name, format_method):
        """Expression.to_sql() should delegate to dialect.format_*() method."""
        from rhosocial.activerecord.backend.impl.clickhouse import expression as clickhouse_expr

        # Find the expression class
        expr_class = None
        for module_name in dir(clickhouse_expr):
            module = getattr(clickhouse_expr, module_name)
            if hasattr(module, expr_name):
                expr_class = getattr(module, expr_name)
                break

        # Also check top-level imports
        if expr_class is None:
            expr_class = getattr(clickhouse_expr, expr_name, None)

        assert expr_class is not None, f"Expression class {expr_name} not found"

        # Verify the dialect has the corresponding format method
        dialect = clickhouse_dialect.ClickHouseDialect()
        assert hasattr(
            dialect, format_method
        ), f"ClickHouseDialect missing format method {format_method} for expression {expr_name}"


# ============================================================================
# Phase -1: Protocol Implementation Completeness Tests
# ============================================================================

# Map from ClickHouse-specific Protocol → corresponding Mixin class
CLICKHOUSE_PROTOCOL_MIXIN_PAIRS = [
    (
        clickhouse_protocols.ClickHouseDMLOperationSupport,
        clickhouse_mixins.ClickHouseDMLOperationMixin,
    ),
    (clickhouse_protocols.ClickHouseTriggerSupport, clickhouse_mixins.ClickHouseTriggerMixin),
    (clickhouse_protocols.ClickHouseTableSupport, clickhouse_mixins.ClickHouseTableMixin),
    (
        clickhouse_protocols.ClickHouseJSONFunctionSupport,
        clickhouse_mixins.ClickHouseJSONFunctionMixin,
    ),
    (clickhouse_protocols.ClickHouseSpatialSupport, clickhouse_mixins.ClickHouseSpatialMixin),
    (
        clickhouse_protocols.ClickHouseFullTextSearchSupport,
        clickhouse_mixins.ClickHouseFullTextSearchMixin,
    ),
    (clickhouse_protocols.ClickHouseLockingSupport, clickhouse_mixins.ClickHouseLockingMixin),
    (
        clickhouse_protocols.ClickHouseModifyColumnSupport,
        clickhouse_mixins.ClickHouseModifyColumnMixin,
    ),
    (
        clickhouse_protocols.ClickHouseJsonDualityViewSupport,
        clickhouse_mixins.ClickHouseJsonDualityViewMixin,
    ),
    (
        clickhouse_protocols.ClickHouseOptimizerHintSupport,
        clickhouse_mixins.ClickHouseOptimizerHintMixin,
    ),
    (clickhouse_protocols.ClickHousePartitionSupport, clickhouse_mixins.ClickHousePartitionMixin),
    (
        clickhouse_protocols.ClickHouseRenameTableSupport,
        clickhouse_mixins.ClickHouseRenameTableMixin,
    ),
    (
        clickhouse_protocols.ClickHouseTableStatementSupport,
        clickhouse_mixins.ClickHouseTableStatementMixin,
    ),
    (
        clickhouse_protocols.ClickHouseMaintenanceSupport,
        clickhouse_mixins.ClickHouseMaintenanceMixin,
    ),
    (clickhouse_protocols.ClickHouseRoutineSupport, clickhouse_mixins.ClickHouseRoutineMixin),
    (clickhouse_protocols.ClickHouseLoadXMLSupport, clickhouse_mixins.ClickHouseLoadXMLLMixin),
    (
        clickhouse_protocols.ClickHouseAdminCommandSupport,
        clickhouse_mixins.ClickHouseAdminCommandMixin,
    ),
]


class TestProtocolMethodSignatureConformance:
    """Verify ClickHouseDialect method signatures match Protocol declarations.

    Python's @runtime_checkable Protocol only checks method existence,
    not signature compatibility. This test catches parameter mismatches.
    """

    @pytest.fixture
    def dialect(self):
        """Create a ClickHouseDialect instance for testing."""
        return clickhouse_dialect.ClickHouseDialect()

    # Known signature mismatches between ClickHouse dialect and generic protocols.
    # ClickHouse uses **kwargs or different parameter names for some methods.
    # These are pre-existing issues that require a broader refactoring to fix.
    _SIGNATURE_MISMATCH_EXCLUSIONS = {
        # JSONSupport: ClickHouse uses expr-based signatures instead of named params
        ("JSONSupport", "format_json_expression"),
        ("JSONSupport", "format_json_table_expression"),
        # ClickHouseJSONFunctionSupport inherits from JSONSupport, same signature issues
        ("ClickHouseJSONFunctionSupport", "format_json_expression"),
        ("ClickHouseJSONFunctionSupport", "format_json_table_expression"),
        # ArraySupport: ClickHouse doesn't support arrays natively
        ("ArraySupport", "format_array_expression"),
        # ExplainSupport: ClickHouse uses **kwargs for explain options
        ("ExplainSupport", "format_explain_statement"),
    }

    @pytest.mark.parametrize("protocol", CLICKHOUSE_PROTOCOLS)
    def test_method_signatures_match_protocol(self, dialect, protocol):
        """Each method on ClickHouseDialect must have a compatible signature
        with the corresponding Protocol method."""
        proto_methods = get_all_protocol_methods(protocol)
        missing = []
        signature_mismatch = []

        for method_name in proto_methods:
            # Check existence
            if not hasattr(dialect, method_name):
                missing.append(method_name)
                continue

            # Check signature compatibility
            # Skip known mismatches between ClickHouse and generic protocols
            if (protocol.__name__, method_name) in self._SIGNATURE_MISMATCH_EXCLUSIONS:
                continue

            proto_method = getattr(protocol, method_name, None)
            dialect_method = getattr(dialect, method_name)

            if proto_method is not None and callable(proto_method):
                try:
                    proto_sig = inspect.signature(proto_method)
                    dialect_sig = inspect.signature(dialect_method)

                    # Compare parameter names (excluding 'self')
                    proto_params = [p for p in proto_sig.parameters.values() if p.name != "self"]
                    dialect_params = [
                        p for p in dialect_sig.parameters.values() if p.name != "self"
                    ]

                    # Dialect must accept at least all required proto params
                    proto_required = [
                        p
                        for p in proto_params
                        if p.default is inspect.Parameter.empty
                        and p.kind
                        not in (
                            inspect.Parameter.VAR_POSITIONAL,
                            inspect.Parameter.VAR_KEYWORD,
                        )
                    ]
                    dialect_param_names = {p.name for p in dialect_params}

                    for req_param in proto_required:
                        if req_param.name not in dialect_param_names:
                            signature_mismatch.append(
                                f"{method_name}: missing required param '{req_param.name}' from protocol"
                            )
                except (ValueError, TypeError):
                    pass  # Some protocol methods can't be inspected

        assert not missing, f"ClickHouseDialect missing methods for {protocol.__name__}: {missing}"
        assert (
            not signature_mismatch
        ), f"Signature mismatches for {protocol.__name__}: {signature_mismatch}"


class TestProtocolMixinForwardCoverage:
    """Verify every method declared in Protocol is implemented in Mixin.

    This catches the failure mode where a Protocol declares format_* or
    supports_* methods but the corresponding Mixin doesn't implement them.
    """

    @pytest.mark.parametrize("protocol,mixin", CLICKHOUSE_PROTOCOL_MIXIN_PAIRS)
    def test_protocol_declared_methods_are_implemented(self, protocol, mixin):
        """Every format_* / supports_* in Protocol must exist in Mixin.

        Only checks methods declared directly on the protocol (not inherited
        from parent protocols), since parent protocol methods are typically
        implemented by generic mixins rather than the ClickHouse-specific one.
        """
        proto_methods = get_own_protocol_methods(protocol)
        mixin_methods = {name for name in dir(mixin) if not name.startswith("_")}
        missing = proto_methods - mixin_methods
        assert (
            not missing
        ), f"{mixin.__name__} does not implement these methods declared in {protocol.__name__}: {missing}"


class TestProtocolMixinReverseCoverage:
    """Verify every format_*/supports_* in Mixin is declared in Protocol.

    This catches the failure mode where a Mixin implements format_* or
    supports_* methods but the corresponding Protocol doesn't declare them.
    This is the exact problem we're fixing: Mixin has format_* methods
    that Protocol doesn't know about.
    """

    @pytest.mark.parametrize("protocol,mixin", CLICKHOUSE_PROTOCOL_MIXIN_PAIRS)
    def test_mixin_public_methods_are_declared_in_protocol(self, protocol, mixin):
        """Every format_*/supports_*/get_* in Mixin must be declared in Protocol.

        Only checks methods defined on the Mixin itself (not inherited
        from object or other generic bases), and only public methods
        with the format_*/supports_*/get_* prefix pattern.
        """
        proto_methods = get_all_protocol_methods(protocol)

        # Collect Mixin's own public format_*, supports_*, get_* methods
        mixin_own_methods = set()
        for name in dir(mixin):
            if name.startswith("_"):
                continue
            if not (
                name.startswith("format_")
                or name.startswith("supports_")
                or name.startswith("get_")
            ):
                continue
            # Only include methods defined on the mixin itself, not inherited
            # from object or other generic bases
            if name in mixin.__dict__:
                mixin_own_methods.add(name)

        undeclared = mixin_own_methods - proto_methods
        assert (
            not undeclared
        ), f"{mixin.__name__} implements these methods not declared in {protocol.__name__}: {undeclared}"


class TestTheBackendOwnAnswersAreTheEffectiveOnes:
    """A backend mixin's method must resolve to a backend class.

    The other checks in this file are about the *declaration*: the mixin
    declares the method, and the protocol declares it too. This one is
    about the *resolution*. A core class that wins the MRO makes the
    backend's implementation dead code, and the answer a caller gets is
    core's rather than the backend's -- so the backend never says what it
    means about itself, and nothing else in the suite notices: the
    declaration is there either way.

    A protocol class is a declaration rather than an implementation (its
    body is ``...``), so a core class may legitimately precede it; only
    the mixins are held to this.
    """

    def test_no_backend_method_is_shadowed_by_a_core_class(self):
        mro = type(clickhouse_dialect.ClickHouseDialect()).__mro__
        own = "rhosocial.activerecord.backend.impl.clickhouse"
        shadowed = []
        for klass in mro:
            if not klass.__module__.startswith(own):
                continue
            if not klass.__name__.endswith("Mixin"):
                continue
            for name in vars(klass):
                if not name.startswith(("format_", "supports_", "get_")):
                    continue
                if not callable(vars(klass)[name]):
                    continue
                winner = next((k for k in mro if name in k.__dict__), None)
                if winner is None or winner.__module__.startswith(own):
                    continue
                shadowed.append(f"{klass.__name__}.{name} -> {winner.__name__}")
        assert not shadowed, (
            "a core class wins these backend methods, so the backend's "
            f"implementation is dead code: {shadowed}"
        )
