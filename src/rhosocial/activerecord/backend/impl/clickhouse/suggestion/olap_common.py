# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/olap_common.py
"""The OLAP usage-advice family: value shapes and one discovery entry point.

This family answers a different question from the rest of the suggestion
package. The others answer "how does *this backend* spell a thing" -- a
declaration, a clause, an action chain. These answer "how should a **user**
use this engine for this table" -- advice about modelling and query shape,
where the backend is the authority and the caller supplies the facts.

The shape follows the same contract as every other suggestion here: frozen
value objects, one action per protocol, and a context passed as a **typed
request** rather than a bag of keys. A backend that does not implement a
target is structurally skipped -- :func:`suggest_olap` returns ``None`` and
the caller moves on, exactly as the core's ``isinstance`` gating does.

An advice carries no executable SQL and no SQL text of any kind. It feeds
**expression nodes and typed construct names** the caller can already build
and render; a string of SQL would be exactly the caller-vouched text the
framework refuses to carry.
"""
from dataclasses import dataclass

from typing import TYPE_CHECKING, Dict, Optional, Tuple

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase

__all__ = [
    "OLAPAdviceAction",
    "OLAPAdviceRequest",
    "OLAPAdvice",
    "OLAP_SUGGESTION_TARGETS",
    "suggest_olap",
]


@dataclass(frozen=True)
class OLAPAdviceAction:
    """One thing the advice asks the caller to do or avoid.

    ``kind`` is a closed vocabulary so a consumer can group without parsing
    prose: ``use-type`` (declare this column as that type), ``use-Expression``
    (a type node name, never SQL text), ``use-setting`` (a ClickHouse
    setting/value), ``avoid`` (a shape this engine punishes), ``see-docs``.
    """

    kind: str
    value: str
    detail: str = ""


@dataclass(frozen=True)
class OLAPAdviceRequest:
    """What the caller knows about the table the advice is about.

    Facts only. The advice layer never reads the server: no catalogue query,
    no statistics read off the server. Whatever it cannot infer from these
    fields it says it cannot answer, rather than inventing a guess.
    """

    target: str
    table: str
    columns: Tuple[str, ...]
    time_column: Optional[str] = None
    filters: Tuple[str, ...] = ()
    write_pattern: str = "unknown"


@dataclass(frozen=True)
class OLAPAdvice:
    """The answer: what to do, why, and an optional worked shape.

    ``status`` keeps the three states distinct, as every other suggestion
    does: ``advice`` (there is an answer), ``unsupported`` (this backend
    cannot answer for the facts given -- say why), ``no-action`` (the facts
    given need nothing special).

    There is deliberately **no SQL field**. An advice names constructs --
    types, settings, expression nodes the caller can already build -- and a
    string of SQL would be exactly the caller-vouched text the framework
    refuses to carry. Everything an advice asks for is either a typed action
    or a pointer to the node that renders it.
    """

    target: str
    status: str
    summary: str
    reasons: Tuple[str, ...] = ()
    actions: Tuple[OLAPAdviceAction, ...] = ()


#: target id -> (protocol class name, method name). The registry is the one
#: place that pairs them, so a target cannot exist with a name that no
#: protocol declares.
_OLAP_TARGETS: Dict[str, Tuple[str, str]] = {
    "partition_order": (
        "ClickHouseOLAPPartitionOrderSuggestionSupport",
        "suggest_olap_partition_order",
    ),
    "mutation_cost": (
        "ClickHouseOLAPMutationCostSuggestionSupport",
        "suggest_olap_mutation_cost",
    ),
    "null_cardinality": (
        "ClickHouseOLAPNullCardinalitySuggestionSupport",
        "suggest_olap_null_cardinality",
    ),
    "settings": (
        "ClickHouseOLAPSettingsSuggestionSupport",
        "suggest_olap_settings",
    ),
    "batch_insert": (
        "ClickHouseOLAPBatchInsertSuggestionSupport",
        "suggest_olap_batch_insert",
    ),
    "final_consistency": (
        "ClickHouseOLAPFinalConsistencySuggestionSupport",
        "suggest_olap_final_consistency",
    ),
    "fail_fast": (
        "ClickHouseOLAPFailFastSuggestionSupport",
        "suggest_olap_fail_fast",
    ),
    "materialized_view": (
        "ClickHouseOLAPMaterializedViewSuggestionSupport",
        "suggest_olap_materialized_view",
    ),
}

#: The public view of the registry: the ids, in the order they are documented.
OLAP_SUGGESTION_TARGETS: Tuple[str, ...] = tuple(_OLAP_TARGETS)


def suggest_olap(
    dialect: "SQLDialectBase", target: str, request: "OLAPAdviceRequest"
) -> Optional["OLAPAdvice"]:
    """Ask *dialect* for one OLAP advice, or ``None`` when it has no such target.

    Gated exactly the way the core gates every optional protocol: the dialect
    must *be* the protocol, and a dialect that is not is skipped rather than
    asked. That is what keeps a caller's one code path working across
    backends that implement different subsets.
    """
    entry = _OLAP_TARGETS.get(target)
    if entry is None:
        raise ValueError(
            f"unknown OLAP advice target {target!r}; known: {', '.join(OLAP_SUGGESTION_TARGETS)}"
        )
    protocol_name, method_name = entry
    import rhosocial.activerecord.backend.impl.clickhouse.suggestion as _pkg

    protocol = getattr(_pkg, protocol_name, None)
    if protocol is None or not isinstance(dialect, protocol):
        return None
    method = getattr(dialect, method_name, None)
    if method is None:
        return None
    return method(request)