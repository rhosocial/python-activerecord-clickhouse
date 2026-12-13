# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/olap_mutation_cost_suggestion.py
"""UPDATE/DELETE cost advice: what an edit costs here, and what to write instead."""

from typing import Protocol, runtime_checkable

from .olap_common import OLAPAdvice, OLAPAdviceAction, OLAPAdviceRequest

__all__ = [
    "ClickHouseOLAPMutationCostSuggestionMixin",
    "ClickHouseOLAPMutationCostSuggestionSupport",
]


@runtime_checkable
class ClickHouseOLAPMutationCostSuggestionSupport(Protocol):
    """The dialect answers "what does an edit to this table cost"."""

    def suggest_clickhouse_olap_mutation_cost(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:  # pragma: no cover - protocol
        ...


class ClickHouseOLAPMutationCostSuggestionMixin:
    """An edit rewrites parts; say that before the caller writes one.

    This backend's UPDATE and DELETE are lightweight mutations, run with
    ``mutations_sync=1`` so the statement blocks until the mutation is applied.
    Sorting-key columns cannot be updated at all. None of that is visible from
    the API surface, so the advice states it and names the append-shaped
    alternative.

    Execution fact, kept separate from the advice: ``affected_rows`` for
    UPDATE/DELETE is a **pre-count of the rows the WHERE predicate matches**,
    measured before the mutation runs, not a count of rows the engine changed.
    """

    def suggest_clickhouse_olap_mutation_cost(self, request: OLAPAdviceRequest) -> OLAPAdvice:
        return OLAPAdvice(
            target="mutation_cost",
            status="advice",
            summary="UPDATE/DELETE rewrite the affected parts. A small edit is expensive and "
            "cannot be rolled back.",
            reasons=(
                "This engine appends parts and merges in the background, so a mutation rewrites "
                "every part the predicate touches rather than changing a row in place.",
                "Each statement executes on its own: there is no cross-statement transaction, so "
                "a failed step does not undo the ones before it.",
                "A sorting-key column cannot be updated at all. Changing one means rewriting the "
                "row (delete plus insert) or the table.",
            ),
            facts=(
                "``affected_rows`` for an edit on the table is the count of rows matching the "
                "predicate, measured before the mutation runs -- not a count of rows changed.",
            ),
            actions=(
                OLAPAdviceAction(
                    intent="use",
                    kind="table_engine",
                    engine="ReplacingMergeTree",
                    detail="Express an update as writing a new version. The merge retires the "
                    "old one, so read-time convergence is then a query concern.",
                ),
                OLAPAdviceAction(
                    intent="use",
                    kind="table_engine",
                    engine="CollapsingMergeTree",
                    detail="Express a delete as a cancel row with the opposite sign. The merge "
                    "folds the pair away.",
                ),
                OLAPAdviceAction(
                    intent="avoid",
                    kind="row_at_a_time_update",
                    detail="One mutation per statement, each rewriting parts: prefer a bulk write, "
                    "or retiring a whole partition.",
                ),
            ),
        )
