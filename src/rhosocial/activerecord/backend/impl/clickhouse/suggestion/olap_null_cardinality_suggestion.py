# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/olap_null_cardinality_suggestion.py
"""Nullable and low-cardinality modelling advice."""
from typing import Protocol, runtime_checkable

from .olap_common import OLAPAdvice, OLAPAdviceAction, OLAPAdviceRequest

__all__ = [
    "ClickHouseOLAPNullCardinalitySuggestionMixin",
    "ClickHouseOLAPNullCardinalitySuggestionSupport",
]


@runtime_checkable
class ClickHouseOLAPNullCardinalitySuggestionSupport(Protocol):
    """The dialect answers "which columns should be Nullable, which LowCardinality"."""

    def suggest_olap_null_cardinality(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:  # pragma: no cover - protocol
        ...


class ClickHouseOLAPNullCardinalitySuggestionMixin:
    """Say ``Nullable`` when the field is optional, and nothing more.

    The failure this prevents is silent: a plain ClickHouse type coerces
    ``NULL`` to a default, so a ``None`` written into a non-``Nullable``
    ``String`` column stores ``''`` and reads back as an empty value rather
    than as "not provided". That is engine behaviour, not a bug, and it is why
    the renderer turns a portable optional column into ``Nullable(T)``.

    ``LowCardinality`` is offered for the enum-shaped case, with its two
    costs named: it pays off while the distinct set is small, and it is not a
    substitute for ``Nullable``.
    """

    def suggest_olap_null_cardinality(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:
        columns = tuple(request.columns or ())
        if not columns:
            return OLAPAdvice(
                target="null_cardinality",
                status="unsupported",
                summary="No column names given, so there is nothing to advise about.",
                reasons=("The advice reads the request, never the server.",),
            )
        return OLAPAdvice(
            target="null_cardinality",
            status="advice",
            summary="Declare an optional field Nullable, and a low-cardinality enum-shaped "
                    "column LowCardinality.",
            reasons=(
                "A plain ClickHouse type coerces NULL to its default: a None stored in a "
                "non-Nullable String column reads back as '' and in a numeric column as 0 -- "
                "there is then no way to tell 'empty' from 'not provided'.",
                "The sorting-key columns are deliberately excluded from Nullable: Nullable "
                "slows the merges that keep the key ordered, and a key column should be a "
                "stable, present value.",
                "The Array/Map/Tuple families are excluded too: their element handling is not "
                "improved by Nullable and the renderer does not ask for it.",
            ),
            actions=(
                OLAPAdviceAction(
                    "use-type",
                    "Nullable(T)",
                    "For any field the model declares Optional. Equality with NULL is not "
                    "ordinary equality, so filter with IS NULL / IS NOT NULL.",
                ),
                OLAPAdviceAction(
                    "use-type",
                    "LowCardinality(String)",
                    "For status codes and other enum-shaped columns whose distinct set stays "
                    "small: it dictionary-encodes them.",
                ),
                OLAPAdviceAction(
                    "avoid",
                    "LowCardinality on a high-cardinality column",
                    "Past roughly a hundred thousand distinct values the dictionary costs more "
                    "than it saves.",
                ),
                OLAPAdviceAction(
                    "avoid",
                    "Nullable on a sorting-key column",
                    "A key column should be present and stable; Nullable slows the merge.",
                ),
            )
        )