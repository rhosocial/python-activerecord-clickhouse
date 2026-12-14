# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/index_suggestion.py
"""ClickHouse's index-type suggestion: the data-skipping index catalogue.

ClickHouse indexes are data-skipping indexes declared inline
(``INDEX name expr TYPE minmax GRANULARITY n``) or altered by name. The type
names below are the engine's documented skip-index families; access-method
names are engine-open vocabulary, so they stay strings but are normalised,
deduplicated and never empty by the shared value class.

A dialect with no catalogue would not implement the protocol; ClickHouse has
one, so it always answers.
"""

from rhosocial.activerecord.backend.suggestion.definitions.index_type import (
    IndexTypeRequest,
    IndexTypeSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    suggestion_property_reports,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)

__all__ = ["ClickHouseIndexTypeSuggestionMixin", "CLICKHOUSE_INDEX_TYPES"]

#: The data-skipping index families the ALTER TABLE / CREATE TABLE grammar
#: accepts. Names are normalised to upper case by ``IndexTypeSuggestion``.
CLICKHOUSE_INDEX_TYPES = (
    "MINMAX",
    "SET",
    "BLOOM_FILTER",
    "NGRAMBF_V1",
    "TOKENBF_V1",
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_INDEX_TYPE_REQUEST = IndexTypeRequest()


class ClickHouseIndexTypeSuggestionMixin:
    """Answer which skip-index types ClickHouse offers."""

    def suggest_index_types(
        self, request: IndexTypeRequest = _DEFAULT_INDEX_TYPE_REQUEST
    ) -> IndexTypeSuggestion:
        types = CLICKHOUSE_INDEX_TYPES
        preferred = None if request.preferred is None else request.preferred.upper()
        if preferred is not None and preferred in types:
            return IndexTypeSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.VALUED,
                types,
                type=preferred,
                property_reports=suggestion_property_reports(
                    [property_.value for property_ in request.requested],
                    ["types", "using_clause"],
                ),
            )
        if preferred is not None and request.strict:
            return IndexTypeSuggestion(
                SuggestionAnswerStatus.REFUSED,
                SuggestionValueState.ABSENT,
                types,
                alternatives=types,
                reason=f"ClickHouse has no {preferred} index type",
                property_reports=suggestion_property_reports(
                    [property_.value for property_ in request.requested],
                    [],
                    {
                        "types": f"ClickHouse has no {preferred} index type",
                        "using_clause": "no USING clause can be rendered without a type",
                    },
                ),
            )
        reason = ""
        if preferred is not None:
            reason = f"{preferred} is unavailable; the dialect keeps its default"
        return IndexTypeSuggestion(
            SuggestionAnswerStatus.SATISFIED,
            SuggestionValueState.ABSENT,
            types,
            reason=reason,
            property_reports=suggestion_property_reports(
                [property_.value for property_ in request.requested],
                ["types"] if preferred is None else [],
                (
                    {}
                    if preferred is None
                    else {
                        "types": f"ClickHouse has no {preferred} index type",
                        "using_clause": "no USING clause is rendered for the default",
                    }
                ),
            ),
        )
