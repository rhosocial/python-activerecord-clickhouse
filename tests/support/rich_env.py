# tests/support/rich_env.py
"""Marks that split the CLI suite by the optional ``rich`` dependency.

``rich`` is optional: when it is installed the commands render through it, and
when it is absent they fall back to JSON/CSV/TSV text. The two environments
answer different questions, so the suite is split rather than made
environment-dependent:

- ``no_rich``: content tests. They assert what the command says -- JSON keys,
  field values, column text -- which is the no-rich deliverable. They skip
  while rich is installed, and carry the full content coverage when it is not.
- ``requires_rich``: rendering smoke tests. They assert only that a rich
  render happened (styled output, a table or box-drawing characters), never
  what it says. They skip while rich is absent.

Neither mark belongs on a module that also owns the other side's tests.
"""

import pytest

from rhosocial.activerecord.backend.impl.clickhouse.cli.output import RICH_AVAILABLE

try:
    from rhosocial.activerecord.backend.output_rich import RichOutputProvider
except ImportError:  # rich is optional; without it the CLI falls back to JSON
    RichOutputProvider = None

no_rich = pytest.mark.skipif(
    RICH_AVAILABLE,
    reason="rich renders a table here; the content is asserted in the no-rich run",
)

requires_rich = pytest.mark.skipif(
    RichOutputProvider is None,
    reason="rich is not installed, so the rich provider does not exist",
)
