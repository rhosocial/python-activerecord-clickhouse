# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/cli/test_info_offline.py
"""Offline contract for ClickHouse's ``info`` CLI adapter.

The section vocabulary, rendering and exit codes belong to the shared
``rhosocial.activerecord.backend.cli.info`` module; this module asserts what
ClickHouse supplies to it: the identity card, the simulated dialect and its
version override, the capability family layout, the vendor protocols, the
partition payload, and the grouped suggestions. Every backend boundary is a
fake, so no server or socket is involved.
"""

import argparse
import io
import json

import pytest

from rhosocial.activerecord.backend.cli import info as info_cli
from rhosocial.activerecord.backend.cli import partition as partition_cli
from rhosocial.activerecord.backend.dialect.capabilities import suggestion_protocols
from rhosocial.activerecord.backend.impl.clickhouse.cli import info as info_mod
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


def _parser():
    root = argparse.ArgumentParser()
    sub = root.add_subparsers(dest="command")
    info_mod.create_parser(sub)
    return root


def _run(argv):
    args = _parser().parse_args(["info", *argv])
    out = io.StringIO()
    code = info_cli.run(args, info_mod.ADAPTER, out=out)
    return code, out.getvalue()


def _json(argv):
    code, output = _run([*argv, "-o", "json"])
    assert code == info_cli.EXIT_ACTION
    return json.loads(output)


class TestInfoParser:
    def test_defaults(self):
        args = _parser().parse_args(["info"])
        assert args.format == "table"
        assert args.verbose == 0
        assert args.version is None
        assert args.port == 8123
        assert args.is_async is False
        assert args.named_connection is None
        assert args.sections == []
        assert args.all_sections is False

    @pytest.mark.parametrize("fmt", ["table", "json"])
    def test_output_choices(self, fmt):
        assert _parser().parse_args(["info", "-o", fmt]).format == fmt

    @pytest.mark.parametrize("fmt", ["csv", "tsv", "xml"])
    def test_output_rejects_unsupported(self, fmt):
        with pytest.raises(SystemExit):
            _parser().parse_args(["info", "-o", fmt])

    def test_verbosity_is_counted(self):
        assert _parser().parse_args(["info", "-vv"]).verbose == 2

    def test_version_override(self):
        assert _parser().parse_args(["info", "--version", "26.7.1"]).version == "26.7.1"

    @pytest.mark.parametrize("mode", ["auto", "require", "verify-ca", "verify-full", "disabled"])
    def test_ssl_choices(self, mode):
        assert _parser().parse_args(["info", "--ssl", mode]).ssl == mode

    def test_connection_flags(self):
        args = _parser().parse_args(
            ["info", "--host", "h", "--port", "9000", "--database", "d", "--user", "u"]
        )
        assert (args.host, args.port, args.database, args.user) == ("h", 9000, "d", "u")

    @pytest.mark.parametrize("argv", (["bogus"], ["--bogus"]))
    def test_unknown_section_or_flag_exits_two(self, argv):
        with pytest.raises(SystemExit) as excinfo:
            _parser().parse_args(["info", *argv])
        assert excinfo.value.code == 2


class TestIdentityCard:
    def test_card_is_short_and_identifies_the_backend(self):
        code, output = _run([])
        assert code == info_cli.EXIT_ACTION
        lines = [line for line in output.splitlines() if line.strip()]
        assert len(lines) <= 10
        for label in (
            "backend:",
            "dialect:",
            "version:",
            "connection:",
            "protocol families:",
            "capability groups:",
            "partition:",
        ):
            assert label in output

    def test_card_reports_the_simulated_default(self):
        card = _json([])
        assert set(card) == {"backend", "dialect", "version", "connection", "counts", "partition"}
        assert card["backend"] == "ClickHouse"
        assert card["version"] == {
            "version": "25.8.0",
            "tuple": [25, 8, 0],
            "source": "simulated",
        }
        assert card["connection"]["target"] == "localhost:8123"
        assert card["connection"]["connected"] is False

    def test_card_counts_match_the_adapter(self):
        card = _json([])
        families = len(info_mod.ADAPTER.protocol_families()) + (
            1 if info_mod.ADAPTER.vendor_protocols() else 0
        )
        assert card["counts"]["protocol_families"] == families
        partition = _json(["partition"])["partition"]
        assert card["partition"]["operations"] == len(partition["operations"])
        assert card["partition"]["implemented"] == sum(
            1 for row in partition["operations"] if row["implemented"]
        )


class TestSections:
    @pytest.mark.parametrize("section", info_cli.SECTIONS)
    def test_each_section_prints_something(self, section):
        code, output = _run([section])
        assert code == info_cli.EXIT_ACTION
        assert output.strip()

    def test_version_section_reports_tuple_and_source(self):
        section = _json(["version"])["version"]
        assert section["source"] == "simulated"
        assert len(section["tuple"]) == 3
        assert section["version"] == ".".join(str(part) for part in section["tuple"])

    def test_version_flag_simulates_a_server_version(self):
        section = _json(["version", "--version", "26.7.1"])["version"]
        assert section == {"version": "26.7.1", "tuple": [26, 7, 1], "source": "simulated"}

    def test_version_flag_changes_dialect_capabilities(self):
        old = _json(["protocols", "--version", "24.1.0"])["protocols"]["families"]
        new = _json(["protocols", "--version", "26.7.0"])["protocols"]["families"]
        assert old != new

    def test_connection_section_reports_the_target_without_secrets(self):
        connection = _json(["connection", "--password", "Password123!"])["connection"]
        assert connection["target"] == "localhost:8123"
        assert connection["connected"] is False
        assert "password" not in connection
        assert "password123" not in json.dumps(connection).lower()

    def test_json_envelope_holds_only_the_requested_sections(self):
        payload = _json(["connection", "version"])
        assert list(payload) == ["version", "connection"]

    @pytest.mark.parametrize("argv", (["all"], ["--all"]))
    def test_all_expands_to_every_section(self, argv):
        assert list(_json(argv)) == list(info_cli.SECTIONS)


class TestCapabilities:
    def test_a_group_can_be_selected(self):
        full = _json(["capabilities"])["capabilities"]
        group = next(iter(full["groups"]))
        selected = _json(["capabilities", "--group", group])["capabilities"]
        assert list(selected["groups"]) == [group]
        assert selected["missing_groups"] == []
        assert selected["totals"]["groups"] == 1

    def test_an_unknown_group_is_reported_not_dropped(self):
        code, output = _run(["capabilities", "--group", "generic:not-a-group"])
        assert code == info_cli.EXIT_ACTION
        assert "not supported by this backend: group generic:not-a-group" in output

    def test_member_detail_needs_double_verbose(self):
        plain = _json(["capabilities"])["capabilities"]
        detailed = _json(["capabilities", "-vv"])["capabilities"]
        assert all("member_detail" not in stats for stats in plain["groups"].values())
        assert any("member_detail" in stats for stats in detailed["groups"].values())


class TestProtocols:
    def test_a_family_can_be_selected(self):
        full = _json(["protocols"])["protocols"]
        family = next(iter(full["families"]))
        selected = _json(["protocols", "--family", family])["protocols"]
        assert list(selected["families"]) == [family]
        assert selected["missing_families"] == []

    def test_an_unknown_family_is_reported_not_dropped(self):
        code, output = _run(["protocols", "--family", "No Such Family"])
        assert code == info_cli.EXIT_ACTION
        assert "not supported by this backend: family No Such Family" in output

    def test_vendor_protocols_get_their_own_family(self):
        section = _json(["protocols"])["protocols"]
        assert "ClickHouse-specific" in section["families"]
        assert section["families"]["ClickHouse-specific"]

    def test_member_detail_is_hidden_by_default(self):
        plain = _json(["protocols"])["protocols"]
        detailed = _json(["protocols", "-v"])["protocols"]
        plain_entries = [
            entry for family in plain["families"].values() for entry in family.values()
        ]
        detailed_entries = [
            entry for family in detailed["families"].values() for entry in family.values()
        ]
        assert all("methods" not in entry for entry in plain_entries)
        assert any("methods" in entry for entry in detailed_entries)


class TestPartitionAndSuggestions:
    def test_partition_equals_the_partition_cli_payload(self):
        expected = partition_cli._status_payload(ClickHouseDialect((25, 8, 0)))
        assert _json(["partition"])["partition"] == expected

    def test_suggestions_are_grouped_and_explained(self):
        payload = _json(["suggestions"])["suggestions"]
        families = payload["families"]
        counts = payload["counts"]
        assert families
        for category, entries in families.items():
            assert category in info_cli.SUGGESTION_CATEGORY_ORDER
            assert entries
            for entry in entries:
                assert set(entry) == {"protocol", "supported", "explanation"}
                assert entry["explanation"]
                assert "\n" not in entry["explanation"]
            assert counts[category]["total"] == len(entries)
            assert counts[category]["supported"] == sum(
                1 for entry in entries if entry["supported"]
            )

        code, text = _run(["suggestions"])
        assert code == info_cli.EXIT_ACTION
        for category in families:
            assert category + " (" in text

    def test_suggestions_mark_every_protocol_supported_or_not(self):
        """The list is complete: unsupported protocols stay visible, flagged."""
        dialect = ClickHouseDialect((25, 8, 0))
        implemented = {
            protocol.__name__
            for protocol in suggestion_protocols()
            if isinstance(dialect, protocol)
        }
        entries = [
            entry
            for family in _json(["suggestions"])["suggestions"]["families"].values()
            for entry in family
        ]
        listed = {entry["protocol"] for entry in entries}
        marked = {entry["protocol"] for entry in entries if entry["supported"]}
        assert listed == {protocol.__name__ for protocol in suggestion_protocols()}
        assert marked == implemented
        assert any(not entry["supported"] for entry in entries)


class TestConnectionBranches:
    def test_connected_backend_reports_the_live_version(self, monkeypatch):
        class ConnectedBackend:
            instances = []

            def __init__(self, connection_config=None):
                self.config = connection_config
                self._connection = object()
                self.disconnected = False
                type(self).instances.append(self)

            def connect(self):
                pass

            def introspect_and_adapt(self):
                pass

            def get_server_version(self):
                return (26, 7, 1)

            def disconnect(self):
                self.disconnected = True

            @property
            def dialect(self):
                return ClickHouseDialect((26, 7, 1))

        monkeypatch.setattr(info_mod, "ClickHouseBackend", ConnectedBackend)
        payload = _json(["version", "connection", "--database", "mydb"])
        assert payload["version"]["source"] == "adapted"
        assert payload["version"]["version"] == "26.7.1"
        assert payload["connection"]["connected"] is True
        assert ConnectedBackend.instances[-1].disconnected is True

    def test_connection_failure_falls_back_to_the_simulated_dialect(self, monkeypatch):
        class RefusedBackend:
            def __init__(self, connection_config=None):
                pass

            def connect(self):
                raise RuntimeError("refused")

        monkeypatch.setattr(info_mod, "ClickHouseBackend", RefusedBackend)
        payload = _json(["version", "connection", "--database", "mydb"])
        assert payload["version"] == {
            "version": "25.8.0",
            "tuple": [25, 8, 0],
            "source": "simulated",
        }
        assert payload["connection"]["connected"] is False

    def test_offline_backend_never_connects(self):
        args = _parser().parse_args(["info"])
        backend = info_mod.ADAPTER.open_backend(args)
        assert isinstance(backend, info_mod._OfflineBackend)
        assert backend._connection is None
        backend.introspect_and_adapt()
        assert backend.get_server_version() == ()
