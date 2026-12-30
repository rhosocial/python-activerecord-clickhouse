# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/generated_key_suggestion.py
"""ClickHouse's generated-key answer.

ClickHouse has no server-side generated-key clause: there is no identity,
auto-increment, serial or sequence mechanism for a column. Integer primary keys
are snowflake ids produced by the client (or the backend id generator) before
the INSERT, so the mechanism lives in the plain integer storage type rather
than in a DDL clause.

The storage type reported for ``ANY`` is the type ``CREATE TABLE`` will actually
format for the key, not the narrower type the caller declared. A generated key
holds a 64-bit snowflake id (up to ``2**63 - 1``), while ClickHouse truncates an
overflowing integer silently, so the create-table projection widens the key to
``Int64`` (or ``UInt64`` for the unsigned family). An ordinary integer field
does not carry that id, so this answer widens only the key's storage type; an
ordinary field is not this suggestion's subject and keeps its declared width.
Reporting the unwidened ``default_type`` would make the suggestion disagree
with its own DDL.

The widening reads the type by class, never by formatting it: a suggestion is a
value layer and must not call ``to_sql()`` on the declaration it was handed.

This mixin is a plain class on purpose: inheriting the runtime-checkable
``GeneratedKeySuggestionSupport`` Protocol would insert ``Protocol.__init__``
into the dialect's MRO and swallow constructor arguments under strict
validation. Structural presence of ``suggest_generated_key`` is all the
consumer checks.
"""

from typing import TYPE_CHECKING

from ....suggestion import (
    GeneratedKeyAction,
    GeneratedKeyOrigin,
    GeneratedKeyPreference,
    GeneratedKeyProperty,
    GeneratedKeyRequest,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    option_reports,
    suggestion_property_reports,
)

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.types import DataType

__all__ = ["ClickHouseGeneratedKeySuggestionMixin"]


class ClickHouseGeneratedKeySuggestionMixin:
    """ClickHouse's answer for a requested generated-key declaration."""

    def suggest_generated_key(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """Answer that the key is client-supplied, or refuse the preference.

        ``ANY`` reports that the storage type itself carries the client-generated
        id (``EMBED_IN_TYPE``), with no clause. The type is the widened one the
        create-table projection formats, not the narrower declared type. An
        explicit server-side preference is refused with ``CLIENT`` as the only
        alternative -- it is never silently replaced by another mechanism.
        """
        preference = request.preference
        if preference is GeneratedKeyPreference.ANY:
            return GeneratedKeySuggestion.valued(
                GeneratedMechanism.CLIENT,
                GeneratedKeyOrigin.EMULATED,
                action=GeneratedKeyAction.EMBED_IN_TYPE,
                storage_type=self._widen_generated_key_storage_type(request.default_type),
                options=option_reports(request.options, {}, "CLIENT"),
                property_reports=self._generated_key_reports(request, honoured_storage_type=True),
            )
        return GeneratedKeySuggestion.refused(
            alternatives=(GeneratedMechanism.CLIENT,),
            reason=(
                f"ClickHouse has no server-side {preference.value} generated key; "
                "the client or backend assigns a snowflake id before the INSERT, "
                "so declare a plain integer column and supply the value yourself."
            ),
            options=option_reports(request.options, {}, preference.value),
            property_reports=self._generated_key_reports(request, honoured_storage_type=False),
        )

    def _generated_key_reports(self, request: GeneratedKeyRequest, honoured_storage_type: bool):
        """One report per requested property, never inventing an answer."""
        honoured = []
        reasons = {}
        for property_ in request.requested:
            if property_ is GeneratedKeyProperty.OPTIONS:
                honoured.append(property_.value)
            elif property_ is GeneratedKeyProperty.STORAGE_TYPE and honoured_storage_type:
                honoured.append(property_.value)
            elif property_ is GeneratedKeyProperty.PREFERENCE and honoured_storage_type:
                honoured.append(property_.value)
            elif property_ is GeneratedKeyProperty.SEQUENCE:
                reasons[property_.value] = (
                    "ClickHouse has no sequence object; the id is generated client-side"
                )
            elif property_ is GeneratedKeyProperty.PREFERENCE:
                reasons[property_.value] = (
                    "the requested mechanism is not available; the answer names CLIENT"
                )
            else:
                reasons[property_.value] = "the refusal carries no storage type"
        return suggestion_property_reports(
            [property_.value for property_ in request.requested], honoured, reasons
        )

    def _widen_generated_key_storage_type(self, default_type: "DataType") -> "DataType":
        """Return the storage type ``CREATE TABLE`` formats for a generated key.

        The create-table projection widens the narrow integer families to the
        64-bit signed (or unsigned) type that can hold a snowflake id. The
        mapping is read by class -- the same families the projection's formatted
        table names -- because a suggestion must not format ``default_type``.
        A type that is already wide enough is returned untouched.
        """
        from rhosocial.activerecord.backend.expression.types import (
            IntegerType,
            SmallIntType,
            TinyIntType,
        )

        from ..expression.types import (
            ClickHouseInt8Type,
            ClickHouseInt16Type,
            ClickHouseInt32Type,
            ClickHouseInt64Type,
            ClickHouseUInt8Type,
            ClickHouseUInt16Type,
            ClickHouseUInt32Type,
            ClickHouseUInt64Type,
        )

        # Unsigned narrows first: ClickHouseUInt8Type is a TinyIntType, so the
        # signed branch below would otherwise claim it.
        if isinstance(
            default_type, (ClickHouseUInt8Type, ClickHouseUInt16Type, ClickHouseUInt32Type)
        ):
            return ClickHouseUInt64Type(self)
        if isinstance(
            default_type,
            (
                ClickHouseInt8Type,
                ClickHouseInt16Type,
                ClickHouseInt32Type,
                TinyIntType,
                SmallIntType,
                IntegerType,
            ),
        ):
            return ClickHouseInt64Type(self)
        return default_type
