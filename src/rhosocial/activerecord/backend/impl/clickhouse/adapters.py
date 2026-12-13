# src/rhosocial/activerecord/backend/impl/clickhouse/adapters.py
import datetime
import json
import uuid
from decimal import Decimal
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple, Type, Union
from datetime import timedelta

from rhosocial.activerecord.backend.adapters import (
    BitString,
    BitStringAdapterBase,
    Geometry,
    GeometryAdapterBase,
    GeometryCollection,
    IPAddress,
    IPAddressAdapterBase,
    LineString,
    MacAddress,
    MacAddressAdapterBase,
    MultiLineString,
    MultiPoint,
    MultiPolygon,
    Multirange,
    Point,
    Polygon,
    Range,
    RangeAdapterBase,
    Vector,
    VectorAdapterBase,
)
from rhosocial.activerecord.backend.type_adapter import SQLTypeAdapter


class ClickHouseBlobAdapter(SQLTypeAdapter):
    """
    Adapts Python bytes to ClickHouse String (used for binary data) and vice-versa.
    """

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {bytes: [bytes]}

    def to_database(self, value: bytes, target_type: Type, options: Optional[Dict[str, Any]] = None) -> Any:
        if value is None:
            return None
        return value

    def from_database(
        self,
        value: Any,
        target_type: Type,
        options: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Optional[bytes]:
        if value is None:
            return None
        if isinstance(value, (bytes, bytearray)):
            return bytes(value)
        if isinstance(value, str):
            # clickhouse-connect decodes a valid UTF-8 String to str; encoding
            # it restores the bytes the column holds. A non-UTF-8 payload is
            # returned by the driver as its hexadecimal text, which cannot be
            # told apart from an ASCII hex-looking payload, so it is encoded
            # like text rather than guessed at here.
            return value.encode("utf-8")
        return value


class ClickHouseArrayAdapter(SQLTypeAdapter):
    """
    Adapts Python list/tuple to a ClickHouse array literal string.

    ClickHouse array literals use single-quoted string elements
    (``['a', 'b']``); the JSON-style double quoting produced by
    ``json.dumps`` is rejected by the server when binding parameters for
    ``Array(T)`` columns. Nested lists are rendered recursively.
    """

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {list: [str], tuple: [str]}

    def _render(self, value: Any) -> str:
        if value is None:
            return "NULL"
        if isinstance(value, (list, tuple)):
            return "[" + ", ".join(self._render(v) for v in value) + "]"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, str):
            escaped = value.replace("\\", "\\\\").replace("'", "\\'")
            return f"'{escaped}'"
        if isinstance(value, uuid.UUID):
            return f"'{value}'"
        if isinstance(value, (datetime.date, datetime.datetime, datetime.time)):
            return f"'{value.isoformat()}'"
        if isinstance(value, Decimal):
            return str(value)
        if isinstance(value, (int, float)):
            return str(value)
        raise TypeError(f"Unsupported array element type: {type(value).__name__}")

    def to_database(
        self,
        value: Union[list, tuple],
        target_type: Type,
        options: Optional[Dict[str, Any]] = None,
    ) -> Any:
        if value is None:
            return None
        return self._render(value)

    def from_database(
        self, value: Any, target_type: Type, options: Optional[Dict[str, Any]] = None, **kwargs
    ) -> Optional[list]:
        """Convert stored array data back to a Python list.

        The clickhouse-connect driver returns real Python lists for
        ``Array(T)`` columns. Values stored in ``String`` columns come back as
        text — either the array literal we wrote (single-quoted elements) or
        JSON — both of which are parsed here.
        """
        if value is None:
            return None
        if isinstance(value, (list, tuple)):
            return list(value)
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("[") and text.endswith("]"):
                import json

                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, list):
                        return parsed
                except ValueError:
                    # Fall back to ClickHouse's single-quoted array literal,
                    # which is *not* valid JSON.
                    inner = text[1:-1].strip()
                    if not inner:
                        return []
                    items = []
                    for part in inner.split(","):
                        part = part.strip()
                        if len(part) >= 2 and part[0] == "'" and part[-1] == "'":
                            part = part[1:-1].replace("\\'", "'").replace("\\\\", "\\")
                        items.append(part)
                    return items
        return value


class ClickHouseJSONAdapter(SQLTypeAdapter):
    """
    Adapts Python dict/list to ClickHouse JSON or String type and vice-versa.

    ClickHouse has a native JSON type (accepts dict) and also supports storing
    JSON as String. This adapter serializes to JSON string for write operations
    (compatible with both JSON and String columns) and deserializes from JSON
    string when reading.

    ``default`` / ``object_hook`` are forwarded to ``json.dumps`` / ``json.loads``
    so callers can plug in a neutral-type codec (see
    ``rhosocial.activerecord.backend.adapters.json_codec``) without changing the
    default behaviour: with both hooks left at ``None`` the output is byte-for-byte
    identical to the unparameterized adapter.
    """

    def __init__(
        self,
        default: Optional[Callable[[Any], Any]] = None,
        object_hook: Optional[Callable[[Dict[str, Any]], Any]] = None,
    ):
        """
        Args:
            default: Called by ``json.dumps`` for objects that are not natively
                JSON serializable. ``None`` keeps the stdlib behaviour (raise
                ``TypeError``).
            object_hook: Called by ``json.loads`` with every decoded JSON object
                (``dict``). ``None`` keeps plain dict decoding. Only consulted when
                the stored value arrives as text; a driver that already returns
                ``dict``/``list`` bypasses it.
        """
        self._json_default = default
        self._json_object_hook = object_hook

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {dict: [str], list: [str]}

    def to_database(self, value: Union[dict, list], target_type: Type, options: Optional[Dict[str, Any]] = None) -> Any:
        if value is None:
            return None
        # ClickHouse JSON/String columns store JSON as a string, so we serialize
        return json.dumps(value, ensure_ascii=False, default=self._json_default)

    def from_database(
        self, value: Any, target_type: Type, options: Optional[Dict[str, Any]] = None, **kwargs
    ) -> Optional[Union[dict, list]]:
        if value is None or value == "":
            return None
        # ClickHouse connector might return str for JSON, or already dict/list for some drivers
        if isinstance(value, (dict, list)):
            return value
        return json.loads(value, object_hook=self._json_object_hook)


class ClickHouseUUIDAdapter(SQLTypeAdapter):
    """
    Adapts Python UUID to ClickHouse CHAR(36) and vice-versa.
    """

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {uuid.UUID: [str]}

    def to_database(self, value: uuid.UUID, target_type: Type, options: Optional[Dict[str, Any]] = None) -> Any:
        if value is None:
            return None
        return str(value)

    def from_database(
        self, value: Any, target_type: Type, options: Optional[Dict[str, Any]] = None, **kwargs
    ) -> Optional[uuid.UUID]:
        if value is None:
            return None
        if isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(value)


class ClickHouseBooleanAdapter(SQLTypeAdapter):
    """
    Adapts Python bool to ClickHouse Bool and vice-versa.

    ClickHouse Bool is natively backed by Python bool. The adapter also accepts
    the integer 0/1 representation (e.g. UInt8 columns) for compatibility.
    """

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {bool: [int]}

    def to_database(self, value: bool, target_type: Type, options: Optional[Dict[str, Any]] = None) -> Any:
        if value is None:
            return None
        # bool -> int conversion is optional but keeps compatibility with UInt8 columns
        return 1 if value else 0

    def from_database(
        self,
        value: Any,
        target_type: Type,
        options: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Optional[bool]:
        if value is None:
            return None
        # ClickHouse Bool is natively bool; 0/1 ints (e.g. from UInt8) are also accepted
        return bool(value)


class ClickHouseDecimalAdapter(SQLTypeAdapter):
    """
    Adapts Python Decimal to ClickHouse DECIMAL/NUMERIC (or float/str) and vice-versa.
    """

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {Decimal: [Decimal, float, str]}

    def to_database(self, value: Decimal, target_type: Type, options: Optional[Dict[str, Any]] = None) -> Any:
        if value is None:
            return None
        if target_type is Decimal:
            return value
        if target_type is float:
            return float(value)
        if target_type is str:
            return str(value)
        raise TypeError(f"Cannot convert {type(value).__name__} to {target_type.__name__}")

    def from_database(
        self, value: Any, target_type: Type, options: Optional[Dict[str, Any]] = None, **kwargs
    ) -> Optional[Decimal]:
        if value is None:
            return None
        if isinstance(value, Decimal):
            return value
        # Converts str, float, int to Decimal
        return Decimal(str(value))


class ClickHouseDateAdapter(SQLTypeAdapter):
    """
    Adapts Python date to ClickHouse DATE string (YYYY-MM-DD) and vice-versa.
    """

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {datetime.date: [datetime.date]}

    def to_database(self, value: datetime.date, target_type: Type, options: Optional[Dict[str, Any]] = None) -> Any:
        if value is None:
            return None
        return value.isoformat()  # "YYYY-MM-DD"

    def from_database(
        self, value: Any, target_type: Type, options: Optional[Dict[str, Any]] = None, **kwargs
    ) -> Optional[datetime.date]:
        if value is None:
            return None
        if isinstance(value, datetime.date):
            return value
        return datetime.date.fromisoformat(str(value))


class ClickHouseTimeAdapter(SQLTypeAdapter):
    """
    Adapts Python time to ClickHouse TIME string (HH:MM:SS) and vice-versa.

    ClickHouse has no time-of-day type: ``TIME`` is rendered as ``DateTime``,
    so a stored value comes back as a ``datetime`` and only the time part is
    meaningful. This adapter accepts the string form for insertion, the
    ``timedelta`` the connector sometimes returns for time columns, and the
    ``datetime`` a ``DateTime`` column returns. Both ``time`` and
    ``timedelta``/``str`` targets are declared so the backend's suggestion
    table selects this adapter instead of the generic one.
    """

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {datetime.time: [datetime.time, datetime.timedelta, str]}

    def to_database(self, value: datetime.time, target_type: Type, options: Optional[Dict[str, Any]] = None) -> Any:
        if value is None:
            return None
        return value.isoformat(timespec="microseconds")  # "HH:MM:SS.ffffff"

    def from_database(
        self, value: Any, target_type: Type, options: Optional[Dict[str, Any]] = None, **kwargs
    ) -> Optional[datetime.time]:
        if value is None:
            return None
        if isinstance(value, datetime.time):
            return value
        if isinstance(value, datetime.datetime):
            # A TIME column is stored as DateTime, so only the time part is the
            # value the caller asked for.
            return value.time()
        if isinstance(value, timedelta):  # Handle timedelta returned by clickhouse-connector-python
            total_seconds = int(value.total_seconds())
            hours, remainder = divmod(total_seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            return datetime.time(hours, minutes, seconds, value.microseconds)
        return datetime.time.fromisoformat(str(value))


class ClickHouseDatetimeAdapter(SQLTypeAdapter):
    """
    Adapts Python datetime to ClickHouse DATETIME/TIMESTAMP string and vice-versa.
    Normalizes to UTC.
    """

    def __init__(self, clickhouse_version: Optional[Tuple[int, int, int]] = None):
        """
        Args:
            clickhouse_version: ClickHouse server version tuple (major, minor, patch).
                           This adapter is not version-dependent — the canonical
                           ``'%Y-%m-%d %H:%M:%S.%f'`` text form it emits is accepted by
                           every maintained line — so ``None`` is recorded as ``None``
                           rather than substituted with an invented version. ClickHouse's
                           numbering has never had an 8.0.
        """
        self._clickhouse_version = clickhouse_version

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {datetime.datetime: [datetime.datetime, str]}

    def to_database(self, value: datetime.datetime, target_type: Type, options: Optional[Dict[str, Any]] = None) -> Any:
        if value is None:
            return None
        # Normalise to naive UTC and emit ClickHouse's canonical text form.
        # Space-separated with fractional seconds: 'T'-separated isoformat()
        # is rejected by the strict parser on 25.8/26.3, while the fractional
        # part is accepted by DateTime64 columns (timestamp fixtures all use
        # DateTime64(6)) and preserved losslessly in String columns.
        if value.tzinfo is not None:
            value = value.astimezone(datetime.timezone.utc).replace(tzinfo=None)
        return value.strftime("%Y-%m-%d %H:%M:%S.%f")

    def from_database(
        self, value: Any, target_type: Type, options: Optional[Dict[str, Any]] = None, **kwargs
    ) -> Optional[datetime.datetime]:
        if value is None:
            return None
        # The driver returns a naive datetime; we assume it's UTC and make it aware.
        # Note: This assumes the ClickHouse session timezone is set to UTC (+00:00).
        # If your ClickHouse server uses a different timezone, you should configure
        # time_zone in the connection config or use TIMESTAMP column type.
        if isinstance(value, datetime.datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=datetime.timezone.utc)
            return value  # It's already aware, respect it.
        if isinstance(value, str):
            dt = datetime.datetime.fromisoformat(str(value))
            if dt.tzinfo is None:
                return dt.replace(tzinfo=datetime.timezone.utc)
            return dt
        # Fallback for unexpected types
        return datetime.datetime.fromisoformat(str(value)).replace(tzinfo=datetime.timezone.utc)


class ClickHouseEnumAdapter(SQLTypeAdapter):
    """
    Adapts Python Enum to ClickHouse Enum8/Enum16 type and vice-versa.

    ClickHouse Enum8/Enum16 stores enum values as strings natively (with an
    internal numeric index). This adapter uses the string representation by
    default for better readability and compatibility.

    Can optionally use ClickHouse's internal 1-based integer index for
    performance (see use_int_storage).
    """

    def __init__(self, use_int_storage: bool = False):
        """
        Initialize ClickHouse Enum adapter.

        Args:
            use_int_storage: If True, writes using ClickHouse's internal 1-based
                           integer index for Enum8/Enum16 values. If False, uses
                           the string representation (default, recommended).
        """
        self._use_int_storage = use_int_storage

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {Enum: [str, int]}

    def to_database(self, value: Enum, target_type: Type, options: Optional[Dict[str, Any]] = None) -> Any:
        """
        Convert Python Enum to database value.

        Supports three scenarios:
        1. Python Enum -> ClickHouse String (default): returns string
        2. Python Enum -> ClickHouse Enum8/Enum16 field: returns string (same as default)
        3. Python Enum -> ClickHouse INT: returns integer (requires use_int_storage or int-based enum)

        Args:
            value: Python Enum instance
            target_type: Target database type (str or int)
            options: Optional settings:
                - 'use_int_storage': Override instance setting for this call
                - 'enum_values': List of allowed values for validation
                - 'clickhouse_enum_type': Set to True if target field is ClickHouse Enum8/Enum16
                  (no behavioral change, but used for documentation/validation)

        Returns:
            str or int representation of the enum

        Raises:
            ValueError: If enum value is not in allowed values
            TypeError: If target_type is not str or int
        """
        if value is None:
            return None

        # Validate against allowed values if provided
        enum_values = options.get("enum_values") if options else None
        if enum_values and value.value not in enum_values:
            raise ValueError(f"Invalid enum value '{value.value}'. Allowed values: {enum_values}")

        # Note: clickhouse_enum_type option doesn't change behavior
        # because ClickHouse Enum8/Enum16 accepts and returns strings by default
        # This option is just for documentation/validation purposes

        # Determine which representation to use
        use_int = options.get("use_int_storage", self._use_int_storage) if options else self._use_int_storage

        if target_type is str:
            # Default: use string representation (enum member value)
            # Works for both String and ClickHouse Enum8/Enum16 fields
            return str(value.value)

        if target_type is int:
            if use_int:
                # Use ClickHouse's internal 1-based index for Enum8/Enum16
                # Get the enum class members in definition order
                enum_members = list(type(value))
                return enum_members.index(value) + 1
            else:
                # Use the enum's value if it's already an int
                if isinstance(value.value, int):
                    return value.value
                raise TypeError(
                    "Cannot convert string-based enum to int. "
                    "Set 'use_int_storage=True' to use ClickHouse internal index, "
                    "or ensure enum values are integers."
                )

        raise TypeError(f"Cannot convert {type(value).__name__} to {target_type.__name__}")

    def from_database(
        self,
        value: Any,
        target_type: Type[Enum],
        options: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Optional[Enum]:
        """
        Convert database value to Python Enum.

        Args:
            value: Database value (str or int)
            target_type: Target Python Enum class
            options: Optional settings (currently unused)

        Returns:
            Python Enum instance

        Raises:
            ValueError: If value is invalid for the enum
            TypeError: If value type is not str or int
        """
        if value is None:
            return None

        if isinstance(value, str):
            # Lookup by value (for string enums)
            # First try to match the value directly
            for member in target_type:
                if str(member.value) == value:
                    return member
            # If not found, try name lookup as fallback
            try:
                return target_type[value]
            except KeyError:
                raise ValueError(
                    f"Invalid enum value '{value}'. Valid values: {[m.value for m in target_type]}"
                ) from None

        if isinstance(value, int):
            # Try to interpret as ClickHouse Enum8/Enum16 internal index (1-based)
            enum_members = list(target_type)
            if 1 <= value <= len(enum_members):
                return enum_members[value - 1]

            # If out of range, try direct value lookup
            # (in case enum values themselves are integers)
            try:
                return target_type(value)
            except ValueError:
                raise ValueError(
                    f"Invalid enum index {value}. Valid range: 1-{len(enum_members)} or matching enum values"
                ) from None

        raise TypeError(f"Cannot convert {type(value).__name__} to {target_type.__name__}")


class ClickHouseSetAdapter(SQLTypeAdapter):
    """
    ClickHouse does not have a SET type; this adapter is retained only for
    compatibility and always fails.
    """

    @property
    def supported_types(self) -> Dict[Type, List[Any]]:
        return {set: [str], frozenset: [str]}

    def to_database(
        self, value: Union[set, frozenset], target_type: Type, options: Optional[Dict[str, Any]] = None
    ) -> Any:
        raise NotImplementedError(
            "ClickHouse does not have a SET type; ClickHouseSetAdapter is retained only for compatibility "
            "and always fails. Use Array/Tuple columns instead."
        )

    def from_database(
        self,
        value: Any,
        target_type: Type,
        options: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Optional[Union[set, frozenset]]:
        raise NotImplementedError(
            "ClickHouse does not have a SET type; ClickHouseSetAdapter is retained only for compatibility "
            "and always fails. Use Array/Tuple columns instead."
        )


# --- Neutral-type adapters -------------------------------------------------
#
# ``rhosocial.activerecord.backend.adapters`` defines driver-independent types;
# ClickHouse has no native column for most of them, so each concrete adapter
# pins one wire form. The table is the authoritative statement of what the
# written/read value is:
#
#   neutral type   column          wire value
#   Geometry       String          WKT text (``POINT (1.0 2.0)``)
#   Vector         String / Array(Float32)
#                                   JSON array text for ``String`` carriers,
#                                   Python ``list`` for native array columns
#   BitString      String          ``"0"``/``"1"`` text; bit length preserved
#   Range          String          JSON text from ``Range.to_json_value``
#   Multirange     String          JSON text: array of Range objects
#   MacAddress     String          canonical lowercase colon-separated text
#
# ClickHouse's own ``Point`` / ``Ring`` / ``Polygon`` / ``MultiPolygon``
# columns are Tuple/Array aliases, not OGC geometry types; storing WKT text
# keeps one portable representation for every neutral shape.
_GEOMETRY_TYPES = (
    Geometry,
    Point,
    LineString,
    Polygon,
    MultiPoint,
    MultiLineString,
    MultiPolygon,
    GeometryCollection,
)


class ClickHouseGeometryAdapter(GeometryAdapterBase):
    """Encodes neutral geometries as WKT text in a ClickHouse ``String``.

    ClickHouse has no OGC geometry column type, so WKT is stored verbatim.
    Decoding accepts text (and UTF-8 bytes from a ``FixedString``).
    """

    def __init__(self):
        super().__init__()
        for geometry_type in _GEOMETRY_TYPES:
            self.register_type(geometry_type, str)

    def _encode(self, geometry: Geometry, target_type: Type, options: Dict[str, Any]) -> str:
        return geometry.to_wkt()

    def _decode(self, value: Any, options: Dict[str, Any]) -> Geometry:
        if isinstance(value, (bytes, bytearray)):
            value = bytes(value).decode("utf-8")
        return Geometry.from_wkt(self._require_text(value))


class ClickHouseVectorAdapter(VectorAdapterBase):
    """Encodes neutral vectors for the two wire forms ClickHouse can take.

    * ``str`` -- the canonical JSON array text (``[1.0, 2.0, 3.0]``) for
      ``String`` carriers. This is the shared neutral contract's carrier: the
      generic text column holds the vector as JSON, exactly like SQLite.
    * ``list`` -- a Python ``list`` of widened floats for a native
      ``Array(Float32)`` column.  clickhouse-connect binds a list natively as
      an array literal, so the value crosses the wire as an array, not as text
      that would need quoting.

    Reading accepts both: the driver returns a real ``list`` for ``Array(T)``
    columns and text for ``String`` columns. Component values are widened to
    ``float`` because a native vector column is ``Float32``.
    """

    def __init__(self):
        super().__init__()
        self.register_type(Vector, str)
        self.register_type(Vector, list)

    def _encode(self, vector: Vector, target_type: Type, options: Dict[str, Any]) -> Any:
        values = [float(item) for item in vector.values]
        if target_type is str:
            return json.dumps(vector.to_json_value(), allow_nan=False)
        return values

    def _decode(self, value: Any, options: Dict[str, Any]) -> Vector:
        if isinstance(value, (list, tuple)):
            return Vector.from_json_value(list(value))
        text = self._require_text(value)
        return Vector.from_json_value(json.loads(text))


class ClickHouseBitStringAdapter(BitStringAdapterBase):
    """Encodes neutral bit strings as ``"0"``/``"1"`` text in a ``String``.

    The text carries the exact bit length, so leading zeros and non-byte-
    aligned lengths survive. Decoding also accepts raw bytes from a
    ``FixedString`` column; a byte string only carries whole bytes, so its
    ``bit_length`` is ``8 * len(data)``.
    """

    def __init__(self):
        super().__init__()
        self.register_type(BitString, str)

    def _encode(self, bits: BitString, target_type: Type, options: Dict[str, Any]) -> str:
        return bits.to_bits()

    def _decode(self, value: Any, options: Dict[str, Any]) -> BitString:
        if isinstance(value, (bytes, bytearray)):
            return BitString.from_bytes(bytes(value))
        return BitString.from_bits(self._require_text(value))


class ClickHouseRangeAdapter(RangeAdapterBase):
    """Encodes neutral ranges as JSON text in a ClickHouse ``String``.

    ClickHouse has no range column type, so ``Range`` and ``Multirange`` are
    stored as the lossless JSON produced by ``to_json_value`` (including the
    ``element_type`` label and bound inclusivity). The declared column type is
    therefore ``String``; range semantics are re-established on read.
    """

    def __init__(self):
        super().__init__()
        self.register_type(Range, str)
        self.register_type(Multirange, str)

    def _encode(
        self, value: Union[Range, Multirange], target_type: Type, options: Dict[str, Any]
    ) -> str:
        if isinstance(value, Multirange) and target_type is Range:
            raise ValueError("a Multirange cannot be written to a single-range target")
        if isinstance(value, Range) and target_type is Multirange:
            raise ValueError("a Range cannot be written to a multirange target")
        return json.dumps(value.to_json_value(), ensure_ascii=False)

    def _decode(
        self, value: Any, target_type: Type, options: Dict[str, Any]
    ) -> Union[Range, Multirange]:
        payload = json.loads(self._require_text(value))
        if isinstance(payload, list):
            if target_type is Range:
                raise ValueError("expected one JSON range object, got a JSON array")
            return Multirange.from_json_value(payload)
        if not isinstance(payload, dict):
            raise ValueError(
                "range JSON text must decode to an object or an array, "
                f"got {type(payload).__name__}"
            )
        if target_type is Multirange:
            raise ValueError("expected a JSON array of ranges, got one JSON object")
        return Range.from_json_value(payload)


class ClickHouseMacAddressAdapter(MacAddressAdapterBase):
    """Encodes neutral MAC addresses as canonical text in a ``String``.

    The wire value is the lowercase colon-separated form (``08:00:2b:01:02:03``),
    which is exactly what ``str(MacAddress)`` produces. Decoding also accepts
    raw octets from a ``FixedString(6)`` / ``FixedString(8)`` column.
    """

    def __init__(self):
        super().__init__()
        self.register_type(MacAddress, str)

    def _encode(self, mac: MacAddress, target_type: Type, options: Dict[str, Any]) -> str:
        return str(mac)

    def _decode(self, value: Any, options: Dict[str, Any]) -> MacAddress:
        if isinstance(value, (bytes, bytearray)):
            return MacAddress.parse(bytes(value))
        return MacAddress.parse(self._require_text(value))


class ClickHouseIPAddressAdapter(IPAddressAdapterBase):
    """Encode neutral IP addresses as canonical text in a ``String``.

    ClickHouse has native ``IPv4``/``IPv6`` types but they are split by version;
    a single field can hold either, so canonical text is the common carrier.
    """

    def __init__(self):
        super().__init__()
        self.register_type(IPAddress, str)

    def _encode(self, ip_addr: IPAddress, target_type: Type, options: Dict[str, Any]) -> str:
        return str(ip_addr)

    def _decode(self, value: Any, options: Dict[str, Any]) -> IPAddress:
        return IPAddress.parse(self._require_text(value))

