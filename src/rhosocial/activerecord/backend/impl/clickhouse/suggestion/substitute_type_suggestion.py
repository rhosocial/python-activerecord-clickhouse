# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/substitute_type_suggestion.py
"""ClickHouse's substitute-type suggestion answer.

Which core concepts this engine genuinely cannot spell, and what it stores
instead, is a suggestion -- it answers "how", not "whether" -- so it belongs in
the fixed suggestion namespace. The type-mixin inherits it and keeps only its
own formatting responsibilities.
"""

from rhosocial.activerecord.backend.expression.types import (
    TextType,
)
from rhosocial.activerecord.backend.suggestion.definitions.data_types import (
    SubstituteTypeEntry,
    SubstituteTypeRequest,
    SubstituteTypeSuggestion,
    substitute_type_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)

from ..expression.types.types import (
    ClickHouseDateTime64Type,
    ClickHouseDateTimeType,
    ClickHouseInt64Type,
    ClickHouseStringType,
)

__all__ = ["ClickHouseSubstituteTypeSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SUBSTITUTE_TYPE_REQUEST = SubstituteTypeRequest()


class ClickHouseSubstituteTypeSuggestionMixin:
    """Core concepts ClickHouse cannot spell, and what it stores instead."""

    def suggest_substitute_types(
        self, request: SubstituteTypeRequest = _DEFAULT_SUBSTITUTE_TYPE_REQUEST
    ) -> SubstituteTypeSuggestion:
        """Core concepts ClickHouse genuinely cannot spell, and what it stores.

        ClickHouse's data types are enumerated exhaustively in its manual, so a
        concept is only absent from this dialect for a real reason, not because
        the backend has not got round to it. Every substitute below is a
        ``DataType`` subclass whose own ``name`` this dialect formats, so the
        advice in ``format_data_type``'s error message can be acted on.

        ``custom``
            An unrecognised type name is a name this framework has no class
            for. Some are names ClickHouse itself does not know, and the server
            rejects those with ``Unknown data type family``; others are aliases
            the server accepts but this parser deliberately does not claim
            (``VARCHAR(10)`` resolves to ``String``, ``TINYINT`` to ``Int8``).
            Either way there is no pass-through — the name would either fail at
            the server or store a type the caller may not have meant — which is
            why the dialect has no ``format_data_type_custom``: there is no
            "write whatever the caller said" on this backend. The honest answer
            is the byte-string type ClickHouse does have.

        ``interval``
            ClickHouse has no ``INTERVAL`` type. An elapsed time is a number of
            seconds — an ``Int64`` — or, for a typed interval, the difference of
            two ``DateTime64`` values. ``ClickHouseDateTime64Type`` is named for
            the second form, but ``ClickHouseInt64Type`` is the one that covers
            both, since the difference of two epoch counts is an epoch count.

        ``timestamptz``
            ClickHouse has no timezone-*suffixed* type. A timezone-aware instant
            is a ``DateTime64`` that carries the zone in its declaration
            (``DateTime64(3, 'UTC')``), which is why the substitute is the
            class that knows how to format that form rather than a plain
            ``DateTime``. Note the class as it stands carries no timezone
            parameter, so the formatted column will use the server default —
            see the merge-evaluation report.

        ``timetz``
            ClickHouse has no time-only type at all, with or without a zone; the
            closest storage is a ``DateTime``, which is also what this dialect
            formats for core's ``time`` (see :meth:`format_data_type_time`).

        ``xml``
            ClickHouse's manual enumerates its types and XML is not among them.
            A document would be stored as a byte string. ``TextType`` is named
            rather than ``ClickHouseStringType`` because the two format the same
            ``String`` and the core class is the one that says what the value
            means.

        ``binary`` / ``varbinary``
            ClickHouse's byte-string types are ``String`` (variable) and
            ``FixedString(N)`` (fixed). ``FixedString`` is genuinely a
            fixed-length byte string, so ``binary`` has a real counterpart;
            ``varbinary`` does not, and ``String`` is what it would become.

        ``enum``
            ClickHouse has two enums, and neither is core's ``EnumType``: they
            take explicit integers, cannot be NULL and leave most operations
            undefined. See :class:`ClickHouseEnum8Type` for the full list of
            differences. A generic enum's labels and nothing else cannot be
            formatted as either, so the substitute is the plain byte string.

        ``jsonb``
            ClickHouse has a native ``JSON`` type, but it arrived in 24.10 and
            ``JSONB`` — PostgreSQL's binary representation — has no counterpart;
            the dialect formats ``json`` as ``String``, so ``jsonb`` is the same
            storage. Deliberately *not* ``ClickHouseJSONType``: suggesting a
            native type here would promise a feature whose version floor this
            dialect does not check.
        """
        classes = {
            "binary": ClickHouseStringType,
            "varbinary": ClickHouseStringType,
            "custom": ClickHouseStringType,
            "enum": ClickHouseStringType,
            "interval": ClickHouseInt64Type,
            "jsonb": ClickHouseStringType,
            "timetz": ClickHouseDateTimeType,
            "timestamptz": ClickHouseDateTime64Type,
            "xml": TextType,
        }
        mapping = {
            concept: SubstituteTypeEntry.for_concept(concept, substitute)
            for concept, substitute in classes.items()
        }
        reports = type_property_reports(request.requested, request.requested)
        return substitute_type_answer(mapping, request, reports)
