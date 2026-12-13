# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/alter_table_suggestion.py
"""ClickHouse's per-operation ALTER TABLE suggestions, composed.

Every ALTER intent is its own decision point: one request class, one protocol,
one ``suggest_alter_<operation>`` method and one value class (see core's
``backend.suggestion``).  This module only composes the families; each family
lives in its own module.

There is no family method: the aggregate ``suggest_alter_table`` is gone, so a
caller resolves one operation at a time through ``resolve_alter_suggestion``.
The answers themselves are unchanged -- native chains where ClickHouse has the
statement, and explicit refusals, naming a typed alternative or fallback and a
reason, where it does not.
"""

from __future__ import annotations

from .alter_column_suggestion import ClickHouseAlterColumnSuggestionMixin
from .alter_comment_suggestion import ClickHouseAlterCommentSuggestionMixin
from .alter_constraint_suggestion import ClickHouseAlterConstraintSuggestionMixin
from .alter_index_suggestion import ClickHouseAlterIndexSuggestionMixin
from .alter_partition_suggestion import ClickHouseAlterPartitionSuggestionMixin
from .alter_rename_table_suggestion import ClickHouseAlterRenameTableSuggestionMixin
from .alter_sequence_suggestion import ClickHouseAlterSequenceSuggestionMixin
from .alter_table_options_suggestion import ClickHouseAlterTableOptionsSuggestionMixin

__all__ = ["ClickHouseAlterTableSuggestionMixin"]


class ClickHouseAlterTableSuggestionMixin(
    ClickHouseAlterColumnSuggestionMixin,
    ClickHouseAlterIndexSuggestionMixin,
    ClickHouseAlterConstraintSuggestionMixin,
    ClickHouseAlterCommentSuggestionMixin,
    ClickHouseAlterSequenceSuggestionMixin,
    ClickHouseAlterPartitionSuggestionMixin,
    ClickHouseAlterTableOptionsSuggestionMixin,
    ClickHouseAlterRenameTableSuggestionMixin,
):
    """Every per-operation ALTER decision point ClickHouse answers."""
