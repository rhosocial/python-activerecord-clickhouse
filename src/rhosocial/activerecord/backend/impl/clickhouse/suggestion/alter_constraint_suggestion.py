# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/alter_constraint_suggestion.py
"""ClickHouse's per-operation ALTER constraint and primary-key suggestions.

ClickHouse has no enforceable table constraints and no primary-key constraint
object: the sorting key is an ORDER BY clause, not a constraint that can be
added or dropped.  Every one of these operations is refused with the migration
route, which is where the declaration is rewritten.
"""

from __future__ import annotations

from ....suggestion import (
    AlterAddConstraintRequest,
    AlterAddConstraintSuggestion,
    AlterAddPrimaryKeyRequest,
    AlterAddPrimaryKeySuggestion,
    AlterDropConstraintRequest,
    AlterDropConstraintSuggestion,
    AlterDropPrimaryKeyRequest,
    AlterDropPrimaryKeySuggestion,
    AlterRenameConstraintRequest,
    AlterRenameConstraintSuggestion,
)
from ._alter_common import ClickHouseAlterSuggestionBase

__all__ = ["ClickHouseAlterConstraintSuggestionMixin"]

#: The reason every constraint-family operation shares.
_NO_TABLE_CONSTRAINTS = "ClickHouse has no table constraints"
_NO_PRIMARY_KEY = "ClickHouse has no primary-key constraint object"


class ClickHouseAlterConstraintSuggestionMixin(ClickHouseAlterSuggestionBase):
    """Refuse ClickHouse's constraint-family ALTER operations."""

    def suggest_alter_add_constraint(
        self, request: AlterAddConstraintRequest
    ) -> AlterAddConstraintSuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterAddConstraintSuggestion)
        return self._alter_refused(
            request, AlterAddConstraintSuggestion, reason=_NO_TABLE_CONSTRAINTS
        )

    def suggest_alter_drop_constraint(
        self, request: AlterDropConstraintRequest
    ) -> AlterDropConstraintSuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterDropConstraintSuggestion)
        return self._alter_refused(
            request, AlterDropConstraintSuggestion, reason=_NO_TABLE_CONSTRAINTS
        )

    def suggest_alter_rename_constraint(
        self, request: AlterRenameConstraintRequest
    ) -> AlterRenameConstraintSuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterRenameConstraintSuggestion)
        return self._alter_refused(
            request, AlterRenameConstraintSuggestion, reason=_NO_TABLE_CONSTRAINTS
        )

    def suggest_alter_add_primary_key(
        self, request: AlterAddPrimaryKeyRequest
    ) -> AlterAddPrimaryKeySuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterAddPrimaryKeySuggestion)
        return self._alter_refused(request, AlterAddPrimaryKeySuggestion, reason=_NO_PRIMARY_KEY)

    def suggest_alter_drop_primary_key(
        self, request: AlterDropPrimaryKeyRequest
    ) -> AlterDropPrimaryKeySuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterDropPrimaryKeySuggestion)
        return self._alter_refused(request, AlterDropPrimaryKeySuggestion, reason=_NO_PRIMARY_KEY)
