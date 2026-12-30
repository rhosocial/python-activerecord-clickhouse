# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/join.py
"""ClickHouse join support: the two spellings its grammar demands."""
from typing import List, Tuple

from rhosocial.activerecord.backend.expression.query_parts import JoinClause
from rhosocial.activerecord.backend.expression.sources.subquery import Subquery

__all__ = ["ClickHouseJoinMixin"]


class ClickHouseJoinMixin:
    """ClickHouse join support."""
    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_right_join(self) -> bool:
        """RIGHT JOIN is supported."""
        return True

    def supports_full_join(self) -> bool:
        """FULL JOIN is supported."""
        return True

    def supports_natural_join(self) -> bool:
        """NATURAL JOIN is not supported in ClickHouse."""
        return False

    def supports_wildcard(self) -> bool:
        """Wildcard (*) is supported."""
        return True

    def validate_join_type_supported(self, join_type) -> bool:
        """One check: this dialect answers for *join_type*. Returns True or raises.

        The shared formatter asks the probe that sits on the join member before
        writing the phrase. This mixin walks a chain itself (to flatten it), so
        the same question has to be asked here -- otherwise a chain could format
        a join form the group's own probes refuse, which is a capability bypass.

        Args:
            join_type: The member on the join clause.

        Returns:
            True, or raises :class:`UnsupportedFeatureError`.
        """
        from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
        from rhosocial.activerecord.backend.expression.query_parts.query_parts import JoinType

        probe = {
            JoinType.INNER: self.supports_inner_join,
            JoinType.JOIN: self.supports_inner_join,
            JoinType.LEFT: self.supports_left_join,
            JoinType.LEFT_OUTER: self.supports_left_join,
            JoinType.RIGHT: self.supports_right_join,
            JoinType.RIGHT_OUTER: self.supports_right_join,
            JoinType.FULL: self.supports_full_join,
            JoinType.FULL_OUTER: self.supports_full_join,
            JoinType.CROSS: self.supports_cross_join,
            JoinType.STRAIGHT: self.supports_straight_join,
        }.get(join_type)
        if probe is not None and not probe():
            raise UnsupportedFeatureError(self.name, join_type.phrase)
        return True

    # ------------------------------------------------------------------
    # Two renderings the shared formatter cannot give this engine
    # ------------------------------------------------------------------

    def format_join_clause(self, expr: "JoinClause") -> Tuple[str, tuple]:
        """Format a JOIN as ClickHouse's grammar requires it.

        Two things differ from the shared formatting, both measured on
        26.7.38.18 and both unavoidable without them:

        1. **A chain formats flat.** The shared formatter nests a chain --
           ``(a JOIN b ON ...) JOIN c ON ...`` -- and in that shape the outer
           ``ON`` cannot see the aliases inside the parentheses:
           ``(a AS x JOIN b ON ...) JOIN c ON x.id = c.id`` fails with
           ``Code: 47 UNKNOWN_IDENTIFIER``. ClickHouse accepts the same join
           written with every ``ON`` at one level -- ``a JOIN b ON ... JOIN c
           ON ...`` -- where the names stay visible. So the chain is
           flattened here.
        2. **A subquery side is named.** ClickHouse refuses a subquery in a
           JOIN without an alias (``Code: 206 ... no alias for subquery or
           table function``), and the shared formatter wraps a query side in
           parentheses without ever writing ``AS``. Each subquery side is
           therefore wrapped in the existing ``Subquery`` node, which formats
           ``(query) AS alias``.

        Both are applied to a **copy** of the clause, so the node the caller
        holds is never mutated and formatting stays idempotent. Alias names are
        positional and deterministic (``_ch_join_sub_1``, ``_ch_join_sub_2``
        ... in walk order), so one tree formats one SQL.

        Everything else -- the join phrase, ``ON`` versus ``USING``,
        ``NATURAL``, and the alias for the joined relation as a whole --
        follows the shared formatter's rules, reproduced here because the
        chain has to be walked to be flattened.

        Args:
            expr: The join clause node.

        Returns:
            A ``(sql, params)`` tuple.
        """
        from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

        joined = _ChainedJoin(expr)
        params: List = []
        for source in joined.sources:
            sql, source_params = source.to_sql()
            params.extend(source_params)

        self.validate_join_has_condition(expr)
        if expr.natural and not self.supports_natural_join():
            raise UnsupportedFeatureError(self.name, "NATURAL JOIN")
        for step in joined.steps:
            self.validate_join_type_supported(step.join_type)

        parts = [joined.left_sql]
        for step in joined.steps:
            parts.append(step.join_type.phrase)
            parts.append(step.right_sql)
            if not expr.natural:
                if step.condition is not None:
                    cond_sql, cond_params = step.condition.to_sql()
                    params.extend(cond_params)
                    parts.append(f"ON {cond_sql}")
                elif step.using:
                    cols = ", ".join(self.format_identifier(c) for c in step.using)
                    parts.append(f"USING ({cols})")

        sql = " ".join(parts)
        if expr.alias:
            sql = f"({sql}){self.source_alias_separator()}{self.format_identifier(expr.alias)}"
        return sql, tuple(params)


class _JoinStep:
    """One join in a chain: the right side, its type and its condition."""

    __slots__ = ("join_type", "right_sql", "condition", "using")

    def __init__(self, join_type, right_sql, condition, using):
        self.join_type = join_type
        self.right_sql = right_sql
        self.condition = condition
        self.using = using


class _ChainedJoin:
    """A join chain walked into its leftmost source and its ordered steps.

    The leftmost source is the one that owns the names every ``ON`` in the
    chain refers to, so keeping it unnested is what makes the flat formatting
    possible.
    """

    def __init__(self, clause: JoinClause):
        self.aliases = _JoinSideAliaser(clause.dialect)
        self.sources = []
        self.steps = []
        self._collect(clause)

    def _collect(self, clause: JoinClause) -> None:
        if isinstance(clause.left_table, JoinClause):
            self._collect(clause.left_table)
        else:
            left = self.aliases.fix(clause.left_table)
            self.sources.append(left)
            self.left_sql = left.to_sql()[0]
        right = self.aliases.fix(clause.right_table)
        if right is not clause.right_table:
            # Only a source that had to be named is tracked separately; a
            # source the caller named itself is already in the chain by name.
            self.sources.append(right)
        self.steps.append(
            _JoinStep(
                join_type=clause.join_type,
                right_sql=right.to_sql()[0],
                condition=clause.condition,
                using=clause.using,
            )
        )


class _JoinSideAliaser:
    """Names the subquery sources of a join, in walk order.

    Instanced per format call so the counter is format-local: no state is
    kept on the dialect, and two formats of two trees cannot see each
    other's numbers.
    """

    def __init__(self, dialect):
        self._dialect = dialect
        self._count = 0

    def _next_alias(self) -> str:
        self._count += 1
        return f"_ch_join_sub_{self._count}"

    def fix(self, side):
        """The same source, named if it is an unnamed subquery."""
        from rhosocial.activerecord.backend.expression.statements import QueryStatement

        if isinstance(side, QueryStatement):
            return Subquery(self._dialect, side, alias=self._next_alias())
        if isinstance(side, Subquery) and not side.alias:
            return Subquery(self._dialect, side, alias=self._next_alias())
        return side
