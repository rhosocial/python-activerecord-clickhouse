# src/rhosocial/activerecord/backend/impl/clickhouse/cli/explain.py
"""explain subcommand - ClickHouse adapter for the shared backend CLI.

The shared ``rhosocial.activerecord.backend.cli.explain`` owns the command,
input modes, explainability checks and exit codes. This module supplies the
ClickHouse connection flags and backend factories.
"""

from __future__ import annotations

import argparse
from typing import Any

from rhosocial.activerecord.backend.cli import explain as explain_cli
from rhosocial.activerecord.backend.impl.clickhouse.backend import ClickHouseBackend
from rhosocial.activerecord.backend.impl.clickhouse.backend.async_backend import (
    AsyncClickHouseBackend,
)

from .connection import add_connection_args, resolve_connection_config_from_args

__all__ = ["ClickHouseExplainCliAdapter", "create_parser", "handle"]


class ClickHouseExplainCliAdapter:
    """ClickHouse's half of the shared explain command.

    clickhouse-connect is synchronous-only, so the adapter declares async
    unsupported and the shared command refuses ``--async`` with the refused
    exit code instead of constructing the placeholder.
    """

    async_supported = False
    async_unavailable_message = (
        "--async is not supported by the ClickHouse backend. "
        "clickhouse-connect is a synchronous-only library."
    )

    def add_connection_args(self, parser: argparse.ArgumentParser) -> None:
        """Add the ClickHouse connection flags to *parser*."""
        add_connection_args(parser)

    def open_sync_backend(self, args: argparse.Namespace) -> Any:
        """Return an unconnected ClickHouse backend for *args*."""
        return ClickHouseBackend(
            connection_config=resolve_connection_config_from_args(args)
        )

    def open_async_backend(self, args: argparse.Namespace) -> Any:
        """Return the asynchronous placeholder (unused; async is declared off)."""
        return AsyncClickHouseBackend(
            connection_config=resolve_connection_config_from_args(args)
        )


_ADAPTER = ClickHouseExplainCliAdapter()


def create_parser(subparsers):
    """Register the shared ``explain`` command with the ClickHouse adapter."""
    return explain_cli.register(subparsers, _ADAPTER)


def handle(args):
    """Run one ``explain`` command and translate its exit code to the shell."""
    explain_cli.run_or_exit(args, _ADAPTER)
