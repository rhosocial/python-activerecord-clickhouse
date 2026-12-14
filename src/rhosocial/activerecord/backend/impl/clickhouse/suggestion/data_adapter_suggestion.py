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
mixin package at import time (that would close an import cycle). The
backend-owned extra table has its own module,
:mod:`.specific_data_adapter_suggestion`; this mixin inherits it so an existing
import still reaches both methods.
"""

import logging

from rhosocial.activerecord.backend.suggestion.definitions.data_adapters import (
    DataAdapterEntry,
    DataAdapterRequest,
    DataAdapterSuggestion,
    data_adapter_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    TypeFallback,
    type_property_reports,
)

from .specific_data_adapter_suggestion import (
    ClickHouseSpecificDataAdapterSuggestionMixin,
)

__all__ = ["ClickHouseDataAdapterSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_DATA_ADAPTER_REQUEST = DataAdapterRequest()


class ClickHouseDataAdapterSuggestionMixin(ClickHouseSpecificDataAdapterSuggestionMixin):
    """ClickHouse's data-adapter suggestion, merged over the portable baseline.

    It also inherits the backend-owned extra table from
    :class:`ClickHouseSpecificDataAdapterSuggestionMixin`, so an existing import of
    this mixin still reaches ``suggest_specific_data_adapters``.
    """

    def suggest_data_adapters(
        self, request: DataAdapterRequest = _DEFAULT_DATA_ADAPTER_REQUEST
    ) -> DataAdapterSuggestion:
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
        entries = {}
        for py_type, pair in suggestions.items():
            if pair is None or pair[0] is None:
                entries[py_type] = DataAdapterEntry.refused(
                    (
                        TypeFallback.SUPPLY_DECLARATION,
                        TypeFallback.NATIVE_PASSTHROUGH,
                    ),
                    "no adapter is registered for this type; declare one with "
                    "UseAdapter or let the driver bind it natively",
                )
            else:
                entries[py_type] = DataAdapterEntry.valued(*pair)
        for py_type, db_type in type_mappings:
            if py_type not in suggestions:
                self.log(
                    logging.DEBUG,
                    f"No adapter found for ({py_type.__name__}, {db_type.__name__}). "
                    "Suggestion will not be provided for this type.",
                )
        reports = type_property_reports(request.requested, request.requested)
        return data_adapter_answer(entries, request, DataAdapterSuggestion, reports)
