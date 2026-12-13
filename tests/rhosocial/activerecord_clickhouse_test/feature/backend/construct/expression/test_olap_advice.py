# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/expression/test_olap_advice.py
"""The proprietary OLAP usage-advice family: one typed request in, one frozen answer out.

These answer a question no other suggestion answers -- "how should a *user*
use this engine for this table" -- so the contract is about the shape rather
than the content: ownership derived from the module that declares each
protocol (the family is specific-only, so proprietary), one protocol per
target, a typed request rather than a bag of keys, a frozen answer, three
distinct statuses, structured construct actions, and nothing that a rendering
or execution path could pick up as SQL.
"""

import dataclasses
import importlib
import re

import pytest

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.impl.clickhouse.suggestion import (
    OLAP_SUGGESTION_TARGETS,
    OLAPAdvice,
    OLAPAdviceRequest,
    OLAPAdviceTarget,
    suggest_clickhouse_olap,
)

DIALECT = ClickHouseDialect()
PACKAGE = "rhosocial.activerecord.backend.impl.clickhouse.suggestion"
GENERIC_PROTOCOLS_PACKAGE = "rhosocial.activerecord.backend.suggestion.protocols"

#: One construct name, not a sentence: lower snake case or an engine/function
#: identifier the caller can already build.
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

#: Fragments that would turn a payload back into SQL text.
SQL_SHAPES = (
    ";",
    "select",
    " from ",
    "partition by",
    "order by",
    "create table",
    "insert into",
    "engine =",
    " settings",
    "/*",
    "*/",
)

#: The proprietary points this backend keeps.
KEPT_TARGETS = frozenset({"partition_order", "mutation_cost", "materialized_view"})

#: Points whose job is already done by a core surface, a capability switch, or
#: a rendering spelling: they must not come back as a second decision point.
REMOVED_METHODS = (
    "suggest_olap_batch_insert",
    "suggest_olap_null_cardinality",
    "suggest_olap_settings",
    "suggest_olap_final_consistency",
    "suggest_olap_fail_fast",
)


def request_for(target: str) -> OLAPAdviceRequest:
    return OLAPAdviceRequest(
        target=target,
        table="events",
        columns=("event_date", "user_id"),
        time_column="event_date",
        filters=("user_id",),
    )


def payload_strings(advice: OLAPAdvice):
    yield advice.summary
    yield from advice.reasons
    yield from advice.facts
    for action in advice.actions:
        yield action.intent
        yield action.kind
        yield action.column
        yield from action.columns
        yield action.function
        yield action.engine
        yield action.detail


def suggestion_protocols(package_name: str) -> dict:
    """The ``*SuggestionSupport`` protocols published by one suggestion surface."""
    module = importlib.import_module(package_name)
    found = {}
    for name in getattr(module, "__all__", ()):
        obj = getattr(module, name, None)
        if isinstance(obj, type) and name.endswith("SuggestionSupport"):
            found[name] = obj
    return found


def test_the_registry_is_a_dispatch_list_not_an_ownership_flag():
    for entry in OLAP_SUGGESTION_TARGETS:
        assert isinstance(entry, OLAPAdviceTarget)
        assert entry.target and entry.protocol and entry.method, entry
    assert {field.name for field in dataclasses.fields(OLAPAdviceTarget)} == {
        "target",
        "protocol",
        "method",
    }


def test_the_family_is_proprietary_by_surface_difference():
    """Same classification as capability groups: specific-only = proprietary."""
    from rhosocial.activerecord.backend.dialect.capabilities import (
        classify_protocol_origin,
    )

    generic = suggestion_protocols(GENERIC_PROTOCOLS_PACKAGE)
    specific = suggestion_protocols(PACKAGE)
    family = {entry.protocol for entry in OLAP_SUGGESTION_TARGETS}
    assert family <= set(specific), family - set(specific)
    assert not family & set(generic), family & set(generic)
    for entry in OLAP_SUGGESTION_TARGETS:
        protocol = specific[entry.protocol]
        assert classify_protocol_origin(DIALECT, protocol) == "proprietary", entry


def test_the_owner_is_the_module_that_declares_the_protocol():
    package = importlib.import_module(PACKAGE)
    for entry in OLAP_SUGGESTION_TARGETS:
        protocol = getattr(package, entry.protocol)
        assert ".backend.impl.clickhouse." in protocol.__module__, protocol
        assert protocol.__name__.startswith("ClickHouse"), protocol


def test_every_family_name_carries_the_backend_prefix():
    """No proprietary point may occupy a generic-looking name slot."""
    for entry in OLAP_SUGGESTION_TARGETS:
        assert entry.method.startswith("suggest_clickhouse_"), entry.method
    assert not [name for name in dir(DIALECT) if name.startswith("suggest_olap")]


def test_only_the_proprietary_points_remain():
    assert {entry.target for entry in OLAP_SUGGESTION_TARGETS} == KEPT_TARGETS
    assert [entry.target for entry in OLAP_SUGGESTION_TARGETS] == [
        "partition_order",
        "mutation_cost",
        "materialized_view",
    ]


def test_the_removed_points_are_absent_everywhere():
    package = importlib.import_module(PACKAGE)
    for method in REMOVED_METHODS:
        assert method not in package.__all__, method
        assert not hasattr(package, method), method
        assert not hasattr(DIALECT, method), method
    for target in (
        "batch_insert",
        "null_cardinality",
        "settings",
        "final_consistency",
        "fail_fast",
    ):
        assert target not in {entry.target for entry in OLAP_SUGGESTION_TARGETS}, target


def test_the_dialect_implements_every_declared_target():
    package = importlib.import_module(PACKAGE)
    for entry in OLAP_SUGGESTION_TARGETS:
        protocol = getattr(package, entry.protocol)
        assert isinstance(DIALECT, protocol), entry.protocol
        assert callable(getattr(DIALECT, entry.method, None)), entry.method


def test_every_target_answers():
    for entry in OLAP_SUGGESTION_TARGETS:
        advice = suggest_clickhouse_olap(DIALECT, entry.target, request_for(entry.target))
        assert advice is not None, entry.target
        assert isinstance(advice, OLAPAdvice)
        assert advice.target == entry.target
        assert advice.status in ("advice", "unsupported", "no-action")
        assert advice.summary
        assert isinstance(advice.actions, tuple)
        for reason in advice.reasons:
            assert reason
        for fact in advice.facts:
            assert fact


def test_the_answer_is_frozen():
    advice = suggest_clickhouse_olap(DIALECT, "partition_order", request_for("partition_order"))
    with pytest.raises(dataclasses.FrozenInstanceError):
        advice.status = "no-action"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        advice.actions[0].intent = "avoid"  # type: ignore[misc]


def test_the_request_is_frozen_too():
    request = request_for("partition_order")
    with pytest.raises(dataclasses.FrozenInstanceError):
        request.table = "other"  # type: ignore[misc]


def test_a_dialect_without_the_protocol_is_skipped_not_asked():
    """A caller's one code path must survive a backend that lacks the target."""

    class Bare:
        suggest_clickhouse_olap_partition_order = None

    assert (
        suggest_clickhouse_olap(Bare(), "partition_order", request_for("partition_order")) is None
    )
    assert suggest_clickhouse_olap(Bare(), "mutation_cost", request_for("mutation_cost")) is None


def test_an_unknown_target_names_the_known_ones():
    with pytest.raises(ValueError, match="unknown OLAP advice target"):
        suggest_clickhouse_olap(DIALECT, "no_such_target", request_for("partition_order"))


def test_no_columns_means_no_guess():
    """The advice reads the request, never the server, and says so."""
    advice = suggest_clickhouse_olap(
        DIALECT,
        "partition_order",
        OLAPAdviceRequest(target="partition_order", table="events", columns=()),
    )
    assert advice.status == "unsupported"
    assert advice.actions == ()


def test_the_time_column_must_be_one_of_the_columns():
    advice = suggest_clickhouse_olap(
        DIALECT,
        "partition_order",
        OLAPAdviceRequest(
            target="partition_order", table="events", columns=("user_id",), time_column="event_date"
        ),
    )
    assert advice.status == "unsupported"
    assert advice.reasons, "a refusal must say why"


def test_an_advice_carries_no_sql_payload():
    """An advice names constructs, never SQL text: no field may hold a string
    of SQL, and nothing on the answer knows how to render itself as SQL."""
    advice = suggest_clickhouse_olap(DIALECT, "materialized_view", request_for("materialized_view"))
    assert not hasattr(advice, "example")
    assert not hasattr(advice, "to_sql")
    assert not hasattr(advice, "sql")
    field_names = {f.name for f in dataclasses.fields(advice)}
    assert field_names == {"target", "summary", "status", "reasons", "facts", "actions"}
    for action in advice.actions:
        assert not hasattr(action, "value"), action
        action_fields = {f.name for f in dataclasses.fields(action)}
        assert action_fields == {
            "intent",
            "kind",
            "column",
            "columns",
            "function",
            "engine",
            "detail",
        }, action


def test_the_actions_are_structured_constructs():
    """Every action names a construct in typed fields, not a clause string."""
    for entry in OLAP_SUGGESTION_TARGETS:
        advice = suggest_clickhouse_olap(DIALECT, entry.target, request_for(entry.target))
        for action in advice.actions:
            assert action.intent in ("use", "avoid"), action
            assert IDENTIFIER.fullmatch(action.kind), action
            for piece in (action.column, action.function, action.engine):
                assert not piece or IDENTIFIER.fullmatch(piece), action
            for column in action.columns:
                assert IDENTIFIER.fullmatch(column), action


def test_no_payload_value_looks_like_sql():
    """The whole answer -- including its prose -- is free of clause shapes."""
    for entry in OLAP_SUGGESTION_TARGETS:
        advice = suggest_clickhouse_olap(DIALECT, entry.target, request_for(entry.target))
        for text in payload_strings(advice):
            lowered = text.lower()
            for shape in SQL_SHAPES:
                assert shape not in lowered, (shape, text)


def test_the_partition_advice_names_a_key_not_a_clause():
    advice = suggest_clickhouse_olap(DIALECT, "partition_order", request_for("partition_order"))
    partition_key = [action for action in advice.actions if action.kind == "partition_key"]
    assert len(partition_key) == 1
    assert partition_key[0].column == "event_date"
    assert partition_key[0].function == "toYYYYMM"
    sorting_key = [action for action in advice.actions if action.kind == "sorting_key"]
    assert len(sorting_key) == 1
    assert sorting_key[0].columns == ("event_date", "user_id")


def test_mutation_cost_keeps_affected_rows_as_a_fact():
    """The pre-count is an execution fact, not the advice's justification."""
    advice = suggest_clickhouse_olap(DIALECT, "mutation_cost", request_for("mutation_cost"))
    assert any("affected_rows" in fact for fact in advice.facts)
    assert not any("affected_rows" in reason for reason in advice.reasons)
    assert {action.engine for action in advice.actions} >= {
        "ReplacingMergeTree",
        "CollapsingMergeTree",
    }
