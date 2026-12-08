# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/create_table_suggestion.py
"""ClickHouse's CREATE TABLE declaration suggestion."""

from __future__ import annotations

from ....expression.objects import Table
from ....suggestion import (
    CreateTableSuggestion,
    PartitionProperty,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableStepRole,
    chain_advisories,
    comment_statements,
    create_index_statements,
    create_table_steps,
    failure_policy,
    generated_key_object,
    has_plan_facts,
    partition_property_reports,
    supplied_properties,
)
from ....suggestion.protocols import GeneratedKeySuggestionSupport

__all__ = ["ClickHouseCreateTableSuggestionMixin"]


class ClickHouseCreateTableSuggestionMixin:
    """Plan ClickHouse's CREATE TABLE as one inline declaration.

    ClickHouse carries everything in the table statement itself: columns,
    data-skipping indexes, the table comment, and the ``ENGINE`` / ``ORDER BY`` /
    ``PARTITION BY`` storage clauses.  Its partitioning model has parts, not
    child tables, so the plan never has a ``PARTITION_CHILD`` step.  The engine
    has no ACID DDL either: a non-transactional chain still runs, it just
    carries the advisory that it cannot be rolled back.
    """

    def suggest_create_table(self, request) -> CreateTableSuggestion:
        table = request.table
        supported = isinstance(table, Table) and self.supports_create_table()
        partition_names = {str(item) for item in PartitionProperty}
        # ClickHouse has no foreign-key or unique enforcement, so a declared
        # constraint is reported as not honoured instead of becoming a step.
        honoured = (
            (PartitionProperty.TABLE,) if isinstance(table, Table) else ()
        ) + tuple(
            name for name in supplied_properties(request) if name != "constraints"
        )
        reports = partition_property_reports(
            request.requested,
            honoured,
            {
                name: (
                    "CREATE TABLE needs an expression Table reference"
                    if str(name) in partition_names
                    else (
                        "ClickHouse does not enforce table constraints or "
                        "foreign keys"
                        if str(name) == "constraints"
                        else "the requested CREATE TABLE property was not supplied"
                    )
                )
                for name in request.requested
            },
        )
        # The dialect does not compose the transactional-DDL probe: ClickHouse
        # has no ACID DDL, which is the default the probe would report.
        transactional = getattr(
            self, "supports_transactional_ddl", lambda: False
        )()
        steps = ()
        layout = None
        generated_key = None
        if supported and has_plan_facts(request):
            layout = self.suggest_create_table_layout()
            generated_key_request = getattr(request, "generated_key", None)
            if (
                generated_key_request is not None
                and isinstance(self, GeneratedKeySuggestionSupport)
            ):
                generated_key = self.suggest_generated_key(generated_key_request)
            comments = getattr(request, "comments", None)
            indexes = tuple(getattr(request, "indexes", ()) or ())
            steps = create_table_steps(
                inline_index=layout.inline_index,
                inline_comment=layout.inline_comment,
                index_count=len(indexes),
                comment_count=(
                    (1 if getattr(comments, "table", False) else 0)
                    + len(getattr(comments, "columns", ()))
                ),
                generated_key_object=generated_key_object(self, generated_key),
                index_statements=create_index_statements(self, table, indexes),
                comment_statements=comment_statements(self, table, comments),
            )
        step_count = len(steps) if steps else 1
        single_table_step = len(steps) == 1 and steps[0].role is TableStepRole.TABLE
        return CreateTableSuggestion(
            status=(
                SuggestionAnswerStatus.SATISFIED
                if supported
                else SuggestionAnswerStatus.REFUSED
            ),
            state=SuggestionValueState.ABSORBED if supported else SuggestionValueState.ABSENT,
            inline=supported and (not steps or single_table_step),
            transactional_ddl=transactional,
            property_reports=reports,
            steps=steps,
            failure_policy=failure_policy(transactional, step_count),
            advisories=chain_advisories(transactional, step_count),
            layout=layout,
            generated_key=generated_key,
            partition=getattr(request, "partition", None),
        )
