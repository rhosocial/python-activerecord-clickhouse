# Command Line: Inspecting Dialect Support

The ClickHouse backend ships a CLI for answering, without writing code, what this
dialect answers and where it differs from the shared vocabulary — and, once connected,
what the server's own catalogue actually holds.

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse --help
```

Subcommands: `info`, `query`, `introspect`, `status`, `partition`,
`named-expression`, `named-procedure`, `named-procedure-graph`,
`named-migration`, `named-connection`.

The `partition` group covers partition maintenance, including the CREATE-time
partition clause and the DROP TABLE plan; its verbs and exit codes are in
[CLI usage](cli/README.md#partition).

## `info`: no database needed

`info` builds the dialect class and connects to nothing — unless you name a database,
in which case it connects and adapts first:

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse info
python -m rhosocial.activerecord.backend.impl.clickhouse info -v
python -m rhosocial.activerecord.backend.impl.clickhouse info -vv
python -m rhosocial.activerecord.backend.impl.clickhouse info -o json
```

This is the entry point for "what does the framework believe this engine can do".
It answers the **capability surface**, not "what the server currently has".

Offline, the class answers with a simulated version: 25.8.0, the oldest maintained
LTS, unless `--version` says otherwise. That is deliberate — gates for newer releases
stay off, so the output is the conservative answer rather than the newest one.

### Reading the output

The command ends with a section like this:

```text
Capability Groups (support degree):
  97 groups (45 generic, 52 specific); 1062 members:
  464 reuse, 215 override, 383 proprietary; 598 answers differ from the shared vocabulary

  Shared vocabulary (generic layer)
    ddl_column                           66 members  (66 reuse)  yes=0 no=0
    qualify_clause                        1 members  (1 reuse)  yes=0 no=0
    ...
  This backend's own vocabulary (specific layer)
    ddl_column                            8 members  (6 override, 2 proprietary)  yes=3 no=1
    qualify_clause                        1 members  (1 override)  yes=1 no=0
    types                               126 members  (126 proprietary)  yes=63 no=0
    ...
```

The four counts are **provenance**, not switch values:

| Word | Means |
|------|-------|
| `reuse` | generic's implementation is in force |
| `override` | this backend replaced generic's |
| `proprietary` | vocabulary generic never declared — this engine's own |
| `absent` | nothing declares it |

Switches get their own tally, `yes=… no=…`. An `unresolved=…` entry means that probe
raised — usually an insufficient server version or a missing compile-time extension,
and **not** a refusal.

No group here reports `absent`: every group this backend declares answers every
member it holds, so the four provenance words read `reuse`, `override` and
`proprietary`, and `absent` stays at zero.

On this dialect nothing raises: all 97 groups report `unresolved=0`, both offline at
the simulated 25.8.0 and against the connected server. Every version gate here goes
through `version_at_least()`, which answers `False` instead of throwing — so an
offline answer is a conservative "no", not an unresolved probe.

`-v` appends the difference list, member by member. Here every entry is a
`clickhouse:` group: the 598 members of the specific layer are all distinct from the
shared vocabulary, while the generic layer's 464 members are all `reuse`, so nothing
appears under `generic:`. That is 52 entries, one per specific group.

### The worked example: two groups from a recent refactor

`clickhouse:qualify_clause` is its own domain, because a query clause that answers
`supports_qualify_clause` is not a temporal-table fact:

```text
  This backend's own vocabulary (specific layer)
    qualify_clause                         1 members  (1 override)  yes=1 no=0
  Shared vocabulary (generic layer)
    qualify_clause                         1 members  (1 reuse)  yes=0 no=0
```

One member each: generic holds the clause formatter (`format_qualify_clause`), this
backend holds the switch, answered `True`. Before the answer moved into
`mixins/qualify_clause.py` it lived in `mixins/temporal.py` and was therefore grouped
as `clickhouse:temporal`, borrowing the generic `TemporalTableMixin`'s group name for
a clause it has nothing to do with. `generic:temporal` now holds two members —
`format_temporal_options_expression` and `supports_temporal_tables` — and no QUALIFY
switch.

`clickhouse:ddl_column` holds the column-action probes — the same name as the generic
group, 8 members against the shared 66, and all eight answered by one mixin:

```text
    ddl_column                             8 members  (6 override, 2 proprietary)  yes=3 no=1
        format_add_column_action                 -            override   <- ClickHouseDDLColumnMixin
        supports_add_column_if_not_exists        True         override   <- ClickHouseDDLColumnMixin
        supports_drop_column_if_exists           True         override   <- ClickHouseDDLColumnMixin
        supports_drop_constraint_if_exists       True         override   <- ClickHouseDDLColumnMixin
        supports_generated_columns               False        proprietary <- ClickHouseDDLColumnMixin
        ...
```

This group is the one that used to answer wrongly. `ClickHouseDDLColumnMixin` was listed after
core's `TableMixin`, which also answers those three `supports_*_if_*` probes, so C3's
earlier-base rule made all three resolve to core's `False` — an engine reported as
refusing clauses it parses. The mixin now sits at MRO position 81, ahead of
`TableMixin` at 82, and the three answers are `True`. The generic 66 members stay with
core's `DDLColumnMixin` (all `reuse`); the backend's own 8 live in its own group.

### `-vv`: the diagnostic view

`-vv` adds a line per member with the **answer, the provenance, and the class whose
declaration is in force**:

```text
    ddl_column                             8 members  (6 override, 2 proprietary)  yes=3 no=1
        format_add_column_action                 -            override   <- ClickHouseDDLColumnMixin
        ...
        supports_generated_columns               False        proprietary <- ClickHouseDDLColumnMixin
    qualify_clause                         1 members  (1 override)  yes=1 no=0
        supports_qualify_clause                  True         override   <- ClickHouseQualifyClauseMixin
    dialect                              27 members  (8 override, 19 proprietary)  yes=5 no=2
        format_identifier                        -            override   <- ClickHouseDialect
        ...
        supports_alter_column_default            True         override   <- ClickHouseDialect
```

The column after `<-` is the one worth reading:

- provider is a **domain mixin** → normal; the answer belongs to the domain it is
  about. `ddl_column` and `qualify_clause` above are this shape.
- provider is the **dialect class itself** → the answer was written in the composition
  skeleton, which is not a capability domain. Here the rows are the `dialect` group:
  seven capability switches and `format_identifier` are declared on
  `ClickHouseDialect`, so they appear under `clickhouse:dialect` and nowhere else. A
  group usually disappears from the resolved surface when that happens.
- a switch shows `unresolved(…)` → it depends on the server, and must not be read as a
  refusal. None does here; see above.

### `-o json`

The same structure appears under the `capability_surface` key, alongside `totals`,
`groups`, `differences`, `generic_groups`, `specific_groups`, `dialect_class` and
`target`. One group, verbatim:

```json
"clickhouse:ddl_column": {
  "layer": "specific",
  "members": 8,
  "reuse": 0,
  "override": 6,
  "proprietary": 2,
  "absent": 0,
  "switches": { "yes": 3, "no": 1, "unresolved": 0 }
}
```

Per-member detail is **not** carried by default — it repeats a fully-qualified class
name per member and dominates the payload — and is present only at `-vv`, under a
`member_detail` key:

```json
"format_add_column_action": {
  "role": "formatter",
  "value": null,
  "support": "override",
  "provider": "rhosocial.activerecord.backend.impl.clickhouse.mixins.ddl_column.ClickHouseDDLColumnMixin",
  "signature": "(expr) -> typing.Tuple[str, tuple]",
  "error": null
}
```

Measured on this dialect: the surface alone is 39,800 bytes as a summary and 314,700
bytes with member detail; the whole `info` payload grows from 71,625 to 492,840 bytes.

## `rich` is optional

With it installed the same command renders a table; without it, `info` prints JSON at
every verbosity — the summary at `-v`, and at `-vv` the same JSON that carries the
member detail. Both are correct outcomes rather than a degradation:

```bash
pip install rich          # if you want the table
```

This page's table excerpts were produced with `rich` installed in this worktree's
environment. With `rich` unavailable the command is still correct: we measured
`info -vv` printing 492,840 bytes of JSON instead, the same surface with the same
member detail. The CI job installs `rich` only for its `Rich rendering smoke` step,
which runs the style-only tests, so both renderings stay exercised.

When calling the CLI from a script, do not depend on the format — ask with `-o json`.

## After connecting: `status` and `introspect`

`info` reports what the **dialect class** answers. To learn what **this server** does,
connect first.

### `status`: the server's live configuration and state

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse status --host 127.0.0.1 \
  --port 8123 --user root --password password --database docs_demo
```

The optional positional is the status type: `all` (the default), `config`,
`performance`, `connections`, `storage`, `databases`, `users`. `-o` chooses
`table`/`json`/`csv`/`tsv`; `-v` adds the extra columns (descriptions and readonly
flags, units, table and view counts); `--rich-ascii` switches table borders to ASCII.
`--database` is required here — without it the command exits 1.

`all` returns one overview object whose keys are the live families:
`server_name`, `server_version`, `server_vendor`, `session`, `configuration`,
`performance`, `connections`, `storage`, `databases`, `users`, `processes`,
`extensions`, `extra`. Measured against ClickHouse 26.7: `server_version` `26.7.38.18`,
74 configuration rows, 134 performance metrics, `connections.max_connections` 4096, 5
databases, 2 users.

`config` reads a fixed list of configuration parameters, one record each: it asks
`system.settings` for what a session or query can change and `system.server_settings`
for the `config.xml` values, and `extra.source` says which answered. Here all ten rows
came from `system.settings` (trimmed to the stable fields; each record also carries
`description`, `unit` and `default_value`):

```json
[
  {
    "name": "max_parser_depth",
    "value": 1000,
    "category": "configuration",
    "is_readonly": false,
    "is_dynamic": true,
    "extra": { "source": "system.settings", "type": "UInt64", "changed": false }
  }
]
```

### `introspect`: the catalogue

With `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT`, `CLICKHOUSE_DATABASE`, `CLICKHOUSE_USER` and
`CLICKHOUSE_PASSWORD` exported, the catalogue commands need no connection flags:

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse introspect tables -o json
python -m rhosocial.activerecord.backend.impl.clickhouse introspect views -o json
python -m rhosocial.activerecord.backend.impl.clickhouse introspect columns orders -o json
python -m rhosocial.activerecord.backend.impl.clickhouse introspect indexes orders -o json
python -m rhosocial.activerecord.backend.impl.clickhouse introspect table-engine orders -o json
python -m rhosocial.activerecord.backend.impl.clickhouse introspect partitions events -o json
```

This reads the catalogue: which tables, columns, indexes, views and partitions really
exist. It is a different question from the capability surface — the surface says
"which statements can I render", introspection says "what the database actually holds".

ClickHouse-specific structures are separate types rather than extra columns. `tables`
answers for the whole database and refuses a name (the record is trimmed here to the
fields under discussion):

```json
[
  {
    "name": "events",
    "schema": "docs_demo",
    "table_type": "BASE_TABLE",
    "row_count": 2,
    "size_bytes": 1098,
    "columns": [],
    "indexes": [],
    "foreign_keys": [],
    "extra": { "engine": "MergeTree" }
  }
]
```

`table-engine` carries the storage model — engine, sorting key, partition key, TTL and
storage policy (trimmed; the record also carries `comment` and `is_temporary`):

```json
[
  {
    "table_name": "events",
    "database": "docs_demo",
    "engine": "MergeTree",
    "sorting_key": "kind, ts",
    "primary_key": "kind, ts",
    "partition_key": "toYYYYMM(ts)",
    "sampling_key": "",
    "total_rows": 2,
    "total_bytes": 1098,
    "engine_full": "MergeTree PARTITION BY toYYYYMM(ts) ORDER BY (kind, ts) SETTINGS index_granularity = 8192",
    "ttl": null,
    "storage_policy": "default"
  }
]
```

`partitions` reports the partition scheme and the parts that exist, one bound per
partition, read from `system.parts` (bounds trimmed to name, row count and size):

```json
[
  {
    "scheme": "expression",
    "key_expression": "toYYYYMM(ts)",
    "key_columns": [],
    "bounds": [
      { "name": "202601", "row_count": 1, "size_bytes": 549 },
      { "name": "202602", "row_count": 1, "size_bytes": 549 }
    ]
  }
]
```

There are twenty-one types in all. Each is gated on a dialect switch, and a connected
server that answers `False` is refused with exit 2 instead of an empty list. Sixteen
answer `True` here; the five that answer `False` are `unused-indexes`, `table-stats`,
`runtime`, `index-stats` and `dependencies`, because ClickHouse has no statistics
collector and no dependency graph. DDL extraction is not offered at all, and
`foreign-keys` / `triggers` are absent from the vocabulary rather than refused. The
families behind these types, their sources and their traps are described in
[Database introspection](introspection/README.md).

### The version changes the answers

After connecting, the backend runs `introspect_and_adapt()`, writing the server's real
version into the dialect. Only then do `supports_*()` answers reflect **that server**
rather than the class's defaults. `info` does the same when you give it a `--database`.

The change is visible. Offline `info` answered at 25.8.0; the same command with a
`--database` against ClickHouse 26.7.38 flips exactly two switches:

| Group | Member | Offline | Connected |
|-------|--------|---------|-----------|
| `clickhouse:explain` | `supports_explain_analyze` | `False` | `True` |
| `clickhouse:json` | `supports_json_merge_patch` | `False` | `True` |

Both are version gates — 26.7.0 for `EXPLAIN ANALYZE`, 26.0.0 for the JSON merge patch
— so the conservative offline answer is the right one until a server confirms it.

To decide whether a version-gated feature is usable, the order matters: connect, adapt,
then ask.

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse status --host ... --user ...
python -m rhosocial.activerecord.backend.impl.clickhouse info -vv --database ... --host ... --user ...
```

A probe that reads `unresolved(…)` offline usually becomes a definite yes or no once
connected, because adaptation supplies the version the gate needs. This backend rarely
produces one: its gates answer `False` instead of raising, so the offline cost is a
conservative "no" rather than an unresolved entry.

## The same implementation, from code

The CLI and your code use one kernel:

```python
from rhosocial.activerecord.backend.dialect import describe_dialect
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect

surface = describe_dialect(ClickHouseDialect())                               # summary
detailed = describe_dialect(ClickHouseDialect(), include_member_detail=True)  # diagnostic
```

`describe_dialect` needs only the dialect class, never a connection — the same reason
`info` works offline. Adding member detail is opt-in, which is why the CLI requests it
only at `-vv`.

## See also

- **[Capability boundaries & fail-fast](introduction/capability_boundaries.md)** — what
  this backend refuses, and why refusal is not the same as absence
- **[Unsupported features](capabilities/unsupported.md)** — the statements this engine
  will not render, and what to use instead
- **[Database introspection](introspection/README.md)** — the catalogue families behind
  the `introspect` types
- **[CLI usage](cli/README.md)** — connection flags and the other subcommands
- **[The Generic and Specific Layers](https://github.com/Rhosocial/python-activerecord/blob/main/docs/en_US/backend/capability-surface.md)**
  — groups, provenance states and composition strategies
