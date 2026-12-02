# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/olap_batch_insert_suggestion.py
"""Write-shape advice: batch the insert, do not issue one per row."""
from typing import Protocol, runtime_checkable

from .olap_common import OLAPAdvice, OLAPAdviceAction, OLAPAdviceRequest

__all__ = [
    "ClickHouseOLAPBatchInsertSuggestionMixin",
    "ClickHouseOLAPBatchInsertSuggestionSupport",
]


@runtime_checkable
class ClickHouseOLAPBatchInsertSuggestionSupport(Protocol):
    """The dialect answers "how should this table be written to"."""

    def suggest_olap_batch_insert(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:  # pragma: no cover - protocol
        ...


class ClickHouseOLAPBatchInsertSuggestionMixin:
    """One statement with many rows; the id sequence is generated in one batch.

    A part is the engine's write unit, so a statement carrying many rows
    builds fewer, fuller parts than the same rows one statement at a time.
    This backend already does its part of that: the row ids for a bulk insert
    are a single consecutive sequence, so the caller's only job is to hand
    the rows over together.
    """

    def suggest_olap_batch_insert(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:
        return OLAPAdvice(
            target="batch_insert",
            status="advice",
            summary="Write many rows per statement; the ids for a batch come as one sequence.",
            reasons=(
                "A part is this engine's write unit, so a multi-row statement produces fewer and "
                "fuller parts than the same rows issued one at a time.",
                "The backend generates a batch's ids as one consecutive sequence, so batching "
                "costs the caller nothing in id handling.",
                "Row-at-a-time writes multiply round trips and part count together, which is the "
                "one thing this engine is least good at.",
            ),
            actions=(
                OLAPAdviceAction(
                    "use-Expression",
                    "bulk_insert",
                    "Hand the rows over in one call rather than saving them in a loop.",
                ),
                OLAPAdviceAction(
                    "avoid",
                    "save() inside a loop",
                    "One statement and one part per iteration; use the batch entry point.",
                ),
            )
        )