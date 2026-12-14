# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/general_suggestions.py
"""ClickHouse's general suggestion answers: CREATE TABLE layout and concatenation."""

from rhosocial.activerecord.backend.suggestion.definitions.create_table_layout import (
    CreateTableLayoutProperty,
    CreateTableLayoutRequest,
    CreateTableLayoutStrategy,
    CreateTableLayoutSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    suggestion_property_reports,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.definitions.string_concatenation import (
    StringConcatenationRequest,
    StringConcatenationSuggestion,
    concatenation_answer,
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_CREATE_TABLE_LAYOUT_REQUEST = CreateTableLayoutRequest()
_DEFAULT_STRING_CONCATENATION_REQUEST = StringConcatenationRequest()


class ClickHouseCreateTableLayoutSuggestionMixin:
    """ClickHouse inlines indexes and the table comment in one CREATE TABLE."""

    def suggest_create_table_layout(
        self, request: CreateTableLayoutRequest = _DEFAULT_CREATE_TABLE_LAYOUT_REQUEST
    ) -> CreateTableLayoutSuggestion:
        # The composed dialect supplies both capability probes through its
        # table mixin. Read them instead of hard-coding the answer so the layout
        # stays honest if either switch ever changes.
        inline_index = bool(self.supports_inline_index())  # type: ignore[attr-defined]
        inline_comment = bool(self.supports_table_comment())  # type: ignore[attr-defined]
        strategy = (
            CreateTableLayoutStrategy.SINGLE
            if inline_index and inline_comment
            else CreateTableLayoutStrategy.SPLIT
        )
        honoured = []
        reasons = {}
        if inline_index:
            honoured.append(CreateTableLayoutProperty.INLINE_INDEX.value)
        else:
            reasons[CreateTableLayoutProperty.INLINE_INDEX.value] = (
                "ClickHouse cannot inline indexes into CREATE TABLE"
            )
        if inline_comment:
            honoured.append(CreateTableLayoutProperty.INLINE_COMMENT.value)
        else:
            reasons[CreateTableLayoutProperty.INLINE_COMMENT.value] = (
                "ClickHouse cannot inline comments into CREATE TABLE"
            )
        return CreateTableLayoutSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            strategy=strategy,
            inline_index=inline_index,
            inline_comment=inline_comment,
            property_reports=suggestion_property_reports(
                [property_.value for property_ in request.requested],
                honoured,
                reasons,
            ),
        )


class ClickHouseStringConcatenationSuggestionMixin:
    """ClickHouse spells string concatenation with the ``concat`` function."""

    #: The engine's concatenation function; ``None`` would mean the ``||``
    #: operator instead.
    STRING_CONCATENATION = "concat"

    def suggest_string_concatenation(
        self,
        request: StringConcatenationRequest = _DEFAULT_STRING_CONCATENATION_REQUEST,
    ) -> StringConcatenationSuggestion:
        return concatenation_answer(self.STRING_CONCATENATION, request, type(self).__name__)


__all__ = [
    "ClickHouseCreateTableLayoutSuggestionMixin",
    "ClickHouseStringConcatenationSuggestionMixin",
]
