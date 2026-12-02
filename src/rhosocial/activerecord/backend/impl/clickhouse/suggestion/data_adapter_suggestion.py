# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/data_adapter_suggestion.py
"""ClickHouse's data-adapter suggestion answer.

Core supplies no default table: it starts from ``PORTABLE_TYPE_MAPPINGS``
resolved against this backend's adapter registry, and ClickHouse merges its own
pairs on top, including the neutral families it carries as ``String`` text (or
as a ``list`` for native array columns). clickhouse-connect natively supports
list/dict (Array/Map/Tuple), bool, datetime, date, time, UUID and Decimal
parameters, so only the types that need Python-level conversion are named here.

The answer lives in the fixed suggestion namespace; the backend mixin inherits
it, and every import is kept local so this module never pulls the backend or
mixin package at import time (that would close an import cycle).
"""
import logging

from rhosocial.activerecord.backend.suggestion.definitions import (
    DataAdapterSuggestion,
    ExtraDataAdapterSuggestion,
)

__all__ = ["ClickHouseDataAdapterSuggestionMixin"]


class ClickHouseDataAdapterSuggestionMixin:
    """ClickHouse's data-adapter suggestion, merged over the portable baseline."""

    def suggest_data_adapters(self) -> DataAdapterSuggestion:
        """Provides type adapter suggestions for ClickHouse.

        Core supplies no default table: it starts from ``PORTABLE_TYPE_MAPPINGS``
        resolved against this backend's adapter registry, and ClickHouse merges
        its own pairs on top, including the neutral families it carries as
        ``String`` text (or as a ``list`` for native array columns).
        clickhouse-connect natively supports list/dict (Array/Map/Tuple), bool,
        datetime, date, time, UUID and Decimal parameters, so only the types that
        need Python-level conversion are named here.
        """
        from datetime import date, datetime, time
        from decimal import Decimal
        from enum import Enum
        from uuid import UUID

        from rhosocial.activerecord.backend.adapters.bitstring import BitString
        from rhosocial.activerecord.backend.adapters.geometry import Geometry
        from rhosocial.activerecord.backend.adapters.network import IPAddress, MacAddress
        from rhosocial.activerecord.backend.adapters.portable import PORTABLE_TYPE_MAPPINGS
        from rhosocial.activerecord.backend.adapters.range import Multirange, Range
        from rhosocial.activerecord.backend.adapters.vector import Vector
        from rhosocial.activerecord.backend.base.type_adaption import (
            merge_adapter_suggestions,
        )

        base = merge_adapter_suggestions({}, PORTABLE_TYPE_MAPPINGS, self.adapter_registry)

        type_mappings = [
            (bool, bool),
            (datetime, datetime),
            (date, date),
            (time, time),
            (Decimal, Decimal),
            (UUID, str),
            (Enum, str),
            # dict -> JSON string; list/tuple -> ClickHouse array literal.
            (dict, str),
            (list, str),
            (tuple, str),
            # Neutral families: ClickHouse has no OGC geometry, range, MAC or
            # IP column, so those are carried as text; a vector is carried as
            # JSON text on a String column and as a list on Array(Float32).
            (Geometry, str),
            (Vector, str),
            (BitString, str),
            (Range, str),
            (Multirange, str),
            (MacAddress, str),
            (IPAddress, str),
        ]

        suggestions = merge_adapter_suggestions(base, type_mappings, self.adapter_registry)
        for py_type, db_type in type_mappings:
            if py_type not in suggestions:
                self.log(
                    logging.DEBUG,
                    f"No adapter found for ({py_type.__name__}, {db_type.__name__}). "
                    "Suggestion will not be provided for this type.",
                )
        return DataAdapterSuggestion(table=suggestions)

    def suggest_extra_data_adapters(self) -> ExtraDataAdapterSuggestion:
        """No backend-owned adapter types beyond the framework's value classes."""
        return ExtraDataAdapterSuggestion(table={})