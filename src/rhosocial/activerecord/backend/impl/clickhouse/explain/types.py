# src/rhosocial/activerecord/backend/impl/clickhouse/explain/types.py
"""ClickHouse-specific EXPLAIN result types.

ClickHouse does not describe access paths the way MySQL's tabular EXPLAIN does.
``EXPLAIN <stmt>`` returns a plan tree as text in a single ``explain`` column:
one row per plan-node line, each cell holding that node's text. The same shape
serves ``EXPLAIN ANALYZE <stmt>`` (accepted from ClickHouse 26.7, with a runtime
summary header prepended) and ``EXPLAIN QUERY TREE <stmt>``.

``EXPLAIN json=1`` is also returned by the server as text in that same
``explain`` column; this backend keeps it opaque rather than pretending to have
structured columns. Callers that want a parsed tree decode ``plan_text``
themselves.

``ClickHouseExplainResult`` therefore covers the ``backend.explain()`` path
only. The ClickHouse-only ``EXPLAIN ESTIMATE`` (a multi-column estimate table),
``EXPLAIN PIPELINE`` and ``EXPLAIN indexes=1`` are not emitted by this
dialect's formatter; execute them through ``fetch_all`` and treat their rows as
untyped dictionaries. ``ClickHouseExplainRow`` rejects any column set other
than the single ``explain`` column for exactly that reason.
"""

from typing import List, Optional

from pydantic import BaseModel, Field

from rhosocial.activerecord.backend.explain.types import BaseExplainResult


class ClickHouseExplainRow(BaseModel):
    """One row of a ClickHouse EXPLAIN text plan.

    Attributes:
        explain: The plan text this row carries: a plan-node line for the
            default output, or several lines when the server emitted a
            multi-line cell (``EXPLAIN ANALYZE``'s header block, ``json=1``'s
            JSON document, a ``QUERY TREE`` dump).

    Unknown columns are rejected (``extra="forbid"``). Every plan shape this
    result type describes uses the single ``explain`` column, so a row carrying
    anything else came from output this type does not describe and raises
    instead of being flattened into a row whose fields are all ``None``.
    """

    explain: Optional[str] = None

    model_config = {"extra": "forbid"}


class ClickHouseExplainResult(BaseExplainResult):
    """ClickHouse EXPLAIN result: the plan text, one ``explain`` cell per row.

    Attributes:
        rows: Typed rows; each carries the plan text of one output row.

    ``raw_rows`` is left exactly as the server returned it, so a caller that
    wants the full row dictionaries (including any column this type does not
    describe) can read them there.
    """

    rows: List[ClickHouseExplainRow] = Field(default_factory=list)

    @property
    def plan_lines(self) -> List[str]:
        """The non-empty plan cells, in server order, one entry per row.

        A ``json=1`` or ``QUERY TREE`` cell may itself contain several lines;
        it is kept verbatim as one entry.
        """
        lines: List[str] = []
        for row in self.rows:
            if row.explain:
                lines.append(row.explain)
        return lines

    @property
    def plan_text(self) -> str:
        """Every non-empty plan cell joined by newlines (``""`` when empty)."""
        return "\n".join(self.plan_lines)
