# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_table_drop_suggestion.py
"""ClickHouse's partition table-drop suggestion.

ClickHouse has no ``REMOVE PARTITIONING`` verb, so the only way to do away with a
partition declaration is to drop the whole table.  The answer is this backend's
typed DROP TABLE answer, re-expressed as the partition operation's value: the
table statement is the operation payload and the reports come from the
partition request's own property vocabulary.
"""

from __future__ import annotations

from ....suggestion import (
    DropTableRequest,
    PartitionOperation,
    PartitionProperty,
    PartitionTableDropRequest,
    PartitionTableDropSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    partition_property_reports,
)

__all__ = ["ClickHousePartitionTableDropSuggestionMixin"]


class ClickHousePartitionTableDropSuggestionMixin:
    """Adapt this backend's DROP TABLE answer to the partition operation value."""

    def suggest_partition_table_drop(
        self, request: PartitionTableDropRequest
    ) -> PartitionTableDropSuggestion:
        table = request.table
        if table is None:
            reason = "DROP TABLE needs an expression Table reference"
            return PartitionTableDropSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(PartitionOperation.TABLE_DROP,),
                property_reports=partition_property_reports(
                    request.requested,
                    (),
                    {item: reason for item in request.requested},
                ),
            )
        answer = self.suggest_drop_table(DropTableRequest(table=table))
        if answer.status is SuggestionAnswerStatus.REFUSED:
            reason = answer.reason or "the table cannot be dropped"
            return PartitionTableDropSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(PartitionOperation.TABLE_DROP,),
                property_reports=partition_property_reports(
                    request.requested,
                    (),
                    {item: reason for item in request.requested},
                ),
            )
        operations = answer.statements
        return PartitionTableDropSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=(SuggestionValueState.VALUED if operations else SuggestionValueState.ABSENT),
            operations=operations,
            property_reports=partition_property_reports(
                request.requested,
                (PartitionProperty.TABLE,),
                {
                    item: "dropping the table does not consume this property"
                    for item in request.requested
                    if item is not PartitionProperty.TABLE
                },
            ),
        )
