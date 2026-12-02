# src/rhosocial/activerecord/backend/impl/clickhouse/cli/info.py
"""info subcommand - Display ClickHouse environment information.

info can optionally connect to a database for version introspection,
falling back to --version flag when no connection is available.
"""

import argparse
import inspect
import json
from typing import Any, Dict, List, Tuple

from rhosocial.activerecord.backend.dialect import capabilities as _cap
from rhosocial.activerecord.backend.dialect.capability_surface import (
    describe_dialect,
    render_support_lines,
)
from rhosocial.activerecord.backend.dialect.protocols import (
    AdvancedGroupingSupport,
    ArraySupport,
    CTESupport,
    ExplainSupport,
    FilterClauseSupport,
    GeneratedColumnSupport,
    GraphSupport,
    ILIKESupport,
    IndexObjectSupport,
    JoinSupport,
    JSONSupport,
    LateralJoinSupport,
    LockingSupport,
    MergeSupport,
    NamespaceSupport,
    OrderedSetAggregationSupport,
    QualifyClauseSupport,
    ReturningSupport,
    RoutineObjectSupport,
    SequenceObjectSupport,
    SetOperationSupport,
    TableObjectSupport,
    TemporalTableSupport,
    TriggerObjectSupport,
    TruncateSupport,
    UpsertSupport,
    ViewObjectSupport,
    WindowFunctionSupport,
)
from rhosocial.activerecord.logging.defaults import get_logger

from rhosocial.activerecord.backend.impl.clickhouse.protocols import (
    ClickHouseJSONFunctionSupport,
    ClickHouseSetTypeSupport,
    ClickHouseSpatialSupport,
    ClickHouseTableSupport,
    ClickHouseTriggerSupport,
)

from .connection import add_connection_args, add_version_arg, resolve_connection_config_from_args
from .output import INFO_OUTPUT_CHOICES, RICH_AVAILABLE, create_provider

logger = get_logger(__name__)

# Groups that are specific to ClickHouse dialect
DIALECT_SPECIFIC_GROUPS = {"ClickHouse-specific"}

# Protocol family groups for display
PROTOCOL_FAMILY_GROUPS: Dict[str, list] = {
    "Query Features": [
        WindowFunctionSupport,
        CTESupport,
        FilterClauseSupport,
        SetOperationSupport,
        AdvancedGroupingSupport,
    ],
    "JOIN Support": [JoinSupport, LateralJoinSupport],
    "Data Types": [JSONSupport, ArraySupport],
    "DML Features": [
        ReturningSupport,
        UpsertSupport,
        MergeSupport,
        OrderedSetAggregationSupport,
    ],
    "Transaction & Locking": [LockingSupport, TemporalTableSupport],
    "Query Analysis": [ExplainSupport, GraphSupport, QualifyClauseSupport],
    "DDL - Table": [TableObjectSupport, TruncateSupport, GeneratedColumnSupport],
    "DDL - View": [ViewObjectSupport],
    "DDL - Namespaces & Index": [NamespaceSupport, IndexObjectSupport],
    "DDL - Sequence & Trigger": [SequenceObjectSupport, TriggerObjectSupport, RoutineObjectSupport],
    "String Matching": [ILIKESupport],
    "ClickHouse-specific": [
        ClickHouseTriggerSupport,
        ClickHouseTableSupport,
        ClickHouseSetTypeSupport,
        ClickHouseJSONFunctionSupport,
        ClickHouseSpatialSupport,
    ],
}

# All support switches are parameterless bools: the only input ``supports_*``
# takes is the dialect instance, so the ``info`` walk calls every one with no
# arguments. A method that still demands one is reported as unsupported rather
# than probed with a guessed vocabulary.


def create_parser(subparsers):
    """Create the info subcommand parser."""
    parser = subparsers.add_parser(
        "info",
        help="Display ClickHouse environment information",
        epilog="""Examples:
  # Show info (uses server-reported version)
  %(prog)s

  # Show info for a specific version
  %(prog)s --version 26.7

  # Show info from actual database connection
  %(prog)s --host localhost --database mydb --user root --password secret

  # Output as JSON
  %(prog)s -o json

  # Detailed protocol support
  %(prog)s -vv
""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Output format (only table and json; info has nested output)
    parser.add_argument(
        "-o",
        "--output",
        choices=INFO_OUTPUT_CHOICES,
        default="table",
        help="Output format (default: table)",
    )

    # Connection arguments (optional; info can work without a database)
    add_connection_args(parser)

    # Version override
    add_version_arg(parser)

    # Verbosity
    parser.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help="Increase verbosity. -v for families, -vv for details.",
    )

    # Rich display options
    parser.add_argument(
        "--rich-ascii",
        action="store_true",
        help="Use ASCII characters for rich table borders.",
    )

    return parser


def handle(args):
    """Handle the info subcommand."""
    create_provider(args.output, ascii_borders=args.rich_ascii)

    # Track whether we're using actual database or defaults
    is_connected = False
    dialect = None
    version_display = None
    server_variables: Dict[str, Any] = {}

    named_conn = vars(args).get("named_connection", None)
    if named_conn or args.database:
        try:
            from rhosocial.activerecord.backend.impl.clickhouse.backend import ClickHouseBackend

            config = resolve_connection_config_from_args(args)
            backend = ClickHouseBackend(connection_config=config)
            backend.connect()
            backend.introspect_and_adapt()

            # Use the adapted dialect from backend
            dialect = backend.dialect
            version_tuple = backend.get_server_version()
            if version_tuple:
                version_display = f"{version_tuple[0]}.{version_tuple[1]}.{version_tuple[2]}"
            is_connected = True

            # Read live server variables through the existing status introspector
            # (system.settings / system.server_settings). This adds no new queries.
            server_variables = _build_server_variables(backend)

            backend.disconnect()
        except Exception as e:
            logger.warning("Could not connect to database for introspection: %s", e)
            logger.warning("Using default values for dialect information.")

    # Create default dialect if not connected
    if dialect is None:
        # Parse version from command line, else fall back to the oldest maintained
        # line. 25.8 is a real ClickHouse LTS release (see
        # docs/en_US/introduction/supported_versions.md) and is the safest floor to
        # simulate: capability gates for anything newer stay off, so the output
        # shows what an older server can do rather than what the newest can. The
        # previous default was (8, 0, 0), a release ClickHouse has never had.
        actual_version = args.version
        if actual_version:
            version = parse_version(actual_version)
        else:
            version = (25, 8, 0)
        from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect

        dialect = ClickHouseDialect(version=version)
        version_display = f"{version[0]}.{version[1]}.{version[2]}"

    # Build capability and suggestion reports through the shared core helper.
    capabilities = _cap.build_capability_report(
        dialect,
        family_groups=PROTOCOL_FAMILY_GROUPS,
        dialect_specific_groups=DIALECT_SPECIFIC_GROUPS,
        verbose=args.verbose,
    )

    info = {
        "database": {
            "type": "clickhouse",
            "version": version_display,
            "version_tuple": list(dialect.version),
            "connected": is_connected,
        },
        "server": {
            "version": version_display or ".".join(map(str, dialect.version)),
            "variables": server_variables,
            "source": (
                "system.settings / system.server_settings (live values via the status introspector)"
                if is_connected
                else "no connection: live values require a database connection (see the status command)"
            ),
            "connected": is_connected,
        },
        "features": {},
        "capabilities": capabilities,
        "suggestions": _cap.build_suggestion_report(dialect, verbose=args.verbose),
        # Group-level support degree and the distance from the shared vocabulary.
        # ``describe_dialect`` resolves the dialect class only, so it needs no
        # connection; ``target`` is derived from the dialect class's module.
        # The per-member view repeats a fully-qualified class name per member
        # and dominates the payload, so it is requested only at -vv; the default
        # JSON stays a summary, and ``render_support_lines`` guards on the detail
        # being present so the diagnostic view still renders at -vv.
        "capability_surface": describe_dialect(
            dialect, include_member_detail=getattr(args, "verbose", 0) >= 2
        ),
        # compatibility alias for one release cycle
        "protocols": capabilities,
    }

    if args.output == "json" or not RICH_AVAILABLE:
        print(json.dumps(info, indent=2))
    else:
        # Use legacy structure for rich display
        info_legacy = {
            "clickhouse": info["database"],
            "protocols": info["protocols"],
            "suggestions": info["suggestions"],
            "capability_surface": info["capability_surface"],
        }
        _display_info_rich(info_legacy, args.verbose, version_display, is_connected)

    return info


# ---------------------------------------------------------------------------
# Internal helper functions
# ---------------------------------------------------------------------------


def get_protocol_support_methods(protocol_class: type) -> List[str]:
    """Get all support check methods from a protocol class.

    Supports both 'supports_*' and 'is_*_available' naming patterns.
    """
    methods = []
    for name, member in inspect.getmembers(protocol_class):
        is_supports = name.startswith("supports_")
        is_available = name.startswith("is_") and name.endswith("_available")
        if callable(member) and (is_supports or is_available):
            methods.append(name)
    return sorted(methods)


def check_protocol_support(dialect, protocol_class: type) -> Dict[str, Any]:
    """Check all support methods for a protocol against the dialect.

    ``supports_*`` is a parameterless switch, so every one is called with no
    arguments. A method that still requires an argument is not a support
    switch; it is reported as unsupported instead of being called with a
    guessed value.

    Returns:
        Dict with method names as keys and bool values.
    """
    results = {}
    methods = get_protocol_support_methods(protocol_class)
    for method_name in methods:
        declared = next(
            (vars(cls)[method_name] for cls in type(dialect).__mro__ if method_name in vars(cls)),
            None,
        )
        if declared is not None:
            try:
                method = declared.__get__(dialect, type(dialect))
                # Check if method requires arguments (beyond self)
                sig = inspect.signature(method)
                params = [
                    p for p in sig.parameters.values() if p.default == inspect.Parameter.empty
                ]
                required_params = [p for p in params if p.name != "self"]

                if len(required_params) == 0:
                    results[method_name] = bool(method())
                else:
                    results[method_name] = False
            except Exception:
                results[method_name] = False
        else:
            results[method_name] = False
    return results


def parse_version(version_str: str) -> Tuple[int, int, int]:
    """Parse version string like '26.7.1' to tuple."""
    parts = version_str.split(".")
    major = int(parts[0]) if len(parts) > 0 else 0
    minor = int(parts[1]) if len(parts) > 1 else 0
    patch = int(parts[2]) if len(parts) > 2 else 0
    return (major, minor, patch)


def _build_server_variables(backend) -> Dict[str, Any]:
    """Read live server variables through the backend's existing status introspector.

    The ClickHouse status introspector reads ``system.settings`` and
    ``system.server_settings``; no new queries are added here. Any failure yields
    an empty mapping so ``info`` still works when the introspector is unavailable.
    """
    variables: Dict[str, Any] = {}
    try:
        from rhosocial.activerecord.backend.introspection.status import StatusCategory

        items = backend.introspector.status.list_configuration(StatusCategory.CONFIGURATION)
        if isinstance(items, (list, tuple)):
            for item in items:
                name = vars(item).get("name", None)
                if name is not None:
                    variables[str(name)] = vars(item).get("value", None)
    except Exception:
        pass
    return variables


def _calculate_protocol_stats(support_methods: Dict[str, Any]) -> Tuple[int, int]:
    """Calculate supported and total counts from support methods.

    Args:
        support_methods: Dict with method names as keys.
            For no-arg methods: bool value.
            For methods with parameters: dict with 'supported', 'total', 'args' keys.

    Returns:
        Tuple of (supported_count, total_count)
    """
    supported_count = 0
    total_count = 0
    for value in support_methods.values():
        if isinstance(value, dict):
            supported_count += value["supported"]
            total_count += value["total"]
        else:
            total_count += 1
            if value:
                supported_count += 1
    return supported_count, total_count


def _build_protocol_info(
    dialect, group_name: str, protocols: List[type], verbose: int
) -> Dict[str, Dict[str, Any]]:
    """Build protocol support information for a single group.

    Args:
        dialect: ClickHouseDialect instance to check against
        group_name: Name of the protocol group
        protocols: List of protocol classes in this group
        verbose: Verbosity level for output detail

    Returns:
        Dict mapping protocol names to their support statistics
    """
    group_info = {}
    for protocol in protocols:
        protocol_name = protocol.__name__
        support_methods = check_protocol_support(dialect, protocol)
        supported_count, total_count = _calculate_protocol_stats(support_methods)

        percentage = round(supported_count / total_count * 100, 1) if total_count > 0 else 0

        if verbose >= 2:
            group_info[protocol_name] = {
                "supported": supported_count,
                "total": total_count,
                "percentage": percentage,
                "methods": support_methods,
            }
        else:
            group_info[protocol_name] = {
                "supported": supported_count,
                "total": total_count,
                "percentage": percentage,
            }
    return group_info


def _get_status_style(pct: float) -> Tuple[str, str]:
    """Get color and symbol based on percentage."""
    if pct == 100:
        return "green", "[OK]"
    elif pct >= 50:
        return "yellow", "[~]"
    elif pct > 0:
        return "red", "[~]"
    else:
        return "red", "[X]"


def _format_method_display(method: str) -> str:
    """Format method name for display."""
    return (
        method.replace("supports_", "")
        .replace("_", " ")
        .replace("is_", "")
        .replace("_available", "")
    )


def _display_method_details(console: Any, method: str, value: Any) -> None:
    """Display detailed method support information."""
    method_display = _format_method_display(method)

    if isinstance(value, dict):
        console.print(f"        [dim]{method_display}:[/dim]")
        for arg, supported in value.get("args", {}).items():
            m_status = "[green][OK][/green]" if supported else "[red][X][/red]"
            console.print(f"            {m_status} {arg}")
    else:
        m_status = "[green][OK][/green]" if value else "[red][X][/red]"
        console.print(f"        {m_status} {method_display}")


def _display_protocol_item(
    console: Any, protocol_name: str, stats: Dict[str, Any], verbose: int
) -> None:
    """Display a single protocol's support information."""
    pct = stats["percentage"]
    color, symbol = _get_status_style(pct)

    bar_len = 20
    filled = int(pct / 100 * bar_len)
    progress_bar = "#" * filled + "-" * (bar_len - filled)

    sup = stats["supported"]
    tot = stats["total"]
    origin = stats.get("origin", "")
    origin_tag = f" [dim][{origin}][/dim]" if origin else ""
    console.print(
        f"    [{color}]{symbol}[/{color}] {protocol_name}{origin_tag}: "
        f"[{color}]{progress_bar}[/{color}] {pct:.0f}% ({sup}/{tot})"
    )

    if verbose >= 2 and "methods" in stats:
        for method, value in stats["methods"].items():
            _display_method_details(console, method, value)


def _display_protocol_group(
    console: Any, group_name: str, protocols: Dict[str, Any], verbose: int
) -> None:
    """Display a protocol group's support information."""
    if group_name in DIALECT_SPECIFIC_GROUPS:
        console.print(
            f"\n  [bold underline]{group_name}:[/bold underline] [dim](dialect-specific)[/dim]"
        )
    else:
        console.print(f"\n  [bold underline]{group_name}:[/bold underline]")

    for protocol_name, stats in protocols.items():
        _display_protocol_item(console, protocol_name, stats, verbose)


def _display_info_rich(info: Dict, verbose: int, version_display: str, is_connected: bool = True):
    """Display info using rich console."""
    from rich.console import Console

    console = Console(force_terminal=True)

    console.print("\n[bold cyan]ClickHouse Environment Information[/bold cyan]\n")

    if is_connected:
        console.print(
            f"[bold]ClickHouse Version:[/bold] {version_display} [dim](from actual connection)[/dim]\n"
        )
    else:
        console.print(
            f"[bold]ClickHouse Version:[/bold] {version_display} "
            f"[yellow](default value - no database connection)[/yellow]\n"
        )

    label = "Detailed" if verbose >= 2 else "Family Overview"
    console.print(f"[bold green]Protocol Support ({label}):[/bold green]")

    for group_name, protocols in info["protocols"].items():
        _display_protocol_group(console, group_name, protocols, verbose)

    # Suggestion support (independent of capability support)
    suggestions = info.get("suggestions", {})
    if suggestions:
        console.print("\n[bold green]Suggestion Support:[/bold green]")
        for proto_name, entry in suggestions.items():
            supported = entry.get("supported", False)
            color = "green" if supported else "red"
            symbol = "[OK]" if supported else "[X]"
            console.print(f"    [{color}]{symbol}[/{color}] {proto_name}")

    # Capability groups and their distance from the shared vocabulary. The layout
    # is the shared definition (``render_support_lines``), not a copy of it, so
    # every backend reports the same columns. Heading lines are styled; alignment
    # body lines are printed literally so their columns survive.
    lines = render_support_lines(info.get("capability_surface") or {}, verbose)
    if lines:
        for line in lines:
            if not line:
                console.print("")
            elif line.startswith(" "):
                console.print(line, markup=False, highlight=False)
            else:
                console.print(f"[bold green]{line}[/bold green]")

    console.print()
