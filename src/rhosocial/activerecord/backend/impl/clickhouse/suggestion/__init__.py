# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/__init__.py
"""ClickHouse's concrete backend-suggestion implementations.

Suggestion values are core ``rhosocial.activerecord.backend.suggestion`` data
classes; this package holds only the backend's "how" answers expressed as real
expression chains (never SQL text). Kept separate from ``impl.clickhouse.mixins``
so the suggestion layer is importable without pulling in the SQL mixin bundle.

There is one module per partition-lifecycle point, mirroring the SQLite
suggestion package, plus one module for each of the four migration change
points (column reorder, table constraint change, table index change and
partition scheme change). Shared plan-reading helpers and their common base
live in ``_common.py``. The ``olap_*`` modules are a separate, proprietary
family: ClickHouse's storage-model advice, owned and exported here and never
consumed by AR core (see ``olap_common``).
"""

from ._common import ClickHousePartitionSuggestionBase
from .batch_limits_suggestion import ClickHouseBatchLimitsSuggestionMixin
from .column_reorder_suggestion import ClickHouseColumnReorderSuggestionMixin
from .column_type_suggestion import ClickHouseColumnTypeSuggestionMixin
from .create_table_suggestion import ClickHouseCreateTableSuggestionMixin
from .alter_table_suggestion import ClickHouseAlterTableSuggestionMixin
from .data_adapter_suggestion import ClickHouseDataAdapterSuggestionMixin
from .data_type_suggestion import ClickHouseDataTypeSuggestionMixin
from .data_type_suggestions import ClickHouseDataTypeSuggestionsMixin
from .dml_returning_suggestion import ClickHouseDMLReturningSuggestionMixin
from .upsert_suggestion import ClickHouseUpsertSuggestionMixin
from .drop_table_suggestion import ClickHouseDropTableSuggestionMixin
from .function_suggestion import ClickHouseFunctionSuggestionMixin
from .general_suggestions import (
    ClickHouseCreateTableLayoutSuggestionMixin,
    ClickHouseStringConcatenationSuggestionMixin,
)
from .generated_key_suggestion import ClickHouseGeneratedKeySuggestionMixin
from .index_suggestion import ClickHouseIndexTypeSuggestionMixin
from .olap_common import (
    OLAP_SUGGESTION_TARGETS,
    OLAPAdvice,
    OLAPAdviceAction,
    OLAPAdviceRequest,
    OLAPAdviceTarget,
    suggest_clickhouse_olap,
)
from .olap_materialized_view_suggestion import (
    ClickHouseOLAPMaterializedViewSuggestionMixin,
    ClickHouseOLAPMaterializedViewSuggestionSupport,
)
from .olap_mutation_cost_suggestion import (
    ClickHouseOLAPMutationCostSuggestionMixin,
    ClickHouseOLAPMutationCostSuggestionSupport,
)
from .olap_partition_order_suggestion import (
    ClickHouseOLAPPartitionOrderSuggestionMixin,
    ClickHouseOLAPPartitionOrderSuggestionSupport,
)
from .partition_add_suggestion import ClickHousePartitionAddSuggestionMixin
from .partition_attach_suggestion import ClickHousePartitionAttachSuggestionMixin
from .partition_build_suggestion import ClickHousePartitionBuildSuggestionMixin
from .partition_detach_suggestion import ClickHousePartitionDetachSuggestionMixin
from .partition_drop_suggestion import ClickHousePartitionDropSuggestionMixin
from .partition_merge_suggestion import ClickHousePartitionMergeSuggestionMixin
from .partition_move_suggestion import ClickHousePartitionMoveSuggestionMixin
from .partition_remove_partitioning_suggestion import (
    ClickHousePartitionRemovePartitioningSuggestionMixin,
)
from .partition_retention_suggestion import ClickHousePartitionRetentionSuggestionMixin
from .partition_scheme_change_suggestion import ClickHousePartitionSchemeChangeSuggestionMixin
from .partition_split_suggestion import ClickHousePartitionSplitSuggestionMixin
from .partition_table_drop_suggestion import ClickHousePartitionTableDropSuggestionMixin
from .specific_column_type_suggestion import ClickHouseSpecificColumnTypeSuggestionMixin
from .specific_data_adapter_suggestion import ClickHouseSpecificDataAdapterSuggestionMixin
from .specific_data_type_suggestion import ClickHouseSpecificDataTypeSuggestionMixin
from .substitute_type_suggestion import ClickHouseSubstituteTypeSuggestionMixin
from .table_constraint_change_suggestion import ClickHouseTableConstraintChangeSuggestionMixin
from .table_index_change_suggestion import ClickHouseTableIndexChangeSuggestionMixin
from .table_reshape_suggestion import ClickHouseTableReshapeSuggestionMixin

__all__ = [
    "ClickHousePartitionSuggestionBase",
    "ClickHouseBatchLimitsSuggestionMixin",
    "ClickHouseDataTypeSuggestionsMixin",
    "ClickHouseDataTypeSuggestionMixin",
    "ClickHouseSpecificDataTypeSuggestionMixin",
    "ClickHouseColumnTypeSuggestionMixin",
    "ClickHouseSpecificColumnTypeSuggestionMixin",
    "ClickHouseFunctionSuggestionMixin",
    "ClickHouseSubstituteTypeSuggestionMixin",
    "ClickHouseDataAdapterSuggestionMixin",
    "ClickHouseSpecificDataAdapterSuggestionMixin",
    "ClickHouseColumnReorderSuggestionMixin",
    "ClickHousePartitionSchemeChangeSuggestionMixin",
    "ClickHouseTableConstraintChangeSuggestionMixin",
    "ClickHouseTableIndexChangeSuggestionMixin",
    "ClickHouseTableReshapeSuggestionMixin",
    "ClickHouseGeneratedKeySuggestionMixin",
    "ClickHouseIndexTypeSuggestionMixin",
    "ClickHouseDMLReturningSuggestionMixin",
    "ClickHouseUpsertSuggestionMixin",
    "ClickHouseCreateTableLayoutSuggestionMixin",
    "ClickHouseStringConcatenationSuggestionMixin",
    "ClickHousePartitionAddSuggestionMixin",
    "ClickHousePartitionAttachSuggestionMixin",
    "ClickHousePartitionBuildSuggestionMixin",
    "ClickHousePartitionDetachSuggestionMixin",
    "ClickHousePartitionDropSuggestionMixin",
    "ClickHousePartitionMergeSuggestionMixin",
    "ClickHousePartitionMoveSuggestionMixin",
    "ClickHousePartitionRetentionSuggestionMixin",
    "ClickHousePartitionSplitSuggestionMixin",
    "ClickHousePartitionRemovePartitioningSuggestionMixin",
    "ClickHousePartitionTableDropSuggestionMixin",
    "ClickHouseCreateTableSuggestionMixin",
    "ClickHouseAlterTableSuggestionMixin",
    "ClickHouseDropTableSuggestionMixin",
    "ClickHouseOLAPPartitionOrderSuggestionMixin",
    "ClickHouseOLAPPartitionOrderSuggestionSupport",
    "ClickHouseOLAPMutationCostSuggestionMixin",
    "ClickHouseOLAPMutationCostSuggestionSupport",
    "ClickHouseOLAPMaterializedViewSuggestionMixin",
    "ClickHouseOLAPMaterializedViewSuggestionSupport",
    "OLAPAdvice",
    "OLAPAdviceAction",
    "OLAPAdviceRequest",
    "OLAPAdviceTarget",
    "OLAP_SUGGESTION_TARGETS",
    "suggest_clickhouse_olap",
]
