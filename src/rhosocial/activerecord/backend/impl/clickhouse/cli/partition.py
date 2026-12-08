# src/rhosocial/activerecord/backend/impl/clickhouse/cli/partition.py
"""ClickHouse's adapter for the shared backend ``partition`` command.

The vocabulary, request construction, rendering and exit codes live in
:mod:`rhosocial.activerecord.backend.cli.partition`; this module supplies the
ClickHouse answers: connection flags from :mod:`.connection`, a
``ClickHouseBackend`` factory, a ``Table`` resolver and the partition-id
reader, plus ClickHouse-only verbs for the maintenance statements that have no
word in the shared operation vocabulary -- ``freeze``, ``unfreeze``,
``clear-in-partition``, ``optimize-final`` and ``replace``.

ClickHouse has one namespace level -- the database, which a ``Table`` carries
in ``catalog_name`` -- and addresses an existing partition by the server-assigned
``system.parts.partition_id`` rather than by a name declared in the table's
DDL. That is why ``--name`` is a partition id here, and why a bare
``--definition`` token is read as one: the suggestion layer's retention answer
consumes an explicit id list.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Optional, TextIO

from rhosocial.activerecord.backend.cli import partition as partition_cli
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    PartitionDefinitionExpression,
)

from ..expression import (
    ClickHouseClearInPartitionStatement,
    ClickHouseFreezePartitionStatement,
    ClickHouseOptimizePartitionStatement,
    ClickHouseReplacePartitionStatement,
    ClickHouseUnfreezePartitionStatement,
)
from .connection import add_connection_args, create_backend

__all__ = [
    "ADAPTER",
    "ClickHousePartitionCliAdapter",
    "create_parser",
    "handle",
]


class _UsageError(ValueError):
    """A command-line value this backend cannot turn into an expression."""


class ClickHousePartitionCliAdapter:
    """What the shared partition command needs from the ClickHouse backend."""

    def add_connection_args(self, parser: argparse.ArgumentParser) -> None:
        """Add ClickHouse connection flags to *parser*."""
        add_connection_args(parser)

    def open_backend(self, args: argparse.Namespace) -> Any:
        """Return a connected, introspected ClickHouse backend for *args*."""
        if getattr(args, "is_async", False):
            raise _UsageError("the partition command is synchronous; drop --async")
        return create_backend(args)

    def resolve_table(self, backend: Any, args: argparse.Namespace) -> Table:
        """Return the ``Table`` named by ``--table``/``--catalog``.

        ClickHouse has exactly one namespace level -- the database, carried in
        the ``catalog_name`` slot -- so ``--schema`` is refused by name instead
        of being silently reinterpreted. A dotted ``--table`` is split into
        database and table, matching the qualified name a user already writes
        in SQL.
        """
        if getattr(args, "schema", None):
            raise _UsageError(
                "ClickHouse has no schema level: pass --catalog (the database) instead of --schema"
            )
        catalog = getattr(args, "catalog", None)
        name = args.table
        if catalog is None and "." in name:
            catalog, _, name = name.partition(".")
        return Table(backend.dialect, name, catalog_name=catalog)

    def state_schema(self, table):
        """ClickHouse's database is the catalog slot the introspector calls schema."""
        return getattr(table, "catalog_name", None) or getattr(table, "schema_name", None)

    def make_definition(self, dialect: Any, text: str) -> Any:
        """Read one ``--definition``/``--target`` argument.

        A bare token is a partition id (a string), which is the shape the
        retention suggestion consumes. ``NAME=VALUE`` is an inline boundary
        definition: ClickHouse has none, so it becomes the shared
        :class:`PartitionDefinitionExpression`, which this dialect refuses to
        render by name rather than this adapter inventing a ClickHouse node
        for a concept the engine does not have.
        """
        word = text.strip()
        if not word:
            raise _UsageError("empty partition definition")
        name, separator, raw = word.partition("=")
        if not separator:
            return word
        if not name.strip() or not raw.strip():
            raise _UsageError(f"partition definition {text!r} is not NAME=VALUE")
        return PartitionDefinitionExpression(dialect, name.strip(), less_than=[raw.strip()])

    def make_subpartition(self, dialect: Any, text: str) -> None:
        """ClickHouse partitions one level only, so there is nothing to build."""
        raise _UsageError("ClickHouse does not declare subpartitions")


#: One adapter instance serves the parser and every invocation.
ADAPTER = ClickHousePartitionCliAdapter()


# ---------------------------------------------------------------------------
# The shared group plus ClickHouse-only verbs
# ---------------------------------------------------------------------------


def _add_table_args(parser: argparse.ArgumentParser) -> None:
    """Add the table flags the shared command also accepts."""
    parser.add_argument("--table", required=True, help="Table name, optionally qualified")
    parser.add_argument("--schema", default=None, help="Schema override (refused by ClickHouse)")
    parser.add_argument("--catalog", default=None, help="Database override")


def _add_output_args(parser: argparse.ArgumentParser) -> None:
    """Add the output and confirmation flags the extension verbs share."""
    parser.add_argument("--format", choices=("table", "json"), default="table")
    parser.add_argument("--yes", action="store_true", help="Confirm execution")


def _add_freeze(verbs: Any, adapter: ClickHousePartitionCliAdapter) -> None:
    """Register ``partition freeze``."""
    parser = verbs.add_parser(
        "freeze",
        help="ALTER TABLE ... FREEZE [PARTITION ID] [WITH NAME]",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog="""Examples:
  # Freeze every partition of a table
  %(prog)s --table events

  # Freeze one partition under a named backup, then execute it
  %(prog)s --table events --name 202601 --backup-name before_migration --yes
""",
    )
    _add_table_args(parser)
    parser.add_argument(
        "--name", default=None, help="Partition id to freeze (every partition when omitted)"
    )
    parser.add_argument("--backup-name", default=None, help="Backup name (WITH NAME)")
    _add_output_args(parser)
    adapter.add_connection_args(parser)


def _add_unfreeze(verbs: Any, adapter: ClickHousePartitionCliAdapter) -> None:
    """Register ``partition unfreeze``."""
    parser = verbs.add_parser(
        "unfreeze",
        help="ALTER TABLE ... UNFREEZE [PARTITION ID] WITH NAME",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog="""Examples:
  # Remove a named backup of the whole table
  %(prog)s --table events --backup-name before_migration

  # Remove a named backup of one partition, then execute it
  %(prog)s --table events --name 202601 --backup-name before_migration --yes
""",
    )
    _add_table_args(parser)
    parser.add_argument("--name", default=None, help="Partition id (the whole table when omitted)")
    parser.add_argument("--backup-name", required=True, help="Backup name to remove (WITH NAME)")
    _add_output_args(parser)
    adapter.add_connection_args(parser)


def _add_clear_in_partition(verbs: Any, adapter: ClickHousePartitionCliAdapter) -> None:
    """Register ``partition clear-in-partition``."""
    parser = verbs.add_parser(
        "clear-in-partition",
        help="ALTER TABLE ... CLEAR {COLUMN|INDEX|PROJECTION} ... [IN PARTITION ID]",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog="""Examples:
  # Reset a column inside one partition
  %(prog)s --table events --kind COLUMN --object payload --name 202601

  # Clear a projection across the whole table (IN PARTITION is optional there)
  %(prog)s --table events --kind PROJECTION --object daily_totals

  # Execute after reviewing the SQL
  %(prog)s --table events --kind COLUMN --object payload --name 202601 --yes
""",
    )
    _add_table_args(parser)
    parser.add_argument(
        "--kind",
        required=True,
        type=str.upper,
        choices=("COLUMN", "INDEX", "PROJECTION"),
        help="What is being cleared",
    )
    parser.add_argument(
        "--object",
        required=True,
        dest="object_name",
        help="Column, index or projection name",
    )
    parser.add_argument("--name", default=None, help="Partition id (required for COLUMN and INDEX)")
    _add_output_args(parser)
    adapter.add_connection_args(parser)


def _add_optimize_final(verbs: Any, adapter: ClickHousePartitionCliAdapter) -> None:
    """Register ``partition optimize-final``."""
    parser = verbs.add_parser(
        "optimize-final",
        help="OPTIMIZE TABLE ... [PARTITION ID] [FINAL]",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog="""Examples:
  # Force-merge one partition
  %(prog)s --table events --name 202601

  # Force-merge the whole table without FINAL
  %(prog)s --table events --no-final

  # Execute it
  %(prog)s --table events --name 202601 --yes
""",
    )
    _add_table_args(parser)
    parser.add_argument("--name", default=None, help="Partition id (the whole table when omitted)")
    parser.add_argument(
        "--no-final", action="store_true", help="Omit FINAL (an ordinary scheduled merge)"
    )
    _add_output_args(parser)
    adapter.add_connection_args(parser)


def _add_replace(verbs: Any, adapter: ClickHousePartitionCliAdapter) -> None:
    """Register ``partition replace``."""
    parser = verbs.add_parser(
        "replace",
        help="ALTER TABLE ... REPLACE PARTITION ID ... FROM <source table>",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog="""Examples:
  # Copy one partition over from a staging table
  %(prog)s --table events --name 202601 --source events_staging

  # The source table lives in another database, and is executed
  %(prog)s --table events --name 202601 --source archival.events_2026 --yes
""",
    )
    _add_table_args(parser)
    parser.add_argument("--name", required=True, help="Partition id to replace")
    parser.add_argument("--source", required=True, help="Source table the partition is copied from")
    parser.add_argument(
        "--source-catalog", default=None, help="Source table's database, when not the connected one"
    )
    _add_output_args(parser)
    adapter.add_connection_args(parser)


#: ClickHouse-only verbs, in the order ``partition --help`` lists them.
_EXTRA_VERBS = (
    _add_freeze,
    _add_unfreeze,
    _add_clear_in_partition,
    _add_optimize_final,
    _add_replace,
)

#: The names those registrations create.
_EXTRA_COMMANDS = frozenset(
    {"freeze", "unfreeze", "clear-in-partition", "optimize-final", "replace"}
)


def _register_extra(verbs: Any, adapter: ClickHousePartitionCliAdapter) -> None:
    """Register ClickHouse-only verbs under the shared ``partition`` group."""
    for add_verb in _EXTRA_VERBS:
        add_verb(verbs, adapter)


def create_parser(subparsers: Any) -> None:
    """Register the ``partition`` group and ClickHouse's extension verbs."""
    partition_cli.register(subparsers, ADAPTER, extra=_register_extra)


# ---------------------------------------------------------------------------
# Execution of the ClickHouse-only verbs
# ---------------------------------------------------------------------------


def _table_label(table: Table) -> str:
    """Render a table reference as ``database.table``."""
    parts = [table.catalog_name, table.schema_name, table.name]
    return ".".join(str(part) for part in parts if part)


def _extension_expression(args: argparse.Namespace, dialect: Any, table: Table) -> Any:
    """Build the expression node for one ClickHouse-only verb."""
    schema = table.catalog_name
    command = args.partition_command
    if command == "freeze":
        return ClickHouseFreezePartitionStatement(
            dialect, table.name, args.name, args.backup_name, schema=schema
        )
    if command == "unfreeze":
        return ClickHouseUnfreezePartitionStatement(
            dialect, table.name, args.name, args.backup_name, schema=schema
        )
    if command == "clear-in-partition":
        return ClickHouseClearInPartitionStatement(
            dialect, table.name, args.kind, args.object_name, args.name, schema=schema
        )
    if command == "optimize-final":
        return ClickHouseOptimizePartitionStatement(
            dialect, table.name, args.name, final=not args.no_final, schema=schema
        )
    if command == "replace":
        return ClickHouseReplacePartitionStatement(
            dialect,
            table.name,
            args.name,
            args.source,
            schema=schema,
            source_schema=args.source_catalog,
        )
    raise _UsageError(f"unknown partition command {command!r}")


def _render_extension(
    args: argparse.Namespace,
    backend: Any,
    table: Table,
    expression: Any,
    out: TextIO,
) -> int:
    """Print one extension statement and execute it only when ``--yes`` was given."""
    sql, params = expression.to_sql()
    payload = {
        "operation": args.partition_command,
        "table": _table_label(table),
        "sql": sql,
        "params": list(params),
        "applied": False,
    }
    if args.format != "json":
        print(sql, file=out)
        if params:
            print(f"  params: {tuple(params)}", file=out)
    if not args.yes:
        if args.format == "json":
            print(json.dumps(payload, indent=2), file=out)
        else:
            print("not applied: pass --yes to execute the statement", file=out)
        return partition_cli.EXIT_USAGE
    try:
        backend.execute(sql, params)
    except Exception as error:  # noqa: BLE001 -- reported as the CLI's exit code
        print(f"execution failed: {error}", file=out)
        return partition_cli.EXIT_EXECUTION
    if args.format == "json":
        payload["applied"] = True
        print(json.dumps(payload, indent=2), file=out)
    else:
        print("applied", file=out)
    return partition_cli.EXIT_ACTION


def _run_extension(args: argparse.Namespace, out: Optional[TextIO] = None) -> int:
    """Handle one ClickHouse-only verb on its own connection."""
    if out is None:
        out = sys.stdout
    backend = ADAPTER.open_backend(args)
    try:
        table = ADAPTER.resolve_table(backend, args)
        expression = _extension_expression(args, backend.dialect, table)
        return _render_extension(args, backend, table, expression, out)
    finally:
        backend.disconnect()


def handle(args: argparse.Namespace) -> None:
    """Handle one ``partition`` invocation.

    Shared verbs go through :func:`partition_cli.run`; ClickHouse's extension
    verbs dispatch here because the shared runner does not know them. A
    non-zero exit code is raised so ``__main__`` propagates it.
    """
    try:
        if args.partition_command in _EXTRA_COMMANDS:
            code = _run_extension(args)
        else:
            code = partition_cli.run(args, ADAPTER)
    except _UsageError as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(partition_cli.EXIT_USAGE) from None
    if code:
        raise SystemExit(code)
