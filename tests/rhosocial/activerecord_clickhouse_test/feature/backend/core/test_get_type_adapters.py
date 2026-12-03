# tests/rhosocial/activerecord_clickhouse_test/feature/backend/core/test_get_type_adapters.py
"""DB-free tests for the ClickHouse backend's type adapter inventory.

No ClickHouse server is contacted: the inventory is built from the adapter
registry the backend fills in ``__init__``, so a bare, unconnected instance is
enough to exercise it.
"""

from typing import Tuple

import pytest

from rhosocial.activerecord.backend.adapters.network import IPAddress
from rhosocial.activerecord.backend.impl.clickhouse.adapters import (
    ClickHouseArrayAdapter,
    ClickHouseBlobAdapter,
    ClickHouseIPAddressAdapter,
)
from rhosocial.activerecord.backend.impl.clickhouse.backend.backend import (
    ClickHouseBackend,
)
from rhosocial.activerecord.backend.impl.clickhouse.config import (
    ClickHouseConnectionConfig,
)
from rhosocial.activerecord.backend.type_adapter import (
    SQLTypeAdapter,
    TypeAdapterCatalogProtocol,
)


def _class_key(adapter: SQLTypeAdapter) -> Tuple[str, str]:
    """Identify an adapter by class, not by instance."""
    adapter_cls = type(adapter)
    return (adapter_cls.__module__, adapter_cls.__qualname__)


@pytest.fixture
def backend() -> ClickHouseBackend:
    """An unconnected backend; the inventory needs no server."""
    return ClickHouseBackend(
        connection_config=ClickHouseConnectionConfig(host="127.0.0.1", port=8123)
    )


def test_backend_implements_the_catalog_protocol(backend):
    assert isinstance(backend, TypeAdapterCatalogProtocol)


def test_inventory_is_a_non_empty_list_of_adapters(backend):
    adapters = backend.get_type_adapters()

    assert isinstance(adapters, list)
    assert adapters, "ClickHouse registers adapters, so the inventory is not empty"
    assert all(isinstance(adapter, SQLTypeAdapter) for adapter in adapters)


def test_inventory_is_unique_by_adapter_class(backend):
    keys = [_class_key(adapter) for adapter in backend.get_type_adapters()]

    assert len(keys) == len(set(keys)), "an adapter class must appear only once"
    assert keys == sorted(keys), "the inventory is sorted by (module, qualname)"


def test_inventory_order_is_deterministic_and_fresh(backend):
    first = backend.get_type_adapters()
    second = backend.get_type_adapters()

    assert first is not second, "every call must return a new list"
    assert [_class_key(adapter) for adapter in second] == [
        _class_key(adapter) for adapter in first
    ]

    first.append(object())  # must not leak into the backend's state
    assert [_class_key(adapter) for adapter in backend.get_type_adapters()] == [
        _class_key(adapter) for adapter in second
    ]


def test_inventory_includes_the_array_adapter(backend):
    """The array adapter is registered, and also named by the suggestion table."""
    adapters = backend.get_type_adapters()

    assert any(isinstance(adapter, ClickHouseArrayAdapter) for adapter in adapters)


def test_adapter_suggestions_are_available(backend):
    assert callable(backend.suggest_data_adapters)
    suggestions = backend.suggest_data_adapters()
    assert suggestions.table
    assert callable(backend.suggest_specific_data_adapters)
    assert backend.suggest_specific_data_adapters().table == {}


def test_suggestion_maps_ip_address_to_str(backend):
    """IPAddress values are converted to str before reaching clickhouse-connect."""
    suggestions = backend.suggest_data_adapters()

    assert IPAddress in suggestions.table
    adapter, target_type = suggestions.table[IPAddress]
    assert isinstance(adapter, ClickHouseIPAddressAdapter)
    assert target_type is str


def test_suggestion_maps_bytes_to_the_blob_adapter(backend):
    """``bytes`` is named in the table, so the blob adapter owns its round trip.

    The value itself is a native type the portable baseline deliberately leaves
    out, so without this entry the model layer would pass a driver-decoded value
    straight through and never consult :class:`ClickHouseBlobAdapter`.
    """
    suggestions = backend.suggest_data_adapters()

    assert bytes in suggestions.table
    adapter, target_type = suggestions.table[bytes]
    assert isinstance(adapter, ClickHouseBlobAdapter)
    assert target_type is bytes
