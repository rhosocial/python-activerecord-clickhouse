# src/rhosocial/activerecord/backend/impl/clickhouse/expression/ddl.py
"""ClickHouse migration-facing DDL surface.

Re-exports base DDL statements/actions and ClickHouse-specific DDL statements.
Import migration DDL from this module so migrations stay bound to the ClickHouse
backend's own expression namespace.

ClickHouse DDL/mutation semantics differ from transactional backends (e.g.
ON CLUSTER, ALTER mutations, partition operations, no transactional DDL).
"""

from rhosocial.activerecord.backend.expression.statements.ddl_table import (
    CreateTableStatement,
    DropTableStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_alter import (
    AlterTableStatement,
    AlterTableAction,
    AlterTableActionType,
    AddColumnAction,
    DropColumnAction,
    AlterColumnAction,
    RenameTableAction,
    RenameColumnAction,
    ColumnAlterOperation,
)
from rhosocial.activerecord.backend.expression.statements.ddl_view import (
    CreateViewStatement,
    DropViewStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_database import (
    CreateDatabaseStatement,
    DropDatabaseStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_truncate import (
    TruncateStatement,
)

from .statements.database import (
    ClickHouseCreateDatabaseExpression,
    ClickHouseDropDatabaseExpression,
)
from .statements.materialized_view import (
    ClickHouseCreateMaterializedViewStatement,
    ClickHouseDropMaterializedViewStatement,
    ClickHouseRefreshMaterializedViewStatement,
    ClickHouseModifyMaterializedViewRefreshStatement,
)
from .statements.index import (
    ClickHouseAddIndexStatement,
    ClickHouseDropIndexStatement,
)
from .statements.comment import (
    ClickHouseModifyTableCommentStatement,
    ClickHouseModifyColumnCommentStatement,
)
from .statements.rename_table import ClickHouseRenameTableStatement
from .statements.constraint_modify import (
    ClickHouseModifyConstraintStatement,
)
from .statements.ttl import (
    ClickHouseModifyTTLStatement,
    ClickHouseRemoveTTLStatement,
    ClickHouseMaterializeTTLStatement,
)
from .statements.materialize import (
    ClickHouseMaterializeColumnStatement,
    ClickHouseMaterializeIndexStatement,
)
from .statements.routine import (
    ClickHouseCreateFunctionStatement,
    ClickHouseDropFunctionStatement,
)
from .operators.alter_column import ClickHouseAddColumnAction
from .query_parts.create_table_options import ClickHouseCreateTableOptions
from .query_parts.storage_option import (
    ClickHouseEngineSpec,
    ClickHouseTTLExpression,
    ClickHouseTTLRulesExpression,
    ClickHouseTableStorageOption,
    ClickHouseSetting,
)
from .query_parts.partition import (
    ClickHouseDropPartitionStatement,
    ClickHouseDetachPartitionStatement,
    ClickHouseAttachPartitionStatement,
    ClickHouseReplacePartitionStatement,
    ClickHouseMovePartitionStatement,
    ClickHouseFreezePartitionStatement,
    ClickHouseUnfreezePartitionStatement,
    ClickHouseClearInPartitionStatement,
    ClickHouseOptimizePartitionStatement,
)

__all__ = [
    "CreateTableStatement",
    "DropTableStatement",
    "TruncateStatement",
    "AlterTableStatement",
    "AlterTableAction",
    "AlterTableActionType",
    "AddColumnAction",
    "DropColumnAction",
    "AlterColumnAction",
    "RenameTableAction",
    "RenameColumnAction",
    "ColumnAlterOperation",
    "CreateViewStatement",
    "DropViewStatement",
    "CreateDatabaseStatement",
    "DropDatabaseStatement",
    "ClickHouseCreateDatabaseExpression",
    "ClickHouseDropDatabaseExpression",
    "ClickHouseCreateMaterializedViewStatement",
    "ClickHouseDropMaterializedViewStatement",
    "ClickHouseRefreshMaterializedViewStatement",
    "ClickHouseModifyMaterializedViewRefreshStatement",
    "ClickHouseAddIndexStatement",
    "ClickHouseDropIndexStatement",
    "ClickHouseModifyTableCommentStatement",
    "ClickHouseModifyColumnCommentStatement",
    "ClickHouseRenameTableStatement",
    "ClickHouseModifyConstraintStatement",
    "ClickHouseModifyTTLStatement",
    "ClickHouseRemoveTTLStatement",
    "ClickHouseMaterializeTTLStatement",
    "ClickHouseMaterializeColumnStatement",
    "ClickHouseMaterializeIndexStatement",
    "ClickHouseCreateFunctionStatement",
    "ClickHouseDropFunctionStatement",
    "ClickHouseAddColumnAction",
    "ClickHouseCreateTableOptions",
    "ClickHouseEngineSpec",
    "ClickHouseTTLExpression",
    "ClickHouseTTLRulesExpression",
    "ClickHouseTableStorageOption",
    "ClickHouseSetting",
    "ClickHouseDropPartitionStatement",
    "ClickHouseDetachPartitionStatement",
    "ClickHouseAttachPartitionStatement",
    "ClickHouseReplacePartitionStatement",
    "ClickHouseMovePartitionStatement",
    "ClickHouseFreezePartitionStatement",
    "ClickHouseUnfreezePartitionStatement",
    "ClickHouseClearInPartitionStatement",
    "ClickHouseOptimizePartitionStatement",
]




