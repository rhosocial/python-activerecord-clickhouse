# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/expression/test_olap_advice.py
"""The OLAP usage-advice family: one typed request in, one frozen answer out.

These answer a question no other suggestion answers -- "how should a *user*
use this engine for this table" -- so the contract is about the shape rather
than the content: one action per protocol, a typed request rather than a bag
of keys, a frozen answer, three distinct statuses, and nothing that a
rendering or execution path could pick up.
"""
import dataclasses

import pytest

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.impl.clickhouse.suggestion import (
    OLAP_SUGGESTION_TARGETS,
    ClickHouseOLAPBatchInsertSuggestionSupport,
    ClickHouseOLAPFailFastSuggestionSupport,
    ClickHouseOLAPFinalConsistencySuggestionSupport,
    ClickHouseOLAPMaterializedViewSuggestionSupport,
    ClickHouseOLAPMutationCostSuggestionSupport,
    ClickHouseOLAPNullCardinalitySuggestionSupport,
    ClickHouseOLAPPartitionOrderSuggestionSupport,
    ClickHouseOLAPSettingsSuggestionSupport,
    OLAPAdvice,
    OLAPAdviceRequest,
    suggest_olap,
)

DIALECT = ClickHouseDialect()


def request_for(target: str) -> OLAPAdviceRequest:
    return OLAPAdviceRequest(
        target=target, table="events", columns=("event_date", "user_id"),
        time_column="event_date", filters=("user_id",),
    )


def test_the_dialect_is_every_protocol():
    for protocol in (
        ClickHouseOLAPPartitionOrderSuggestionSupport,
        ClickHouseOLAPMutationCostSuggestionSupport,
        ClickHouseOLAPNullCardinalitySuggestionSupport,
        ClickHouseOLAPSettingsSuggestionSupport,
        ClickHouseOLAPBatchInsertSuggestionSupport,
        ClickHouseOLAPFinalConsistencySuggestionSupport,
        ClickHouseOLAPFailFastSuggestionSupport,
        ClickHouseOLAPMaterializedViewSuggestionSupport,
    ):
        assert isinstance(DIALECT, protocol), protocol.__name__


def test_every_target_answers():
    for target in OLAP_SUGGESTION_TARGETS:
        advice = suggest_olap(DIALECT, target, request_for(target))
        assert advice is not None, target
        assert isinstance(advice, OLAPAdvice)
        assert advice.target == target
        assert advice.status in ("advice", "unsupported", "no-action")
        assert advice.summary
        assert isinstance(advice.actions, tuple)
        for action in advice.actions:
            assert action.kind in ("use-type", "use-Expression", "use-setting", "avoid", "see-docs")
            assert action.value


def test_the_answer_is_frozen():
    advice = suggest_olap(DIALECT, "settings", request_for("settings"))
    with pytest.raises(dataclasses.FrozenInstanceError):
        advice.status = "no-action"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        advice.actions[0].kind = "avoid"  # type: ignore[misc]


def test_the_request_is_frozen_too():
    request = request_for("partition_order")
    with pytest.raises(dataclasses.FrozenInstanceError):
        request.table = "other"  # type: ignore[misc]


def test_a_dialect_without_the_protocol_is_skipped_not_asked():
    """A caller's one code path must survive a backend that lacks the target."""

    class Bare:
        suggest_olap_partition_order = None

    assert suggest_olap(Bare(), "partition_order", request_for("partition_order")) is None
    assert suggest_olap(Bare(), "mutation_cost", request_for("mutation_cost")) is None


def test_an_unknown_target_names_the_known_ones():
    with pytest.raises(ValueError, match="unknown OLAP advice target"):
        suggest_olap(DIALECT, "no_such_target", request_for("partition_order"))


def test_no_columns_means_no_guess():
    """The advice reads the request, never the server, and says so."""
    advice = suggest_olap(
        DIALECT, "partition_order",
        OLAPAdviceRequest(target="partition_order", table="events", columns=()),
    )
    assert advice.status == "unsupported"
    assert advice.actions == ()


def test_the_time_column_must_be_one_of_the_columns():
    advice = suggest_olap(
        DIALECT, "partition_order",
        OLAPAdviceRequest(target="partition_order", table="events",
                          columns=("user_id",), time_column="event_date"),
    )
    assert advice.status == "unsupported"
    assert advice.reasons, "a refusal must say why"


def test_an_advice_carries_no_sql_payload():
    """An advice names constructs, never SQL text: no field may hold a string
    of SQL, and nothing on the answer knows how to render itself as SQL."""
    advice = suggest_olap(DIALECT, "settings", request_for("settings"))
    assert not hasattr(advice, "example")
    assert not hasattr(advice, "to_sql")
    assert not hasattr(advice, "sql")
    field_names = {f.name for f in dataclasses.fields(advice)}
    assert field_names == {"target", "status", "summary", "reasons", "actions"}
    for action in advice.actions:
        assert not action.kind.startswith("sql"), action.kind


def test_the_actions_name_buildable_constructs():
    """Every action value is a construct name -- a type, a setting, an
    expression node -- not a statement to paste into a console."""
    for target in OLAP_SUGGESTION_TARGETS:
        advice = suggest_olap(DIALECT, target, request_for(target))
        for action in advice.actions:
            assert action.kind in (
                "use-type", "use-Expression", "use-setting", "avoid", "see-docs",
            ), action
            assert not action.value.endswith(";"), action
            assert "select" not in action.value.lower(), action