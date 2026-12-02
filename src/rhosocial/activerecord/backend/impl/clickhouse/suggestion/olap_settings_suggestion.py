# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/olap_settings_suggestion.py
"""Query-tuning advice: the SETTINGS clause is the tuning surface here."""
from typing import Protocol, runtime_checkable

from .olap_common import OLAPAdvice, OLAPAdviceAction, OLAPAdviceRequest

__all__ = [
    "ClickHouseOLAPSettingsSuggestionMixin",
    "ClickHouseOLAPSettingsSuggestionSupport",
]


@runtime_checkable
class ClickHouseOLAPSettingsSuggestionSupport(Protocol):
    """The dialect answers "where and how do I tune a query"."""

    def suggest_olap_settings(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:  # pragma: no cover - protocol
        ...


class ClickHouseOLAPSettingsSuggestionMixin:
    """Tune with SETTINGS -- per query, and per table where the engine accepts it.

    The MySQL-shaped way to hint a query is the ``/*+ SET_VAR(...) */``
    comment, and this engine **parses the comment and discards its content**:
    measured on 26.7.3.19, ``SET_VAR(max_block_size=7)`` leaves
    ``getSetting('max_block_size')`` at its default, and a hint naming a
    setting that does not exist is also accepted. So the hint spelling is
    refused here rather than silently ignored, and ``SETTINGS`` is the answer
    -- at query level and at table level, which is what the storage-option
    clause renders.
    """

    def suggest_olap_settings(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:
        return OLAPAdvice(
            target="settings",
            status="advice",
            summary="Tune with a SETTINGS clause, not a MySQL-style optimizer hint.",
            reasons=(
                "This engine parses an optimizer-hint comment and discards the contents, so a "
                "hint that looks applied is not -- which is worse than a hint that is refused.",
                "SETTINGS takes effect at query level, and a table may carry its own defaults, "
                "which the storage-option clause renders.",
                "The backend already injects the settings it must own (for example "
                "``mutations_sync``), so a caller's settings are additive rather than a "
                "replacement for them.",
            ),
            actions=(
                OLAPAdviceAction(
                    "use-setting",
                    "SETTINGS max_threads = N",
                    "Bound the parallelism a scan may claim when it competes with other work.",
                ),
                OLAPAdviceAction(
                    "use-setting",
                    "SETTINGS max_block_size = N",
                    "Shape the block a scan reads at a time; smaller blocks trade latency for "
                    "memory.",
                ),
                OLAPAdviceAction(
                    "use-setting",
                    "SETTINGS optimize_read_in_order = 1",
                    "Worth trying when the query filters on an ORDER BY prefix.",
                ),
                OLAPAdviceAction(
                    "avoid",
                    "/*+ SET_VAR(...) */",
                    "Parsed and discarded by this engine; refused here rather than ignored.",
                ),
            )
        )