# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/generated_key_suggestion.py
"""ClickHouse's generated-key answer.

ClickHouse has no server-side generated-key clause: there is no identity,
auto-increment, serial or sequence mechanism for a column. Integer primary keys
are snowflake ids produced by the client (or the backend id generator) before
the INSERT, so the mechanism lives in the plain integer storage type rather
than in a DDL clause.

The storage type reported for ``ANY`` is the type ``CREATE TABLE`` will actually
render for the key, not the narrower type the caller declared. A generated key
holds a 64-bit snowflake id (up to ``2**63 - 1``), while ClickHouse truncates an
overflowing integer silently, so the create-table projection widens the key to
``Int64`` (or ``UInt64`` for the unsigned family). An ordinary integer field
does not carry that id, so this answer widens only the key's storage type; an
ordinary field is not this suggestion's subject and keeps its declared width.
Reporting the unwidened ``default_type`` would make the suggestion disagree
with its own DDL.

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
    GeneratedKeyRequest,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    option_reports,
)

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.types import DataType

__all__ = ["ClickHouseGeneratedKeySuggestionMixin"]


class ClickHouseGeneratedKeySuggestionMixin:
    """ClickHouse's answer for a requested generated-key declaration."""

    def suggest_generated_key(
        self, request: GeneratedKeyRequest
    ) -> GeneratedKeySuggestion:
        """Answer that the key is client-supplied, or refuse the preference.

        ``ANY`` returns the same decision as :meth:`suggest_generated_value`:
        the storage type itself carries the client-generated id
        (``EMBED_IN_TYPE``), with no clause. The type is the widened one the
        create-table projection renders, not the narrower declared type. An
        explicit server-side preference is refused with ``CLIENT`` as the only
        alternative -- it is never silently replaced by another mechanism.
        """
        preference = request.preference
        if preference is GeneratedKeyPreference.ANY:
            return GeneratedKeySuggestion(
                mechanism=GeneratedMechanism.CLIENT,
                origin=GeneratedKeyOrigin.EMULATED,
                action=GeneratedKeyAction.EMBED_IN_TYPE,
                storage_type=self._widen_generated_key_storage_type(request.default_type),
                options=option_reports(request.options, {}, "CLIENT"),
            )
        return GeneratedKeySuggestion(
            mechanism=GeneratedMechanism.NONE,
            origin=GeneratedKeyOrigin.ABSENT,
            action=GeneratedKeyAction.UNSUPPORTED,
            options=option_reports(request.options, {}, preference.value),
            alternatives=(GeneratedMechanism.CLIENT,),
            reason=(
                f"ClickHouse has no server-side {preference.value} generated key; "
                "the client or backend assigns a snowflake id before the INSERT, "
                "so declare a plain integer column and supply the value yourself."
            ),
        )

    def _widen_generated_key_storage_type(self, default_type: "DataType") -> "DataType":
        """Return the storage type ``CREATE TABLE`` renders for a generated key.

        The create-table projection takes the same narrow-type table as
        :class:`ClickHouseTableMixin`, so the suggestion and the DDL cannot
        drift apart. A type that is already wide enough is returned untouched.
        """
        from ..expression.types import ClickHouseInt64Type, ClickHouseUInt64Type
        from ..mixins.ddl_table import ClickHouseTableMixin

        type_sql = default_type.to_sql()[0]
        widened = ClickHouseTableMixin._NARROW_KEY_TYPES.get(type_sql)
        if widened == "Int64":
            return ClickHouseInt64Type(self)
        if widened == "UInt64":
            return ClickHouseUInt64Type(self)
        return default_type
