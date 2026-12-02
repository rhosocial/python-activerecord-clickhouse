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

    def suggest_olap_mutation_cost(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:  # pragma: no cover - protocol
        ...


class ClickHouseOLAPMutationCostSuggestionMixin:
    """An edit rewrites parts; say that before the caller writes one.

    This backend's UPDATE and DELETE are lightweight mutations, run with
    ``mutations_sync=1`` so the statement blocks until the mutation is applied
    -- and ``affected_rows`` is a **pre-count of the rows the WHERE matches**,
    not a count of rows the engine changed. Sorting-key columns cannot be
    updated at all. None of that is visible from the API surface, so the
    advice states it and names the append-shaped alternative.
    """

    def suggest_olap_mutation_cost(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:
        return OLAPAdvice(
            target="mutation_cost",
            status="advice",
            summary="UPDATE/DELETE rewrite the affected parts; a small edit is expensive and "
                    "cannot be rolled back.",
            reasons=(
                "This engine appends parts and merges in the background, so a mutation rewrites "
                "every part the predicate touches rather than changing a row in place.",
                "Each statement executes on its own: there is no cross-statement transaction, so "
                "a failed step does not undo the ones before it.",
                f"``affected_rows`` for an edit on {request.table} is the count of rows matching "
                "the predicate, measured before the mutation runs -- not a count of rows changed.",
                "A sorting-key column cannot be updated at all; changing one means rewriting the "
                "row (delete plus insert) or the table.",
            ),
            actions=(
                OLAPAdviceAction(
                    "use-Expression",
                    "ReplacingMergeTree(version)",
                    "Express an update as writing a new version; the merge retires the old one. "
                    "Read-time convergence is then a query concern (see the final_consistency "
                    "advice).",
                ),
                OLAPAdviceAction(
                    "use-Expression",
                    "CollapsingMergeTree(Sign)",
                    "Express a delete as a cancel row with the opposite sign; the merge folds the "
                    "pair away.",
                ),
                OLAPAdviceAction(
                    "avoid",
                    "row-at-a-time UPDATE in a loop",
                    "One mutation per statement, each rewriting parts: prefer a bulk write, or "
                    "retiring a whole partition.",
                ),
            )
        )