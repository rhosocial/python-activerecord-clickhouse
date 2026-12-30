# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/_alter_common.py
"""Shared helpers for ClickHouse's per-operation ALTER suggestions.

Every ALTER operation is its own decision point: one request class, one
protocol, one ``suggest_alter_<operation>`` method and one value class.  The
helpers here create those values in one place so each mixin only states what
ClickHouse can do for its operation -- the property reports, the failure
policy and the non-transactional advisories are the same questions everywhere.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence, Tuple

from ....expression.objects import Table
from ....suggestion import (
    ChangePointFallback,
    SuggestionAnswerStatus,
    SuggestionValueState,
    chain_advisories,
    dialect_transactional_ddl,
    failure_policy,
    suggestion_property_reports,
)

__all__ = ["ClickHouseAlterSuggestionBase"]


class ClickHouseAlterSuggestionBase:
    """Helpers shared by ClickHouse's per-operation ALTER suggestion mixins."""

    def _alter_table(self, request: Any) -> Optional[Table]:
        """The request's table reference when it names a real ``Table``."""
        table = request.table
        return table if isinstance(table, Table) else None

    def _alter_reports(
        self,
        request: Any,
        honoured: Sequence[Any] = (),
        reasons: Optional[dict] = None,
    ) -> Tuple[Any, ...]:
        """One report per requested property, in request order."""
        return suggestion_property_reports(request.requested, honoured, reasons)

    def _alter_table_refusal(self, request: Any, value_class: Any) -> Any:
        """The refusal every operation gives when no table is named."""
        reason = "ALTER TABLE needs an expression Table reference"
        return value_class(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            reason=reason,
            property_reports=self._alter_reports(
                request, (), {item: reason for item in request.requested}
            ),
        )

    def _alter_refused(
        self,
        request: Any,
        value_class: Any,
        *,
        reason: str,
        alternatives: Sequence[Any] = (),
        fallbacks: Sequence[Any] = (ChangePointFallback.MIGRATION,),
        honoured: Sequence[Any] = (),
        reasons: Optional[dict] = None,
    ) -> Any:
        """An absent refusal naming typed alternatives or fallbacks and a reason."""
        report_reasons = {item: reason for item in request.requested}
        report_reasons.update(reasons or {})
        return value_class(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            alternatives=tuple(alternatives),
            fallbacks=tuple(fallbacks),
            reason=reason,
            property_reports=self._alter_reports(request, honoured, report_reasons),
        )

    def _alter_valued(
        self,
        request: Any,
        value_class: Any,
        steps: Sequence[Any],
        *,
        honoured: Sequence[Any] = (),
        reasons: Optional[dict] = None,
        requires_data: bool = False,
        rebuild: Any = None,
    ) -> Any:
        """A satisfied chain whose failure policy follows the DDL promise."""
        steps = tuple(steps)
        transactional = dialect_transactional_ddl(self)
        return value_class(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            steps=steps,
            property_reports=self._alter_reports(request, honoured, reasons),
            failure_policy=failure_policy(transactional, len(steps)),
            advisories=chain_advisories(transactional, len(steps)),
            requires_data=requires_data,
            rebuild=rebuild,
        )
