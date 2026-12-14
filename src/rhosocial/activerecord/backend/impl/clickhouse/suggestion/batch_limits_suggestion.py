# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/batch_limits_suggestion.py
"""ClickHouse's static batch dimensions: none are stateable.

ClickHouse has no portable per-statement bound-parameter ceiling. A DB-API
driver interpolates the placeholders client-side, and the server parses the
resulting SQL, so the size of one statement is bounded instead by runtime
settings that belong to the server or the connection's user profile:

* ``max_query_size`` (default 262144 bytes) bounds the query string the SQL
  parser receives. It is configured before the query runs -- it cannot be set
  in the query itself -- and an ``INSERT``'s ``VALUES`` payload is read by a
  separate stream parser, so its contribution depends on how the driver sends
  the statement.
* ``max_ast_elements`` (default 50000) bounds the nodes in a query's syntax
  tree, checked after parsing.
* ``max_expanded_ast_elements`` (default 500000) bounds the same tree after
  aliases and ``*`` are expanded.

All three are session/settings-profile values: an operator, a user profile or
the resource limits of a given deployment can change them, and a value the
server reports now says nothing about a different server. What a statement
contributes to them also depends on how the driver sends it -- the docs note
that an ``INSERT``'s ``VALUES`` payload is read by a separate stream parser,
outside ``max_query_size`` -- so a row count derived here could not be a
portable fact. Turning any of the settings into a row limit would therefore be
a guess presented as a contract, so the answer is ``None`` in every dimension
and the caller keeps its own default.

The absence of a ceiling is not advice to write one row per statement. A part
is this engine's write unit, so a multi-row statement produces fewer and
fuller parts than the same rows issued one at a time, and the backend
generates a batch's ids as one consecutive sequence, so batching costs the
caller nothing in id handling. Row-at-a-time writes multiply round trips and
part count together. That write shape is the caller's to choose; it is not a
row or parameter limit, which is why it is not reported here.
"""

from rhosocial.activerecord.backend.suggestion.definitions.batch_limits import (
    BatchLimitsRequest,
    BatchLimitsSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    suggestion_property_reports,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)

__all__ = ["ClickHouseBatchLimitsSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_BATCH_LIMITS_REQUEST = BatchLimitsRequest()

#: Why no dimension can be reported statically; the words stay on the value.
_NO_STATIC_LIMIT = (
    "ClickHouse bounds statement size with runtime settings "
    "(max_query_size / max_ast_elements), not a static per-statement limit"
)


class ClickHouseBatchLimitsSuggestionMixin:
    """Answer no static batch ceiling: ClickHouse's limits are runtime settings."""

    def suggest_batch_limits(
        self, request: BatchLimitsRequest = _DEFAULT_BATCH_LIMITS_REQUEST
    ) -> BatchLimitsSuggestion:
        """Return an all-``None`` answer; see the module docstring for why."""
        return BatchLimitsSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
            max_rows=None,
            max_parameters=None,
            default_rows=None,
            property_reports=suggestion_property_reports(
                [property_.value for property_ in request.requested],
                [],
                {property_.value: _NO_STATIC_LIMIT for property_ in request.requested},
            ),
        )
