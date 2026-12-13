# tests/test_table_lifecycle_suggestions.py
"""ClickHouse's CREATE/DROP TABLE plan shape (offline, no server).

ClickHouse declares the whole table in one statement -- columns, data-skipping
indexes, comment, ENGINE, ORDER BY and PARTITION BY -- has no enforceable
constraints or foreign keys and no ACID DDL.  A non-transactional chain still
runs; it only carries the advisory that it cannot be rolled back.
"""

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.suggestion import (
    CommentShape,
    ConstraintKind,
    ConstraintShape,
    CreateTableProperty,
    CreateTableRequest,
    DropTableRequest,
    FailurePolicy,
    GeneratedKeyPreference,
    GeneratedKeyRequest,
    IndexShape,
    PartitionRequest,
    PartitionStrategy,
    TableAdvisory,
    TableStepRole,
)


def _dialect():
    return ClickHouseDialect()


def _table(dialect):
    return Table(dialect, "visits")


class TestCreatePlan:
    def test_everything_stays_in_one_inline_table_step(self):
        dialect = _dialect()
        partition = PartitionRequest.for_build(
            PartitionStrategy.EXPRESSION, keys=("created_at",)
        )
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                indexes=(IndexShape(name="ix_visits_created", columns=("created_at",)),),
                comments=CommentShape(table=True, columns=("created_at",)),
                partition=partition,
                generated_key=GeneratedKeyRequest(
                    default_type=IntegerType(dialect),
                    preference=GeneratedKeyPreference.ANY,
                ),
            )
        )
        assert answer.status.value == "satisfied"
        assert answer.layout.strategy == "single"
        assert answer.step_roles == (TableStepRole.TABLE,)
        assert answer.inline is True
        assert TableStepRole.PARTITION_CHILD not in answer.step_roles
        assert TableStepRole.GENERATED_KEY_OBJECT not in answer.step_roles

    def test_non_transactional_ddl_does_not_refuse(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                indexes=(IndexShape(name="ix_visits_created", columns=("created_at",)),),
            )
        )
        assert answer.status.value == "satisfied"
        assert answer.state.value == "absorbed"
        assert answer.transactional_ddl is False
        assert answer.failure_policy is FailurePolicy.SINGLE_STATEMENT

    def test_constraints_are_reported_not_planned(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                constraints=(
                    ConstraintShape(
                        kind=ConstraintKind.FOREIGN_KEY, name="fk_visits_user"
                    ),
                ),
                requested=(CreateTableProperty.CONSTRAINTS,),
            )
        )
        assert TableStepRole.CONSTRAINT not in answer.step_roles
        assert answer.property_reports[0].honoured is False
        assert answer.property_reports[0].reason


class TestDropPlan:
    def test_drop_is_one_statement(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect), external_sequences=("visits_audit_seq",)
            )
        )
        assert answer.step_roles == (TableStepRole.TABLE,)
        assert len(answer.statements) == 1
        assert answer.inline is True

    def test_dependent_object_is_named_and_warned_about(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect),
                inbound_foreign_keys=("mv_visits.order_id",),
            )
        )
        assert answer.status.value == "satisfied"
        assert answer.state.value == "valued"
        assert answer.step_roles == (
            TableStepRole.DEPENDENT_CONSTRAINT,
            TableStepRole.TABLE,
        )
        assert answer.failure_policy is FailurePolicy.STOP_AND_REPORT
        assert TableAdvisory.NON_TRANSACTIONAL_CHAIN in answer.advisories
        assert TableAdvisory.EXTERNAL_INTERFERENCE in answer.advisories
        assert TableAdvisory.NO_SUCCESS_GUARANTEE in answer.advisories
