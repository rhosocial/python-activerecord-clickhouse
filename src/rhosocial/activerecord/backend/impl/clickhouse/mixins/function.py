# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/function.py
from typing import TYPE_CHECKING, List, Optional, Tuple

from rhosocial.activerecord.backend.impl.clickhouse.expression.functions import (
    ClickHouseEngineFunctionExpression,
)

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.bases import BaseExpression

from ..suggestion.function_suggestion import ClickHouseFunctionSuggestionMixin


class ClickHouseFunctionMixin(ClickHouseFunctionSuggestionMixin):
    """ClickHouse function version support."""
    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def _engine_function(
        self, name: str, *operands, alias: Optional[str] = None
    ) -> "BaseExpression":
        """``name(operands...)`` with the name spelled the way ClickHouse spells it.

        The shared :meth:`~...dialect.mixins.function.format_function_call`
        upper-cases every function name it formats, and on this engine that is
        right for exactly the SQL-standard spellings -- ``SUM``, ``COUNT``,
        ``MIN``, ``MAX``, which the aggregate factory registers
        ``Case::Insensitive`` so any casing resolves. It is wrong for every
        camelCase name: ``groupUniqArray``, ``toTypeName`` and ``currentUser``
        are registered ``Case::Sensitive`` (the default), and the combinator
        suffixes (``OrNull``, ``If``, ``State`` ...) are matched against the
        tail of the name *as written*. So ``GROUPUNIQARRAY`` and
        ``CURRENTUSER`` land in neither the exact map nor the lowercased one,
        and the server answers ``Function with name `X` does not exist`` --
        which is how ``MINORNULL`` failed all five data-profile CI jobs.

        A name the formatter cannot case correctly is therefore carried by a
        dedicated expression node rather than by the generic function call, so
        no companion code path re-applies the case rule to it. The *operands*
        still format through their own nodes -- a column is quoted and
        catalog-qualified by the dialect's identifier formatter, and a literal
        binds where ``Parameter`` says it binds -- so the call is assembled from
        typed parts, never from caller-vouched SQL text.

        Args:
            name: The function name, in the engine's own spelling.
            *operands: Expression nodes for the arguments.
            alias: Optional result alias.

        Returns:
            A typed node formatting ``name(operand_sql, ...)``, carrying the
            parameters the operands collected, in argument order.
        """
        return ClickHouseEngineFunctionExpression(self, name, *operands, alias=alias)

    def format_clickhouse_engine_function_expression(
        self, expr: "ClickHouseEngineFunctionExpression"
    ) -> Tuple[str, tuple]:
        """Format a case-preserving engine call from its typed operand nodes."""
        parts: List[str] = []
        collected: List = []
        for operand in expr.operands:
            part_sql, part_params = operand.to_sql()
            parts.append(part_sql)
            collected.extend(part_params)
        sql = f"{expr.name}({', '.join(parts)})"
        if expr.alias:
            sql = f"{sql} AS {self.format_identifier(expr.alias)}"
        return sql, tuple(collected)

    # ClickHouse function version support: function_name -> (min_version, max_version)
    _CLICKHOUSE_FUNCTION_VERSIONS = {
        "round_": (None, None),
        "pow": (None, None),
        "power": (None, None),
        "sqrt": (None, None),
        "mod": (None, None),
        "ceil": (None, None),
        "floor": (None, None),
        "trunc": (None, None),
        "max_": (None, None),
        "min_": (None, None),
        "avg": (None, None),
    }

    def format_char_length_function(self, expr: "BaseExpression") -> Tuple[str, tuple]:
        """Format ``lengthUTF8(operand)`` -- the character count.

        ClickHouse's ``LENGTH`` answers in **bytes**, so the core's default
        spelling answers a different question than the node asks. Measured
        on the scenario server ``tests/config/clickhouse_scenarios.yaml``
        names ``clickhouse_http`` (ClickHouse 26.7.3.19, HTTP on
        ``127.0.0.1:18682``)::

            SELECT length('héllo')      -- 6: five characters, six UTF-8 bytes
            SELECT lengthUTF8('héllo')  -- 5: the character count
            SELECT CHAR_LENGTH('héllo') -- 5: accepted as an alias on this
                                        --   version; lengthUTF8 is the
                                        --   spelling whose availability
                                        --   spans every version this
                                        --   backend declares

        ``expr.unit`` is deliberately not read, the same choice the core's
        default makes: it records which length semantics the caller asked
        for, and this entry point writes the one spelling that carries the
        character answer.
        """
        operand_sql, operand_params = expr.operand.to_sql()
        sql = f"lengthUTF8({operand_sql})"
        if expr.alias:
            sql = f"{sql} AS {self.format_identifier(expr.alias)}"
        return sql, tuple(operand_params)
