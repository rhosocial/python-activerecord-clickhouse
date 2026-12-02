# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/optimizer_hint.py
from typing import TYPE_CHECKING, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts import (
        ClickHouseOptimizerHintExpression,
    )


class ClickHouseOptimizerHintMixin:
    """ClickHouse does not support MySQL-style optimizer hints.

    ClickHouse does not implement ``/*+ SET_VAR(...) */`` optimizer hints.
    Query tuning is done via ``SETTINGS`` clauses on each statement instead.
    All methods fail fast.
    """
    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_optimizer_hint(self) -> bool:
        return False

    def supports_hypergraph_optimizer(self) -> bool:
        return False

    def format_optimizer_hint_expression(
        self, expr: "ClickHouseOptimizerHintExpression"
    ) -> Tuple[str, tuple]:
        raise UnsupportedFeatureError(
            self.name,
            "optimizer hints",
            suggestion="ClickHouse does not support /*+ SET_VAR */ hints; use SETTINGS.",
        )
