# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/olap_partition_order_suggestion.py
"""Partition key and sorting-key advice for a table's write and filter shape."""

from typing import Protocol, Tuple, runtime_checkable

from .olap_common import OLAPAdvice, OLAPAdviceAction, OLAPAdviceRequest

__all__ = [
    "ClickHouseOLAPPartitionOrderSuggestionMixin",
    "ClickHouseOLAPPartitionOrderSuggestionSupport",
]


@runtime_checkable
class ClickHouseOLAPPartitionOrderSuggestionSupport(Protocol):
    """The dialect answers "partition by what, order by what" for a table."""

    def suggest_clickhouse_olap_partition_order(
        self, request: OLAPAdviceRequest
    ) -> OLAPAdvice:  # pragma: no cover - protocol
        ...


class ClickHouseOLAPPartitionOrderSuggestionMixin:
    """Time-partition monthly, and put the filtered columns first in the key.

    The reasoning is the engine's, not a style preference: the partition key
    drives partition lifetime (this backend retires partitions by id --
    ``DROP``/``DETACH``-- and a time key gives retirement an obvious
    boundary), while the sorting key decides physical order, so a column that
    every query filters on belongs in its prefix. The formatter emits the
    engine, ordering, partitioning, retention and settings parts from the
    declaration, which is why this advice names constructs rather than SQL.
    """

    def suggest_clickhouse_olap_partition_order(self, request: OLAPAdviceRequest) -> OLAPAdvice:
        columns = tuple(request.columns or ())
        if not columns:
            return OLAPAdvice(
                target="partition_order",
                status="unsupported",
                summary="No column names given, so there is nothing to key on.",
                reasons=(
                    "The advice reads the request, never the server. Without columns "
                    "it can only say so.",
                ),
            )
        time_column = request.time_column
        if not (isinstance(time_column, str) and time_column in columns):
            return OLAPAdvice(
                target="partition_order",
                status="unsupported",
                summary="No usable time column: ClickHouse partitions by an expression, and a "
                "time expression is the one that gives retirement a boundary.",
                reasons=(
                    "This backend retires data by partition id, so the partition key is a "
                    "lifecycle choice, not a query accelerator.",
                    "Partitioning by a non-time expression tends to produce many small partitions "
                    "with no comparable cutoff.",
                ),
                actions=(
                    OLAPAdviceAction(
                        intent="avoid",
                        kind="non_time_partition_key",
                        column=time_column if isinstance(time_column, str) else "",
                        detail="Name the time column in the request instead. The advice does "
                        "not guess which column is a timestamp.",
                    ),
                ),
            )
        filters = tuple(
            column
            for column in (request.filters or ())
            if column in columns and column != time_column
        )
        order_prefix: Tuple[str, ...] = (time_column,) + filters[:2]
        return OLAPAdvice(
            target="partition_order",
            status="advice",
            summary="Key the table on a monthly time partition. Lead the sorting key with "
            "the time column, then the most-filtered columns.",
            reasons=(
                "The sorting key decides physical order, so its prefix should carry the "
                "predicates every query applies.",
                "The partition key drives partition count and lifetime. A monthly time bucket "
                "keeps both bounded and makes cutoff retirement unambiguous.",
                "An append-only write pattern (the one this engine is built for) leaves "
                "monotonically increasing keys optimal.",
            ),
            actions=(
                OLAPAdviceAction(
                    intent="use",
                    kind="partition_key",
                    column=time_column,
                    function="toYYYYMM",
                    detail="One partition per month: coarse enough to keep the part count low, "
                    "fine enough for cutoff retirement.",
                ),
                OLAPAdviceAction(
                    intent="use",
                    kind="sorting_key",
                    columns=order_prefix,
                    detail="The time column plus at most two frequently filtered columns.",
                ),
                OLAPAdviceAction(
                    intent="avoid",
                    kind="high_cardinality_sorting_key_lead",
                    detail="It costs locality and compression for a predicate that rarely prunes.",
                ),
            ),
        )
