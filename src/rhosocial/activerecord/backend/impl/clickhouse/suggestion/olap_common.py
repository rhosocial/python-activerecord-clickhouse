# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/olap_common.py
"""The proprietary OLAP usage-advice family: value shapes and one discovery entry point.

This family answers a different question from the rest of the suggestion
package. The others answer "how does *this backend* spell a thing" -- a
declaration, a clause, an action chain. These answer "how should a **user**
use this engine for this table" -- advice about modelling and query shape,
where the backend is the authority and the caller supplies the facts.

The points are ClickHouse's own: a partition-key shape, a merge-engine choice,
a materialized-view pairing and the cost of an edit are storage-model
decisions another backend would answer differently or not at all. Their
proprietary status is a **difference, not a declaration**: the shared
suggestion surface declares no OLAP protocol, so generic ∩ specific is empty
and this family is the specific-only remainder. Ownership is read from the
module that declares the protocol (``impl.clickhouse``), never stored as a
flag on a registry entry. These points are never consumed by AR core.

The shape follows the same contract as every other suggestion in this package:
frozen value objects, one protocol per target, and a context passed as a
**typed request** rather than a bag of keys. A backend that does not implement
a target is structurally skipped -- :func:`suggest_clickhouse_olap` returns
``None`` and the caller moves on, exactly as the core's ``isinstance`` gating
does.

An advice carries no executable SQL and no SQL text of any kind. Actions name
**constructs** -- a partition key, a sorting key, an engine, a view refresh --
and carry their pieces in separate fields, never a clause or statement string.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Dict, Optional, Tuple

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase

__all__ = [
    "OLAPAdviceAction",
    "OLAPAdviceRequest",
    "OLAPAdvice",
    "OLAPAdviceTarget",
    "OLAP_SUGGESTION_TARGETS",
    "suggest_clickhouse_olap",
]


@dataclass(frozen=True)
class OLAPAdviceAction:
    """One construct the advice asks the caller to use or avoid.

    ``intent`` is ``use`` or ``avoid``. ``kind`` names the *construct itself*
    in this backend's vocabulary -- ``partition_key``, ``sorting_key``,
    ``table_engine``, ``view_refresh``, ``row_at_a_time_update`` -- never a
    clause or a statement. The pieces travel in separate fields
    (``column`` / ``columns`` / ``function`` / ``engine``), so a consumer can
    group actions without parsing prose or SQL.
    """

    intent: str
    kind: str
    column: str = ""
    columns: Tuple[str, ...] = ()
    function: str = ""
    engine: str = ""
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
    """The answer: what to do, why, and the facts that qualify it.

    ``status`` keeps the three states distinct, as every other suggestion
    does: ``advice`` (there is an answer), ``unsupported`` (this backend
    cannot answer for the facts given -- say why), ``no-action`` (the facts
    given need nothing special).

    ``reasons`` justify the advice; ``facts`` are neutral statements about
    how the engine behaves that a caller may need to interpret the answer
    (for example what an ``affected_rows`` count means for a mutation). A
    fact is not a justification and does not change what the advice asks for.

    There is deliberately **no SQL field**. An advice names constructs --
    types, engines, expression nodes the caller can already create -- and a
    string of SQL would be exactly the caller-vouched text the framework
    refuses to carry. Everything an advice asks for is either a typed action
    or a pointer to the node that formats it.
    """

    target: str
    status: str
    summary: str
    reasons: Tuple[str, ...] = ()
    facts: Tuple[str, ...] = ()
    actions: Tuple[OLAPAdviceAction, ...] = ()


@dataclass(frozen=True)
class OLAPAdviceTarget:
    """One point in this backend's proprietary OLAP family.

    The point is proprietary because it exists only here: the shared
    suggestion surface declares no OLAP protocol, so the difference between
    the generic surface and this backend's own surface is exactly this tuple.
    Ownership is inferred from the ``impl.clickhouse`` module that declares
    the protocol, not stored as a field on the entry.

    The entry pairs a target id with the protocol class and method that
    answer it, so a target cannot exist with a name no protocol declares.
    """

    target: str
    protocol: str
    method: str

    def ask(self, dialect: "SQLDialectBase", request: OLAPAdviceRequest) -> Optional[OLAPAdvice]:
        """Ask *dialect* for this target, or return ``None`` when it is absent.

        Gated exactly the way the core gates every optional protocol: the
        dialect must *be* the protocol, and a dialect that is not is skipped
        rather than asked. That is what keeps a caller's one code path working
        across backends that implement different subsets.

        Dispatch goes through :data:`_TARGET_ASKERS`, a declared table of
        typed askers, so the protocol and method are resolved as classes and
        callables rather than by name.
        """
        asker = _TARGET_ASKERS.get(self.target)
        if asker is None:
            return None
        return asker(dialect, request)


def _ask_partition_order(dialect: Any, request: OLAPAdviceRequest) -> Optional[OLAPAdvice]:
    """Ask the partition-order target, or return ``None`` when it is absent."""
    from .olap_partition_order_suggestion import (
        ClickHouseOLAPPartitionOrderSuggestionSupport,
    )

    if not isinstance(dialect, ClickHouseOLAPPartitionOrderSuggestionSupport):
        return None
    method = dialect.suggest_clickhouse_olap_partition_order
    if not callable(method):
        return None
    return method(request)


def _ask_mutation_cost(dialect: Any, request: OLAPAdviceRequest) -> Optional[OLAPAdvice]:
    """Ask the mutation-cost target, or return ``None`` when it is absent."""
    from .olap_mutation_cost_suggestion import (
        ClickHouseOLAPMutationCostSuggestionSupport,
    )

    if not isinstance(dialect, ClickHouseOLAPMutationCostSuggestionSupport):
        return None
    method = dialect.suggest_clickhouse_olap_mutation_cost
    if not callable(method):
        return None
    return method(request)


def _ask_materialized_view(dialect: Any, request: OLAPAdviceRequest) -> Optional[OLAPAdvice]:
    """Ask the materialized-view target, or return ``None`` when it is absent."""
    from .olap_materialized_view_suggestion import (
        ClickHouseOLAPMaterializedViewSuggestionSupport,
    )

    if not isinstance(dialect, ClickHouseOLAPMaterializedViewSuggestionSupport):
        return None
    method = dialect.suggest_clickhouse_olap_materialized_view
    if not callable(method):
        return None
    return method(request)


#: Target id -> the typed asker that resolves it. The entry's ``protocol`` and
#: ``method`` strings stay as documented metadata for consumers; dispatch uses
#: these functions, where the protocol is a class and the method a callable.
_TARGET_ASKERS: Dict[str, Callable[[Any, OLAPAdviceRequest], Optional[OLAPAdvice]]] = {
    "partition_order": _ask_partition_order,
    "mutation_cost": _ask_mutation_cost,
    "materialized_view": _ask_materialized_view,
}


#: The three points this backend owns, in documented order. Membership is the
#: whole classification: each protocol lives in this implementation package
#: and none in the shared suggestion package, so the specific-only remainder
#: of the two surfaces is exactly this family.
OLAP_SUGGESTION_TARGETS: Tuple[OLAPAdviceTarget, ...] = (
    OLAPAdviceTarget(
        target="partition_order",
        protocol="ClickHouseOLAPPartitionOrderSuggestionSupport",
        method="suggest_clickhouse_olap_partition_order",
    ),
    OLAPAdviceTarget(
        target="mutation_cost",
        protocol="ClickHouseOLAPMutationCostSuggestionSupport",
        method="suggest_clickhouse_olap_mutation_cost",
    ),
    OLAPAdviceTarget(
        target="materialized_view",
        protocol="ClickHouseOLAPMaterializedViewSuggestionSupport",
        method="suggest_clickhouse_olap_materialized_view",
    ),
)

#: target id -> registry entry, so the dispatcher indexes without scanning.
_OLAP_TARGET_BY_ID: Dict[str, OLAPAdviceTarget] = {
    entry.target: entry for entry in OLAP_SUGGESTION_TARGETS
}


def suggest_clickhouse_olap(
    dialect: "SQLDialectBase", target: str, request: "OLAPAdviceRequest"
) -> Optional["OLAPAdvice"]:
    """Ask *dialect* for one OLAP advice, or ``None`` when it has no such target.

    The structural skip itself lives in :meth:`OLAPAdviceTarget.ask`, so this
    dispatcher only resolves the target id and delegates: an id no registry
    entry names is a caller error and raises, rather than turning into a
    silent absence.
    """
    entry = _OLAP_TARGET_BY_ID.get(target)
    if entry is None:
        known = ", ".join(target_entry.target for target_entry in OLAP_SUGGESTION_TARGETS)
        raise ValueError(f"unknown OLAP advice target {target!r}; known: {known}")
    return entry.ask(dialect, request)
