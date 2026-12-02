# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/olap_final_consistency_suggestion.py
"""Read-shape advice for engines that deduplicate during a merge."""
from typing import Protocol, runtime_checkable

from .olap_common import OLAPAdvice, OLAPAdviceAction, OLAPAdviceRequest

__all__ = [
    "ClickHouseOLAPFinalConsistencySuggestionMixin",
    "ClickHouseOLAPFinalConsistencySuggestionSupport",
]


@runtime_checkable
class ClickHouseOLAPFinalConsistencySuggestionSupport(Protocol):
    """The dialect answers "what does a read see before the merge runs"."""

    def suggest_olap_final_consistency(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:  # pragma: no cover - protocol
        ...


class ClickHouseOLAPFinalConsistencySuggestionMixin:
    """``FINAL`` converges a read; it is not a transaction barrier.

    On an engine that retires old versions during a background merge, a read
    may see both versions until the merge runs. ``FINAL`` asks the server to
    collapse them at read time -- which costs work, and which only means
    anything on an engine that collapses at all: a plain ``MergeTree``
    answers ``Storage MergeTree doesn't support FINAL``. The advice says both,
    because a reader who mistakes it for a lock will build the wrong thing.
    """

    def suggest_olap_final_consistency(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:
        return OLAPAdvice(
            target="final_consistency",
            status="advice",
            summary="A deduplicated read is eventually consistent; FINAL converges it at read "
                    "cost, and is not a barrier.",
            reasons=(
                "Old versions are retired by a background merge, so a read issued before that "
                "merge can see both versions of a row.",
                "FINAL asks the server to collapse them for that read. It is a modifier on the "
                "read, not a guarantee about when the merge happens.",
                "It only means anything on an engine that collapses: a plain MergeTree rejects "
                "it outright, so the spelling is not portable across engines.",
                "There is no cross-statement transaction here to wait behind, so a read that "
                "must not see an old version has to be expressed as a query (latest version per "
                "key, or FINAL).",
            ),
            actions=(
                OLAPAdviceAction(
                    "use-Expression",
                    "FINAL",
                    "On a collapsing engine, when a read must see rows collapsed. Priced: the "
                    "server does the merge's work per read.",
                ),
                OLAPAdviceAction(
                    "avoid",
                    "FINAL on a plain MergeTree",
                    "The server rejects it: that engine has nothing to collapse.",
                ),
                OLAPAdviceAction(
                    "avoid",
                    "FINAL as a substitute for a transaction",
                    "It converges a read; it commits nothing and rolls nothing back.",
                ),
            )
        )