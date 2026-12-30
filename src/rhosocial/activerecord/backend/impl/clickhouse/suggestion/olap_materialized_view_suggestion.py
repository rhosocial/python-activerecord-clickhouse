# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/olap_materialized_view_suggestion.py
"""Pre-aggregation advice: a view is the read model, and it needs a folding target."""

from typing import Protocol, runtime_checkable

from .olap_common import OLAPAdvice, OLAPAdviceAction, OLAPAdviceRequest

__all__ = [
    "ClickHouseOLAPMaterializedViewSuggestionMixin",
    "ClickHouseOLAPMaterializedViewSuggestionSupport",
]


@runtime_checkable
class ClickHouseOLAPMaterializedViewSuggestionSupport(Protocol):
    """The dialect answers "how should a pre-aggregation be created"."""

    def suggest_clickhouse_olap_materialized_view(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:  # pragma: no cover - protocol
        ...


class ClickHouseOLAPMaterializedViewSuggestionMixin:
    """Pre-aggregate into a view over a folding target table.

    The trigger and the target are separate questions. This backend can format
    both an insert-triggered view and a refreshable one (a scheduled refresh
    with an optional dependency order), and the refresh is its own statement,
    so a scheduled read model is expressible. What the advice adds is the
    pairing: the target table should be an engine that folds rows, or the
    aggregate grows without converging.
    """

    def suggest_clickhouse_olap_materialized_view(self, request: OLAPAdviceRequest) -> OLAPAdvice:
        return OLAPAdvice(
            target="materialized_view",
            status="advice",
            summary="Pre-aggregate into a materialized view whose target table folds rows.",
            reasons=(
                "A view over a plain storing table accumulates every row the source produces, "
                "which is the cost the aggregation was meant to avoid.",
                "A folding target folds rows as the merge runs, so the read model converges "
                "instead of only growing.",
                "Both trigger shapes are renderable here: insert-triggered, and a refreshable "
                "view with its own schedule -- so the refresh is a statement, not a convention.",
            ),
            actions=(
                OLAPAdviceAction(
                    intent="use",
                    kind="table_engine",
                    engine="SummingMergeTree",
                    detail="Give the view a target that folds rows during the merge.",
                ),
                OLAPAdviceAction(
                    intent="use",
                    kind="table_engine",
                    engine="AggregatingMergeTree",
                    detail="The same folding role for aggregate states that need their own "
                    "merge combinator.",
                ),
                OLAPAdviceAction(
                    intent="use",
                    kind="view_refresh",
                    detail="For a scheduled or dependency-ordered read model, express the refresh "
                    "explicitly rather than rebuilding by hand.",
                ),
                OLAPAdviceAction(
                    intent="avoid",
                    kind="plain_storage_view_target",
                    detail="A view over a plain storing table only grows. The aggregation cost "
                    "comes straight back.",
                ),
            ),
        )
