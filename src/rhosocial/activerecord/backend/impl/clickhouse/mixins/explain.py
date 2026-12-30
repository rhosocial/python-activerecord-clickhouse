# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/explain.py
from typing import TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements import ExplainStatement


class ClickHouseExplainMixin:
    """ClickHouse EXPLAIN statement support.

    ClickHouse formats ``EXPLAIN [ANALYZE] [FORMAT=<format>] <statement>``.
    It has no ``VERBOSE`` / ``COSTS`` / ``BUFFERS`` / ``TIMING`` / ``SETTINGS``
    / ``WAL`` options, so those switches answer ``False``; only ``TEXT``,
    ``JSON`` and ``TREE`` are offered through the shared ``ExplainFormat``
    vocabulary.
    """
    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_explain_analyze(self) -> bool:
        """Whether EXPLAIN ANALYZE is supported.

        Accepted syntax-wise from ClickHouse 26.7; older maintained lines
        (25.8 LTS, 26.3 LTS) reject the ANALYZE keyword. Answered through
        ``version_at_least`` so an unadapted dialect says "no" instead of
        raising just to report a capability.
        """
        return self.version_at_least((26, 7, 0))

    def supports_explain_verbose(self) -> bool:
        """ClickHouse EXPLAIN has no VERBOSE option."""
        return False

    def supports_explain_costs(self) -> bool:
        """ClickHouse EXPLAIN has no COSTS option."""
        return False

    def supports_explain_buffers(self) -> bool:
        """ClickHouse EXPLAIN has no BUFFERS option."""
        return False

    def supports_explain_timing(self) -> bool:
        """ClickHouse EXPLAIN has no TIMING option."""
        return False

    def supports_explain_settings(self) -> bool:
        """ClickHouse EXPLAIN has no SETTINGS option."""
        return False

    def supports_explain_wal(self) -> bool:
        """ClickHouse EXPLAIN has no WAL option."""
        return False

    def supports_explain_format_text(self) -> bool:
        """Whether ClickHouse's default text plan is available."""
        return True

    def supports_explain_format_json(self) -> bool:
        """Whether ``EXPLAIN json=1`` is supported."""
        return True

    def supports_explain_format_xml(self) -> bool:
        """ClickHouse has no XML explain format."""
        return False

    def supports_explain_format_yaml(self) -> bool:
        """ClickHouse has no YAML explain format."""
        return False

    def supports_explain_format_tree(self) -> bool:
        """Whether ``EXPLAIN QUERY TREE`` is supported."""
        return True

    def supports_explain_format_traditional(self) -> bool:
        """ClickHouse has no TRADITIONAL explain format."""
        return False

    def format_explain_statement(self, expr: "ExplainStatement") -> tuple:
        """Create the ClickHouse EXPLAIN SQL string and return (sql, params).

        ClickHouse syntax variants this formatter emits:
        - ``EXPLAIN <stmt>`` (the default text plan)
        - ``EXPLAIN ANALYZE <stmt>``, gated on ``supports_explain_analyze()``
          (accepted by ClickHouse from 26.7 only)
        - ``EXPLAIN json=1 <stmt>`` (``ExplainFormat.JSON``)
        - ``EXPLAIN QUERY TREE <stmt>`` (``ExplainFormat.TREE``)

        ClickHouse-only forms outside the shared option vocabulary --
        ``EXPLAIN ESTIMATE``, ``EXPLAIN PIPELINE``, ``EXPLAIN indexes=1`` --
        are never emitted here; run them through ``fetch_all`` with a raw
        statement if needed.

        Raises:
            UnsupportedFeatureError: A requested option is not available on
                ClickHouse, or the requested format is outside the TEXT /
                JSON / TREE set.
        """
        from rhosocial.activerecord.backend.expression.statements import (
            ExplainFormat,
            ExplainType,
        )

        statement_sql, statement_params = expr.statement.to_sql()
        options = expr.options
        parts = ["EXPLAIN"]

        if options is not None:
            analyze = bool(options.analyze) or options.type == ExplainType.ANALYZE
            if analyze:
                if not self.supports_explain_analyze():
                    raise UnsupportedFeatureError(self.name, "EXPLAIN ANALYZE")
                parts.append("ANALYZE")

            if options.format is not None:
                if analyze and options.format is not ExplainFormat.TEXT:
                    # EXPLAIN ANALYZE has its own report and accepts no
                    # output-format setting; json=1/QUERY TREE would be
                    # rejected by the server.
                    raise UnsupportedFeatureError(
                        self.name,
                        f"EXPLAIN ANALYZE FORMAT {options.format.value}",
                    )
                probe = {
                    ExplainFormat.TEXT: self.supports_explain_format_text,
                    ExplainFormat.JSON: self.supports_explain_format_json,
                    ExplainFormat.XML: self.supports_explain_format_xml,
                    ExplainFormat.YAML: self.supports_explain_format_yaml,
                    ExplainFormat.TREE: self.supports_explain_format_tree,
                    ExplainFormat.TRADITIONAL: self.supports_explain_format_traditional,
                }[options.format]
                if not probe():
                    raise UnsupportedFeatureError(
                        self.name, f"EXPLAIN FORMAT {options.format.value}"
                    )
                if options.format is ExplainFormat.JSON:
                    # ClickHouse spells JSON output as an EXPLAIN setting.
                    parts.append("json=1")
                elif options.format is ExplainFormat.TREE:
                    # ... and the tree view as the QUERY TREE explain type.
                    parts.append("QUERY TREE")
                # TEXT is the server's default spelling: no extra token.
            elif options.type is not None and options.type == ExplainType.QUERY_PLAN:
                pass

            if options.verbose:
                raise UnsupportedFeatureError(self.name, "EXPLAIN VERBOSE")
            if not options.costs:
                raise UnsupportedFeatureError(self.name, "EXPLAIN COSTS OFF")
            if options.buffers:
                raise UnsupportedFeatureError(self.name, "EXPLAIN BUFFERS")
            if options.timing:
                raise UnsupportedFeatureError(self.name, "EXPLAIN TIMING")
            if options.settings:
                raise UnsupportedFeatureError(self.name, "EXPLAIN SETTINGS")
            if options.wal:
                raise UnsupportedFeatureError(self.name, "EXPLAIN WAL")

        return f"{' '.join(parts)} {statement_sql}", statement_params
