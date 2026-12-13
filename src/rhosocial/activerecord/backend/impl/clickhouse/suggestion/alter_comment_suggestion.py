# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/alter_comment_suggestion.py
"""ClickHouse's ALTER comment suggestion.

The backend models comments inline on a declaration, not as a standalone
``ALTER ... COMMENT`` expression, so the operation is refused with the
migration route.
"""

from __future__ import annotations

from ....suggestion import (
    AlterCommentRequest,
    AlterCommentSuggestion,
)
from ._alter_common import ClickHouseAlterSuggestionBase

__all__ = ["ClickHouseAlterCommentSuggestionMixin"]


class ClickHouseAlterCommentSuggestionMixin(ClickHouseAlterSuggestionBase):
    """Refuse a standalone ALTER of a table or column comment."""

    def suggest_alter_comment(self, request: AlterCommentRequest) -> AlterCommentSuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterCommentSuggestion)
        return self._alter_refused(
            request,
            AlterCommentSuggestion,
            reason="ClickHouse comments have no modelled ALTER expression",
        )
