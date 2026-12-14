# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/function_suggestion.py
"""ClickHouse's function-catalogue answer.

The catalogue this dialect renders is a *suggestion* -- which spellings exist
here -- so it belongs in the fixed suggestion namespace. The version table
itself is data that also feeds the version gate and stays with the function
mixin that declares it; the gate helper reads it lazily so this module never
imports the mixin package at import time.
"""

from rhosocial.activerecord.backend.suggestion.definitions.functions import (
    FunctionEntry,
    FunctionRequest,
    FunctionSuggestion,
    function_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)

__all__ = ["ClickHouseFunctionSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_FUNCTION_REQUEST = FunctionRequest()


class ClickHouseFunctionSuggestionMixin:
    """ClickHouse's answer to "which function names does this dialect render"."""

    def suggest_functions(
        self, request: FunctionRequest = _DEFAULT_FUNCTION_REQUEST
    ) -> FunctionSuggestion:
        """Return the SQL function catalogue this dialect renders.

        The answer is a suggestion value, not a capability switch: ``functions``
        is the set of supported names. A name the request named but the
        catalogue does not hold gets an entry with a reason (a version window,
        an extension or a different spelling), so "not in the set" is
        explainable instead of silent.
        """
        from rhosocial.activerecord.backend.expression.functions import __all__ as core_functions

        expression_constructors = {
            "xmlagg",
            "xmlattributes",
            "xmlcomment",
            "xmlconcat",
            "xmlelement",
            "xmlexists",
            "xmlforest",
            "xmlparse",
            "xmlpi",
            "xmlquery",
            "xmlroot",
            "xmlserialize",
            "xmltable",
        }
        supported = set()
        for func_name in core_functions:
            if func_name in expression_constructors:
                continue
            if self._is_clickhouse_function_supported(func_name):
                supported.add(func_name)
        entries = {}
        for name in request.functions:
            if name in supported:
                entries[name] = FunctionEntry(
                    SuggestionAnswerStatus.SATISFIED,
                    SuggestionValueState.VALUED,
                )
            else:
                entries[name] = FunctionEntry(
                    SuggestionAnswerStatus.SATISFIED,
                    SuggestionValueState.ABSENT,
                    reason=(
                        "not rendered by ClickHouse at this server version "
                        "(a version window, an extension or a different spelling)"
                    ),
                )
        reports = type_property_reports(request.requested, request.requested)
        return function_answer(supported, entries, request, reports)

    def _is_clickhouse_function_supported(self, func_name: str) -> bool:
        """Check if a ClickHouse-specific function is supported based on version.

        Both bounds are answered through :meth:`version_at_least`, which never
        raises: a capability check is a question, not a formatter, so an
        unadapted dialect reports "not confirmed" rather than failing.
        """
        # The version table is a class attribute of the function mixin and is
        # read through it, so this module imports no mixin name at module level
        # (that would close an import cycle through ``clickhouse.mixins``).
        from ..mixins.function import ClickHouseFunctionMixin

        version_range = ClickHouseFunctionMixin._CLICKHOUSE_FUNCTION_VERSIONS.get(func_name)
        if version_range is None:
            return True

        min_version, max_version = version_range

        if min_version is not None and not self.version_at_least(min_version):
            return False

        if max_version is not None:
            # "at most max_version" is the complement of "at least the first
            # version after it"; version components are integers, so no
            # version falls strictly between the two tuples.
            first_after = (max_version[0], max_version[1], max_version[2] + 1)
            if self.version_at_least(first_after):
                return False

        return True
