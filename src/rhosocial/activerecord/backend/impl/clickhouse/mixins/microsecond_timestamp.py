# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/microsecond_timestamp.py
"""ClickHouse microsecond-timestamp support and its gate.

``DateTime64`` stores fractions down to 1/10^9 s (``DateTime64(9)``), so the
generic answer is kept. The core protocol gained a gate validator with the
capability-surface migration; ClickHouse composes the mixin here because its
dialect inherits the switch from the base class rather than from
``TimestampMixin``.
"""

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError


class ClickHouseMicrosecondTimestampMixin:
    """ClickHouse preserves microseconds in ``DateTime64`` values."""

    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_microsecond_timestamp(self) -> bool:
        """Whether TIMESTAMP values preserve microsecond precision."""
        return True

    def validate_microsecond_timestamp_gate(self, expr: object) -> bool:
        """One check: microsecond precision is preserved. Returns True or raises."""
        if not self.supports_microsecond_timestamp():
            raise UnsupportedFeatureError(self.name, "microsecond timestamp")
        return True
