# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/load_xml.py
from typing import TYPE_CHECKING, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.impl.clickhouse.expression.statements import (
        ClickHouseLoadXMLStatement,
    )


class ClickHouseLoadXMLLMixin:
    """ClickHouse does not support ``LOAD XML``.

    ``LOAD XML INFILE ... INTO TABLE`` is a MySQL statement. ClickHouse ingests
    data via ``input()`` table function, external dictionaries, or
    ``INSERT INTO ... FROM`` with format parsers (e.g. ``Format XML``).
    All methods fail fast.
    """
    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_load_xml(self) -> bool:
        return False

    def validate_load_xml_gate(self, expr: "ClickHouseLoadXMLStatement") -> bool:
        """One check: LOAD XML is available. Returns True or raises."""
        if not self.supports_load_xml():
            raise UnsupportedFeatureError(
                self.name,
                "LOAD XML",
                suggestion="ClickHouse has no LOAD XML; use a format parser or input() table function.",
            )
        return True

    def format_clickhouse_load_xml_statement(
        self, expr: "ClickHouseLoadXMLStatement"
    ) -> Tuple[str, tuple]:
        self.validate_load_xml_gate(expr)
        raise UnsupportedFeatureError(
            self.name,
            "LOAD XML",
            suggestion="ClickHouse has no LOAD XML; use a format parser or input() table function.",
        )
