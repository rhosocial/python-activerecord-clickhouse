# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/olap_fail_fast_suggestion.py
"""Advice for the capabilities this engine does not have, with the workaround each."""
from typing import Protocol, runtime_checkable

from .olap_common import OLAPAdvice, OLAPAdviceAction, OLAPAdviceRequest

__all__ = [
    "ClickHouseOLAPFailFastSuggestionMixin",
    "ClickHouseOLAPFailFastSuggestionSupport",
]


@runtime_checkable
class ClickHouseOLAPFailFastSuggestionSupport(Protocol):
    """The dialect answers "this feature is missing -- what do I write instead"."""

    def suggest_olap_fail_fast(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:  # pragma: no cover - protocol
        ...


class ClickHouseOLAPFailFastSuggestionMixin:
    """The denied list, each entry with the shape that replaces it.

    This backend refuses what the engine cannot do rather than emulating it,
    so the useful advice is not "it will probably work" but "here is the shape
    that does". A probe belongs with each answer: ``supports_*`` tells the
    caller which branch to take before it writes anything.
    """

    def suggest_olap_fail_fast(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:
        return OLAPAdvice(
            target="fail_fast",
            status="advice",
            summary="Unsupported capabilities refuse with the replacement named; check "
                    "supports_* before writing.",
            reasons=(
                "This engine has no ACID transactions across statements, so rollback cannot be "
                "part of a design; ``transaction()`` is a no-op and each mutation stands alone.",
                "It enforces no FOREIGN KEY and no UNIQUE at write time, so an unnamed "
                "constraint would be accepted and ignored -- the strict formatters refuse the "
                "clause instead.",
                "It has no UPSERT spelling, so a row is either written as a new version or "
                "rewritten by a mutation.",
            ),
            actions=(
                OLAPAdviceAction(
                    "avoid",
                    "FOREIGN KEY / UNIQUE",
                    "Refused. Enforce identity in the application, or let a merge engine "
                    "deduplicate (see mutation_cost).",
                ),
                OLAPAdviceAction(
                    "avoid",
                    "UPSERT / ON CONFLICT / REPLACE INTO",
                    "Refused. Write a new version on a deduplicating engine instead.",
                ),
                OLAPAdviceAction(
                    "avoid",
                    "a cross-statement transaction with rollback",
                    "Refused: ``transaction()`` is a no-op here. Design each mutation to stand "
                    "alone.",
                ),
                OLAPAdviceAction(
                    "use-type",
                    "supports_* probe",
                    "Ask the dialect before writing: a refusal names the alternative in its "
                    "suggestion field.",
                ),
            )
        )