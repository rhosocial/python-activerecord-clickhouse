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
live in ``_common.py``.
"""

from .olap_common import (
    OLAPAdvice,
    OLAPAdviceAction,
    OLAPAdviceRequest,
    OLAP_SUGGESTION_TARGETS,
    suggest_olap,
)

from .olap_partition_order_suggestion import (
    ClickHouseOLAPPartitionOrderSuggestionMixin,
    ClickHouseOLAPPartitionOrderSuggestionSupport,
)

from .olap_mutation_cost_suggestion import (
    ClickHouseOLAPMutationCostSuggestionMixin,
    ClickHouseOLAPMutationCostSuggestionSupport,
)

from .olap_null_cardinality_suggestion import (
    ClickHouseOLAPNullCardinalitySuggestionMixin,
    ClickHouseOLAPNullCardinalitySuggestionSupport,
)

from .olap_settings_suggestion import (
    ClickHouseOLAPSettingsSuggestionMixin,
    ClickHouseOLAPSettingsSuggestionSupport,
)

from .olap_batch_insert_suggestion import (
    ClickHouseOLAPBatchInsertSuggestionMixin,
    ClickHouseOLAPBatchInsertSuggestionSupport,
)

from .olap_final_consistency_suggestion import (
    ClickHouseOLAPFinalConsistencySuggestionMixin,
    ClickHouseOLAPFinalConsistencySuggestionSupport,
)

from .olap_fail_fast_suggestion import (
    ClickHouseOLAPFailFastSuggestionMixin,
    ClickHouseOLAPFailFastSuggestionSupport,
)

from .olap_materialized_view_suggestion import (
    ClickHouseOLAPMaterializedViewSuggestionMixin,
    ClickHouseOLAPMaterializedViewSuggestionSupport,
)
from ._common import ClickHousePartitionSuggestionBase
from .data_type_suggestions import ClickHouseDataTypeSuggestionsMixin
from .data_type_suggestion import ClickHouseDataTypeSuggestionMixin
from .specific_data_type_suggestion import ClickHouseSpecificDataTypeSuggestionMixin
from .column_type_suggestion import ClickHouseColumnTypeSuggestionMixin
from .specific_column_type_suggestion import ClickHouseSpecificColumnTypeSuggestionMixin
from .function_suggestion import ClickHouseFunctionSuggestionMixin
from .substitute_type_suggestion import ClickHouseSubstituteTypeSuggestionMixin
from .data_adapter_suggestion import ClickHouseDataAdapterSuggestionMixin
from .specific_data_adapter_suggestion import ClickHouseSpecificDataAdapterSuggestionMixin
from .column_reorder_suggestion import ClickHouseColumnReorderSuggestionMixin
from .partition_scheme_change_suggestion import ClickHousePartitionSchemeChangeSuggestionMixin
from .table_constraint_change_suggestion import ClickHouseTableConstraintChangeSuggestionMixin
from .table_index_change_suggestion import ClickHouseTableIndexChangeSuggestionMixin
from .generated_value_suggestion import ClickHouseGeneratedValueSuggestionMixin
from .generated_key_suggestion import ClickHouseGeneratedKeySuggestionMixin
from .dml_returning_suggestion import ClickHouseDMLReturningSuggestionMixin
from .general_suggestions import (
    ClickHouseCreateTableLayoutSuggestionMixin,
    ClickHouseStringConcatenationSuggestionMixin,
)
from .partition_add_suggestion import ClickHousePartitionAddSuggestionMixin
from .partition_build_suggestion import ClickHousePartitionBuildSuggestionMixin
from .partition_drop_suggestion import ClickHousePartitionDropSuggestionMixin
from .partition_merge_suggestion import ClickHousePartitionMergeSuggestionMixin
from .partition_retention_suggestion import ClickHousePartitionRetentionSuggestionMixin
from .partition_split_suggestion import ClickHousePartitionSplitSuggestionMixin
from .partition_table_alter_suggestion import ClickHousePartitionTableAlterSuggestionMixin
from .partition_table_drop_suggestion import ClickHousePartitionTableDropSuggestionMixin

__all__ = [
    "ClickHousePartitionSuggestionBase",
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
    "ClickHouseGeneratedValueSuggestionMixin",
    "ClickHouseGeneratedKeySuggestionMixin",
    "ClickHouseDMLReturningSuggestionMixin",
    "ClickHouseCreateTableLayoutSuggestionMixin",
    "ClickHouseStringConcatenationSuggestionMixin",
    "ClickHousePartitionAddSuggestionMixin",
    "ClickHousePartitionBuildSuggestionMixin",
    "ClickHousePartitionDropSuggestionMixin",
    "ClickHousePartitionMergeSuggestionMixin",
    "ClickHousePartitionRetentionSuggestionMixin",
    "ClickHousePartitionSplitSuggestionMixin",
    "ClickHousePartitionTableAlterSuggestionMixin",
    "ClickHousePartitionTableDropSuggestionMixin",
    "ClickHouseOLAPPartitionOrderSuggestionMixin",
    "ClickHouseOLAPPartitionOrderSuggestionSupport",
    "ClickHouseOLAPMutationCostSuggestionMixin",
    "ClickHouseOLAPMutationCostSuggestionSupport",
    "ClickHouseOLAPNullCardinalitySuggestionMixin",
    "ClickHouseOLAPNullCardinalitySuggestionSupport",
    "ClickHouseOLAPSettingsSuggestionMixin",
    "ClickHouseOLAPSettingsSuggestionSupport",
    "ClickHouseOLAPBatchInsertSuggestionMixin",
    "ClickHouseOLAPBatchInsertSuggestionSupport",
    "ClickHouseOLAPFinalConsistencySuggestionMixin",
    "ClickHouseOLAPFinalConsistencySuggestionSupport",
    "ClickHouseOLAPFailFastSuggestionMixin",
    "ClickHouseOLAPFailFastSuggestionSupport",
    "ClickHouseOLAPMaterializedViewSuggestionMixin",
    "ClickHouseOLAPMaterializedViewSuggestionSupport",
    "OLAPAdvice",
    "OLAPAdviceAction",
    "OLAPAdviceRequest",
    "OLAP_SUGGESTION_TARGETS",
    "suggest_olap",

]
