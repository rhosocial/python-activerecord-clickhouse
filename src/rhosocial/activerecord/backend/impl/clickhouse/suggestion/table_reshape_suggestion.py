# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/table_reshape_suggestion.py
"""ClickHouse's reshape, swap and copy answers.

ClickHouse has no transactional DDL, so a structural reshape is a **shadow
rebuild**: a staging table is created from the caller's full ``CREATE TABLE``
declaration, the rows are copied with ``INSERT ... SELECT`` batches the
ActiveRecord layer creates (or with ``ATTACH PARTITION`` when the caller targets
a partition), and one ``RENAME TABLE`` statement moves the old names aside and
the staging names into place.

ClickHouse's multi-table ``RENAME TABLE`` is documented as non-atomic: the pairs
are applied in a single statement, but the statement is not guaranteed to
complete as a unit, so other sessions can observe a name missing before its
replacement appears.  The swap answer therefore reports the exact window rather
than claiming atomicity; a one-pair rename is atomic and says so.

A *native* reshape is only offered where ClickHouse can spell it: a one-to-one
``RESHAPE`` whose final name is unchanged and whose only structural change is
expressed by ``ALTER TABLE ... MODIFY COLUMN`` per declared column.  Column
additions, drops, renaming, splits, merges and anything the caller asks to keep
writable are refused and pointed at the shadow route.  ClickHouse has no
FOREIGN KEY / UNIQUE enforcement at write time, so no reshape claims them.
"""

from __future__ import annotations

from typing import Any, List, Optional, Protocol, Tuple, runtime_checkable

from ....expression import BaseExpression, ColumnBase
from ....expression.objects import Table
from ....expression.statements import (
    AlterTableStatement,
    ColumnPrimaryKeyConstraint,
    CreateTableStatement,
    ModifyColumnAction,
    TablePrimaryKeyConstraint,
)
from ....suggestion import (
    ChangePointFallback,
    DataCopyRequest,
    DataCopyRoute,
    DataCopySuggestion,
    DependentsPolicy,
    IdentityPolicy,
    NativeRebuildPlan,
    ReshapeMode,
    ReshapeRoute,
    ReshapeStep,
    ReshapeStepRole,
    ReshapeStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    SwapStrategy,
    TableReshapeRequest,
    TableReshapeSuggestion,
    TableSwapRequest,
    TableSwapSuggestion,
    suggestion_property_reports,
)
from ..expression import (
    ClickHouseAttachPartitionStatement,
    ClickHouseRenameTableStatement,
    ClickHouseStorageOptionKind,
)

__all__ = ["ClickHouseTableReshapeSuggestionMixin"]


@runtime_checkable
class _PartitionIdCarrier(Protocol):
    """An object that names a partition by the server-assigned id."""

    partition_id: str


@runtime_checkable
class _IdCarrier(Protocol):
    """An object that names a partition by a plain ``id`` field."""

    id: str


def _partition_id(value: Any) -> Optional[str]:
    """Read a partition id from a string or an id-carrying object.

    ClickHouse addresses partitions by the server-assigned id, so a caller
    may pass the id string itself or an object that carries it. Anything
    else is unaddressable and yields ``None``.
    """
    if isinstance(value, str):
        return value.strip() or None
    candidate = value.partition_id if isinstance(value, _PartitionIdCarrier) else None
    if not isinstance(candidate, str) or not candidate.strip():
        candidate = value.id if isinstance(value, _IdCarrier) else None
    if isinstance(candidate, str) and candidate.strip():
        return candidate.strip()
    return None


class ClickHouseTableReshapeSuggestionMixin:
    """Answer reshape, swap and copy for ClickHouse's shadow route."""

    #: Cluster name the composing dialect supplies for ``ON CLUSTER``.
    on_cluster: Optional[str]

    def suggest_table_swap(self, request: TableSwapRequest) -> TableSwapSuggestion:
        cluster = self.on_cluster
        if not isinstance(cluster, str) or not cluster.strip():
            cluster = None

        staging_name = request.staging_name
        if not isinstance(staging_name, str) or not staging_name.strip():
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason="the staging table needs a non-empty name",
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )

        table = request.table
        table_name: Optional[str] = None
        if table is not None:
            if not isinstance(table, Table) or not table.name.strip():
                return TableSwapSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    strategy=SwapStrategy.UNSUPPORTED,
                    reason="the table being replaced needs a non-empty name",
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                )
            table_name = table.name

        final_name = request.final_name or table_name
        if not isinstance(final_name, str) or not final_name.strip():
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason="the swap needs a final table name",
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )
        if final_name == staging_name:
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason="the staging and final names must differ",
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )

        if table is None:
            backup_name = None
            forward: List[Tuple[str, str]] = [(staging_name, final_name)]
            rollback: List[Tuple[str, str]] = [(final_name, staging_name)]
        else:
            backup_name = request.backup_name
            if backup_name in (staging_name, table_name, final_name):
                return TableSwapSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    strategy=SwapStrategy.UNSUPPORTED,
                    reason=(
                        "the backup name must differ from the old table, the staging "
                        "name and the final name"
                    ),
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                )
            forward = [(table_name, backup_name), (staging_name, final_name)]
            rollback = [(final_name, staging_name), (backup_name, table_name)]

        statement = ClickHouseRenameTableStatement(self, forward, on_cluster=cluster)
        rollback_statement = ClickHouseRenameTableStatement(self, rollback, on_cluster=cluster)
        step = ReshapeStep(ReshapeStepRole.SWAP_AFTER, statement, target=final_name)
        if len(forward) == 1:
            strategy = SwapStrategy.ATOMIC_MULTI_RENAME
            atomic = True
            window = "one RENAME TABLE pair; the rename is atomic"
        else:
            strategy = SwapStrategy.SEQUENTIAL_WINDOW
            atomic = False
            window = (
                "one RENAME TABLE statement whose pairs ClickHouse applies "
                "without a transaction; other sessions can see the old name gone "
                "before the staging name appears"
            )
        return TableSwapSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            strategy=strategy,
            atomic=atomic,
            window=window,
            steps=(step,),
            statements=(statement,),
            rollback_statements=(rollback_statement,),
        )

    def suggest_data_copy(self, request: DataCopyRequest) -> DataCopySuggestion:
        if not isinstance(request.source, Table) or not isinstance(request.target, Table):
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason="a copy needs expression Table references on both sides",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.online:
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason=(
                    "ClickHouse has no change-capture stream to keep a table "
                    "writable while its rows are copied"
                ),
                alternatives=(
                    ChangePointFallback.AUTHORISED_PLAN,
                    ChangePointFallback.MIGRATION,
                ),
            )

        partition_id: Optional[str] = None
        if request.target_partition is not None:
            partition_id = _partition_id(request.target_partition)
            if partition_id is None:
                return DataCopySuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    route=DataCopyRoute.UNSUPPORTED,
                    reason=(
                        "a partition copy needs the partition id from "
                        "system.parts.partition_id; ClickHouse addresses partitions "
                        "by server-assigned id"
                    ),
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                )
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.SATISFIED,
                state=SuggestionValueState.VALUED,
                route=DataCopyRoute.PARTITION_ATTACH,
                identity_policy=IdentityPolicy.PRESERVE,
                copy_statements=(
                    ClickHouseAttachPartitionStatement(
                        self,
                        request.target.name,
                        partition_id,
                        schema=request.target.catalog_name,
                    ),
                ),
                requires_quiesce=True,
                requires_data=False,
            )

        if not request.chunk_key:
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason=(
                    "an INSERT ... SELECT copy needs a chunk key; the caller supplies "
                    "one that identifies each batch"
                ),
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )
        return DataCopySuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            route=DataCopyRoute.INSERT_SELECT,
            chunk_key=request.chunk_key,
            batch_limit=request.batch_size,
            order_key=request.order_key or request.chunk_key,
            identity_policy=IdentityPolicy.PRESERVE,
            requires_quiesce=True,
            requires_data=True,
        )

    def suggest_table_reshape(self, request: TableReshapeRequest) -> TableReshapeSuggestion:
        requested = tuple(str(item) for item in request.requested)
        route = (
            ReshapeRoute.SHADOW if request.mode is ReshapeMode.RESHAPE else ReshapeRoute.SPLIT_MERGE
        )
        reasons = {
            name: "ClickHouse does not report this property for this reshape answer"
            for name in requested
        }

        if not all(isinstance(item, Table) for item in request.sources) or not all(
            isinstance(item, Table) for item in request.targets
        ):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="a reshape needs expression Table references for sources and targets",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                property_reports=suggestion_property_reports(requested, (), reasons),
            )

        if request.strategy is ReshapeStrategy.NATIVE:
            if request.mode is not ReshapeMode.RESHAPE:
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=ReshapeRoute.NATIVE,
                    reason=(
                        "ClickHouse can only rewrite a one-to-one reshape in place; "
                        "a split or merge needs the shadow route"
                    ),
                    alternatives=(
                        ChangePointFallback.REBUILD,
                        ChangePointFallback.MIGRATION,
                    ),
                    property_reports=suggestion_property_reports(requested, (), reasons),
                )
            if request.online:
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=ReshapeRoute.NATIVE,
                    reason=(
                        "ClickHouse has no change-capture stream to keep the table "
                        "writable while a native rewrite runs"
                    ),
                    alternatives=(
                        ChangePointFallback.AUTHORISED_PLAN,
                        ChangePointFallback.MIGRATION,
                    ),
                    property_reports=suggestion_property_reports(requested, (), reasons),
                )
            if request.dependents:
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=ReshapeRoute.NATIVE,
                    dependents_policy=DependentsPolicy.BLOCK,
                    reason=(
                        "dependent objects were named but no rebuild statement for "
                        "them was supplied; ClickHouse does not recreate materialized "
                        "views when a column type changes"
                    ),
                    alternatives=(
                        ChangePointFallback.AUTHORISED_PLAN,
                        ChangePointFallback.SEPARATE_STATEMENT,
                    ),
                    property_reports=suggestion_property_reports(requested, (), reasons),
                )
            if len(request.target_declarations) != 1 or not isinstance(
                request.target_declarations[0], CreateTableStatement
            ):
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=ReshapeRoute.NATIVE,
                    reason=(
                        "a native ClickHouse rewrite needs the full CREATE TABLE "
                        "declaration it is asked to reach"
                    ),
                    alternatives=(
                        ChangePointFallback.SUPPLY_DECLARATION,
                        ChangePointFallback.MIGRATION,
                    ),
                    property_reports=suggestion_property_reports(requested, (), reasons),
                )
            declaration = request.target_declarations[0]
            source = request.sources[0]
            target = request.targets[0]
            if source.name != target.name or source.catalog_name != target.catalog_name:
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=ReshapeRoute.NATIVE,
                    reason=(
                        "a native rewrite keeps the table's own name; a different "
                        "target name is a swap and needs the shadow route"
                    ),
                    alternatives=(
                        ChangePointFallback.REBUILD,
                        ChangePointFallback.MIGRATION,
                    ),
                    property_reports=suggestion_property_reports(requested, (), reasons),
                )
            unsupported_constraints = [
                constraint
                for constraint in declaration.table_constraints
                if not isinstance(constraint.branch, TablePrimaryKeyConstraint)
            ]
            if declaration.indexes or unsupported_constraints:
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=ReshapeRoute.NATIVE,
                    reason=(
                        "ClickHouse's MODIFY COLUMN cannot add skip indexes or "
                        "constraints to an existing table; the shadow rebuild is the "
                        "executable route"
                    ),
                    alternatives=(
                        ChangePointFallback.REBUILD,
                        ChangePointFallback.MIGRATION,
                    ),
                    property_reports=suggestion_property_reports(requested, (), reasons),
                )
            for mapping in request.column_mappings[0] if request.column_mappings else ():
                if isinstance(mapping, tuple) and len(mapping) == 2 and mapping[0] != mapping[1]:
                    return TableReshapeSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        mode=request.mode,
                        route=ReshapeRoute.NATIVE,
                        reason=(
                            "ClickHouse spells a column rename and a type change as "
                            "two separate ALTER actions; a one-phase native reshape "
                            "cannot rename and modify the same column"
                        ),
                        alternatives=(
                            ChangePointFallback.REBUILD,
                            ChangePointFallback.MIGRATION,
                        ),
                        property_reports=suggestion_property_reports(requested, (), reasons),
                    )
            if not declaration.columns:
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=ReshapeRoute.NATIVE,
                    reason="the target declaration names no column to modify",
                    alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                    property_reports=suggestion_property_reports(requested, (), reasons),
                )
            native_statements = tuple(
                AlterTableStatement(
                    self,
                    source,
                    ModifyColumnAction(
                        self,
                        self._project_column_definition(
                            column,
                            key_columns=tuple(self._primary_key_columns(declaration)),
                            widen_integers=len(self._primary_key_columns(declaration))
                            == 1,
                        ),
                    ),
                )
                for column in declaration.columns
            )
            native = NativeRebuildPlan(
                statements=native_statements,
                atomic=False,
                online=False,
                locks="none: ClickHouse applies each ALTER as a background mutation",
                space="a rewritten part set for every modified column",
                rollback_statements=(),
                reason=(
                    "MODIFY COLUMN rewrites each declared column in place; the old "
                    "type is not recoverable from this request, so there is no "
                    "rollback chain"
                ),
            )
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.SATISFIED,
                state=SuggestionValueState.VALUED,
                mode=request.mode,
                route=ReshapeRoute.NATIVE,
                native=native,
                statements=native_statements,
                requires_quiesce=False,
                requires_data=True,
                dependents_policy=DependentsPolicy.UNKNOWN,
                property_reports=suggestion_property_reports(
                    requested, ("route", "native"), reasons
                ),
            )

        if request.online:
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason=(
                    "ClickHouse cannot keep a table writable while a shadow copy runs "
                    "without a change-capture stream"
                ),
                alternatives=(
                    ChangePointFallback.AUTHORISED_PLAN,
                    ChangePointFallback.MIGRATION,
                ),
                property_reports=suggestion_property_reports(requested, (), reasons),
            )
        if request.dependents:
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                dependents_policy=DependentsPolicy.BLOCK,
                reason=(
                    "dependent objects were named but no rebuild statement for them "
                    "was supplied; ClickHouse's rename does not recreate materialized "
                    "views"
                ),
                alternatives=(
                    ChangePointFallback.AUTHORISED_PLAN,
                    ChangePointFallback.SEPARATE_STATEMENT,
                ),
                property_reports=suggestion_property_reports(requested, (), reasons),
            )
        if len(request.staging_names) != len(request.targets):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="the shadow route needs one staging name per target",
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                property_reports=suggestion_property_reports(requested, (), reasons),
            )
        if len(request.backup_names) != len(request.sources):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="the shadow route needs one backup name per source",
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                property_reports=suggestion_property_reports(requested, (), reasons),
            )
        if request.mode is ReshapeMode.SPLIT and not request.split_rules:
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="a split needs the per-target rules that select each target's rows",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                property_reports=suggestion_property_reports(requested, (), reasons),
            )
        if request.mode is ReshapeMode.MERGE and not request.merge_rules:
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="a merge needs the per-source rules that map each source's rows",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                property_reports=suggestion_property_reports(requested, (), reasons),
            )
        if len(request.target_declarations) != len(request.targets):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason=(
                    "a ClickHouse staging table needs a full CREATE TABLE declaration "
                    "per target, because it cannot inherit an engine and sort key that "
                    "was never declared"
                ),
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                property_reports=suggestion_property_reports(requested, (), reasons),
            )
        for declaration in request.target_declarations:
            if not isinstance(declaration, CreateTableStatement):
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=route,
                    reason=(
                        "the target declaration must be a CreateTableStatement "
                        "expression so the staging table can be created exactly"
                    ),
                    alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                    property_reports=suggestion_property_reports(requested, (), reasons),
                )

        chunk_keys: List[Tuple[str, ...]] = []
        for declaration in request.target_declarations:
            key: Tuple[str, ...] = ()
            for column in declaration.columns:
                for constraint in column.constraints:
                    if isinstance(constraint.branch, ColumnPrimaryKeyConstraint):
                        key = (column.name,)
                        break
                if key:
                    break
            if not key and declaration.table_options is not None:
                for clause in vars(declaration.table_options).get("table_storage_options", ()):
                    if clause.option in (
                        ClickHouseStorageOptionKind.ORDER_BY,
                        ClickHouseStorageOptionKind.PRIMARY_KEY,
                    ):
                        items = (
                            clause.value
                            if isinstance(clause.value, (list, tuple))
                            else (clause.value,)
                        )
                        names = tuple(
                            item.name if isinstance(item, ColumnBase) else None for item in items
                        )
                        if names and all(isinstance(name, str) and name for name in names):
                            key = names
                            break
            if not key:
                for constraint in declaration.table_constraints:
                    branch = constraint.branch
                    if isinstance(branch, TablePrimaryKeyConstraint):
                        key = tuple(branch.columns)
                        break
            chunk_keys.append(key)

        partition_id: Optional[str] = None
        if request.target_partition is not None:
            partition_id = _partition_id(request.target_partition)
            if partition_id is None:
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=route,
                    reason=(
                        "a partition copy needs the partition id from "
                        "system.parts.partition_id; ClickHouse addresses partitions "
                        "by server-assigned id"
                    ),
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                    property_reports=suggestion_property_reports(requested, (), reasons),
                )

        if partition_id is None and any(not key for key in chunk_keys):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason=(
                    "an INSERT ... SELECT copy needs the target's sort/primary key as "
                    "its chunk key; declare ORDER BY / PRIMARY KEY in the target "
                    "declaration or supply a partition target"
                ),
                alternatives=(
                    ChangePointFallback.SUPPLY_DECLARATION,
                    ChangePointFallback.SUPPLY_FIELD,
                ),
                property_reports=suggestion_property_reports(requested, (), reasons),
            )

        if (
            len({target.name for target in request.targets}) != len(request.targets)
            or len(set(request.staging_names)) != len(request.staging_names)
            or len(set(request.backup_names)) != len(request.backup_names)
        ):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason=(
                    "target, staging and backup names must each be distinct within " "their own set"
                ),
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                property_reports=suggestion_property_reports(requested, (), reasons),
            )

        cluster: Optional[str] = None
        for declaration in request.target_declarations:
            options = declaration.table_options
            candidate = vars(options).get("on_cluster", None) if options is not None else None
            if isinstance(candidate, str) and candidate.strip():
                cluster = candidate
                break
        if cluster is None:
            candidate = self.on_cluster
            if isinstance(candidate, str) and candidate.strip():
                cluster = candidate

        staging_tables: List[Table] = []
        create_statements: List[CreateTableStatement] = []
        create_steps: List[ReshapeStep] = []
        for position, target in enumerate(request.targets):
            staging = Table(
                self,
                request.staging_names[position],
                catalog_name=target.catalog_name,
            )
            staging_tables.append(staging)
            declaration = request.target_declarations[position]
            statement = CreateTableStatement(
                self,
                staging,
                declaration.columns,
                indexes=declaration.indexes,
                table_constraints=declaration.table_constraints,
                temporary=declaration.temporary,
                if_not_exists=False,
                inherits=declaration.inherits,
                tablespace=declaration.tablespace,
                storage_options=declaration.storage_options,
                partition=declaration.partition,
                table_options=declaration.table_options,
            )
            create_statements.append(statement)
            create_steps.append(
                ReshapeStep(ReshapeStepRole.CREATE_STAGING, statement, target=staging.name)
            )

        copies: List[DataCopySuggestion] = []
        if request.mode is ReshapeMode.MERGE:
            copy_count = len(request.sources)
            copy_targets = [staging_tables[0]] * copy_count
            copy_keys = [chunk_keys[0]] * copy_count
        else:
            copy_count = len(request.targets)
            copy_targets = staging_tables
            copy_keys = chunk_keys
        for position in range(copy_count):
            if partition_id is not None:
                copies.append(
                    DataCopySuggestion(
                        status=SuggestionAnswerStatus.SATISFIED,
                        state=SuggestionValueState.VALUED,
                        route=DataCopyRoute.PARTITION_ATTACH,
                        identity_policy=IdentityPolicy.PRESERVE,
                        copy_statements=(
                            ClickHouseAttachPartitionStatement(
                                self,
                                copy_targets[position].name,
                                partition_id,
                                schema=copy_targets[position].catalog_name,
                            ),
                        ),
                        requires_quiesce=True,
                        requires_data=False,
                    )
                )
            else:
                rule = None
                if request.mode is ReshapeMode.SPLIT and request.split_rules:
                    rule = request.split_rules[position]
                elif request.mode is ReshapeMode.MERGE and request.merge_rules:
                    rule = request.merge_rules[position]
                copies.append(
                    DataCopySuggestion(
                        status=SuggestionAnswerStatus.SATISFIED,
                        state=SuggestionValueState.VALUED,
                        route=DataCopyRoute.INSERT_SELECT,
                        chunk_key=copy_keys[position],
                        order_key=copy_keys[position],
                        source_filter=(rule if isinstance(rule, BaseExpression) else None),
                        identity_policy=IdentityPolicy.PRESERVE,
                        requires_quiesce=True,
                        requires_data=True,
                    )
                )

        if request.mode is ReshapeMode.SPLIT:
            swap_groups: List[Tuple[List[Tuple[str, str]], List[Tuple[str, str]], str]] = []
            for position, target in enumerate(request.targets):
                pairs = [(request.staging_names[position], target.name)]
                inverse = [(target.name, request.staging_names[position])]
                if position == 0:
                    for source_position, source in enumerate(request.sources):
                        pairs.insert(
                            0, (source.name, request.backup_names[source_position])
                        )
                        inverse.append(
                            (request.backup_names[source_position], source.name)
                        )
                swap_groups.append((pairs, inverse, target.name))
        else:
            final_pairs = [
                (source.name, request.backup_names[position])
                for position, source in enumerate(request.sources)
            ]
            final_pairs.append((request.staging_names[0], request.targets[0].name))
            final_inverse = [(request.targets[0].name, request.staging_names[0])]
            final_inverse.extend(
                (request.backup_names[position], request.sources[position].name)
                for position in reversed(range(len(request.sources)))
            )
            swap_groups = [(final_pairs, final_inverse, request.targets[0].name)]

        swaps: List[TableSwapSuggestion] = []
        swap_steps: List[ReshapeStep] = []
        swap_statements: List[Any] = []
        swap_rollbacks: List[Any] = []
        windows: List[str] = []
        for pairs, inverse, target_name in swap_groups:
            rename_statement = ClickHouseRenameTableStatement(
                self, pairs, on_cluster=cluster
            )
            rollback_statement = ClickHouseRenameTableStatement(
                self, inverse, on_cluster=cluster
            )
            if len(pairs) == 1:
                swap_strategy = SwapStrategy.ATOMIC_MULTI_RENAME
                swap_atomic = True
                swap_window = "one RENAME TABLE pair; the rename is atomic"
            else:
                swap_strategy = SwapStrategy.SEQUENTIAL_WINDOW
                swap_atomic = False
                swap_window = (
                    "one RENAME TABLE statement whose pairs ClickHouse applies "
                    "without a transaction; other sessions can see the old name gone "
                    "before the staging name appears"
                )
            step = ReshapeStep(
                ReshapeStepRole.SWAP_AFTER, rename_statement, target=target_name
            )
            swaps.append(
                TableSwapSuggestion(
                    status=SuggestionAnswerStatus.SATISFIED,
                    state=SuggestionValueState.VALUED,
                    strategy=swap_strategy,
                    atomic=swap_atomic,
                    window=swap_window,
                    steps=(step,),
                    statements=(rename_statement,),
                    rollback_statements=(rollback_statement,),
                )
            )
            swap_steps.append(step)
            swap_statements.append(rename_statement)
            swap_rollbacks.append(rollback_statement)
            windows.append(swap_window)

        return TableReshapeSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            mode=request.mode,
            route=route,
            swaps=tuple(swaps),
            copies=tuple(copies),
            steps=tuple(create_steps + swap_steps),
            statements=tuple(create_statements + swap_statements),
            window="; ".join(windows),
            rollback_statements=tuple(reversed(swap_rollbacks)),
            requires_quiesce=True,
            requires_data=any(copy.requires_data for copy in copies),
            dependents_policy=DependentsPolicy.UNKNOWN,
            property_reports=suggestion_property_reports(
                requested, ("route", "swap", "copy", "identity"), reasons
            ),
        )
