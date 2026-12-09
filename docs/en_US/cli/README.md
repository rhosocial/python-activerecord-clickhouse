# Command-Line Interface

This backend provides a standalone CLI, run via the `python -m` entry point. All subcommands are **measured and working** (the examples below come from actual calls against ClickHouse 26.7).

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse --help
```

## Common arguments

All connection-type subcommands share:

| Argument | Default | Description |
|------|------|------|
| `--host` | `localhost` (env `CLICKHOUSE_HOST`) | ClickHouse host |
| `--port` | **`8123`** (env `CLICKHOUSE_PORT`) | ClickHouse HTTP port |
| `--database` | — (env `CLICKHOUSE_DATABASE`) | database name |
| `--user` | `root` (env `CLICKHOUSE_USER`) | username |
| `--password` | — (env `CLICKHOUSE_PASSWORD`) | password |
| `--ssl` | `auto` | SSL mode: `auto`/`disabled` (HTTP plaintext), `require` (HTTPS no verification), `verify-ca` (HTTPS verify certificate), `verify-full` (HTTPS verify certificate+hostname). See [SSL/TLS configuration](../installation/configuration.md#ssltls). Measured: `require`/`verify-ca`/`verify-full` all work against ClickHouse 26.7 |
| `--async` | — | **not available**: ClickHouse is a purely synchronous backend; passing `--async` fails |
| `--named-connection` | — | Python module qualified name of a named connection (e.g., `myapp.connections.prod`) |
| `--conn-param KEY=VALUE` | — | named connection parameter override; can be repeated |
| `-o, --output` | `table` | `table`/`json`/`csv`/`tsv` |

## query — execute SQL

Execute arbitrary SQL (SELECT or DDL) and output formatted results. SQL can be a positional argument, `-f FILE`, or stdin.

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse query \
    "SELECT version()" --host localhost --database test_db --user root --password password
[
  {
    "version()": "26.7.3.19"
  }
]
```

Specific arguments: `-f FILE` (read SQL from file), `--log-level`, `--rich-ascii`.

## info — environment information

Display ClickHouse environment, version, and the **capability matrix** (support rate per protocol).

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse info \
    --host localhost --database test_db --user root --password password
```

The output contains a `capabilities` block listing supported/total/percentage for each `ClickHouseXxxSupport` protocol (unsupported capabilities show 0%, consistent with [Unsupported features](../capabilities/unsupported.md)).

Specific arguments: `--version` (simulated version; defaults to the server-reported value), `-v`/`-vv` (verbosity: family/details).

## introspect — database introspection

Introspect the schema via `system.*` tables.

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse introspect tables \
    --host localhost --database test_db --user root --password password

$ python -m rhosocial.activerecord.backend.impl.clickhouse introspect views daily_totals \
    --host localhost --database test_db --user root --password password
```

Positional argument (introspection type): `tables` / `views` / `columns` / `indexes` / `partitions` / `table-engine` / `database` / `functions` / `dictionaries` / `clusters` / `quotas` / `users` / `roles` / `unused-indexes` / `table-stats` / `runtime` / `index-stats` / `dependencies` / `column-profiles` / `value-samples` / `join-coverage` — twenty-one types in all, listed by `--help` in this order. Sixteen answer True for this dialect (the seven table-scoped catalogue families, the six server-wide catalogue families, and the three that read the rows); the other five are offered and gated on a switch that answers False here, so a run is refused with exit 2 rather than answered with an empty list. DDL extraction is not offered at all: the dialect carries no reader for it.

`NAME` is a table for `columns` / `indexes` / `partitions` / `table-engine` / `column-profiles` / `value-samples` / `join-coverage`, and the view itself for `views`; the six server-wide catalogue families (`functions` / `dictionaries` / `clusters` / `quotas` / `users` / `roles`) take an optional member name that narrows their listing (a cluster name narrows to that cluster's members). `tables` / `database` answer for the whole database and **refuse** a name (exit 2) rather than print a listing that looks narrowed. Exit 1 means the run failed — a connection or query error, or a view name that does not exist.

`foreign-keys` / `triggers` / `constraints` / `tablespaces` are not offered at all: ClickHouse has neither foreign keys nor triggers, its CHECK constraints are DDL-declared clauses with no `system.*` catalogue, and its storage is disks/parts plus storage policies rather than SQL tablespaces. So those types are absent from this backend's vocabulary instead of being answered with an empty list. Every offered type is gated on a dialect support switch; a server that answers `False` for it is refused with exit 2 and `Error: <type> introspection is not supported by this server`. The backend's `show.*` SHOW passthrough is not exposed here either: `SHOW` and `system.*` are not equivalent, and every introspection type reads `system.*`. The families behind these types, their sources and their traps are described in [Database introspection](../introspection/README.md).

Specific arguments: `--include-system` (include system tables).

## status — server status

Display a server status overview.

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse status databases \
    --host localhost --database test_db --user root --password password
```

Positional argument (status type): `all` (default)/`config`/`performance`/`connections`/`storage`/`databases`/`users`. Data comes from `system.metrics`/`system.processes` etc.

Specific arguments: `-v`, `--rich-ascii`.

## partition

`partition` groups partition maintenance. The shared verbs are `status`,
`list`, `plan` and `apply`; ClickHouse adds `freeze`, `unfreeze`,
`clear-in-partition`, `optimize-final` and `replace`.

```bash
# capability matrix and live partitions
python -m rhosocial.activerecord.backend.impl.clickhouse partition status
python -m rhosocial.activerecord.backend.impl.clickhouse partition status --table visits
python -m rhosocial.activerecord.backend.impl.clickhouse partition list --table visits --stats

# the table-lifecycle pair: the CREATE-time clause and the DROP plan
python -m rhosocial.activerecord.backend.impl.clickhouse partition plan --table visits --op build --key created_at
python -m rhosocial.activerecord.backend.impl.clickhouse partition plan --table visits --op table_drop
python -m rhosocial.activerecord.backend.impl.clickhouse partition apply --table visits --op table_drop --yes

# one maintenance intent, addressed by the server-assigned partition id
python -m rhosocial.activerecord.backend.impl.clickhouse partition plan --table visits --op drop --name 202601
```

`--name` is `system.parts.partition_id`: ClickHouse derives it from the key
expression, so it is never declared in DDL. `--schema` is refused by name --
ClickHouse has one namespace level, and `--catalog` names the database. For
`retention`, `--definition` is an explicit id list. `apply` runs the chain only
with `--yes`.

Exit codes: **0** valued, **1** refused, **2** no action (argparse also exits 2
on a malformed command line), **3** structurally absent, **4** usage (for
example `apply` without `--yes`, or `--schema`), **5** execution failed.
`build` and `table_drop` have no capability probe of their own, so their
`direct_support` is `null` and no equivalent-support note is printed; the note
appears when a probe answers `False` but the answer is still valued through an
equivalent mechanism.

## named-connection — manage named connections

List/view/preview named connection configurations (from Python modules), **without connecting to the database**.

```bash
# 列出模块内所有命名连接
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-connection --list myapp.connections

# 查看详情（脱敏）
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-connection --show myapp.connections.prod_db

# 预览解析后的配置（dry-run）
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-connection --describe myapp.connections.prod_db
```

Specific arguments: `--list`, `--show`, `--describe`, `--param KEY=VALUE`.

## named-expression — execute named expressions

Execute Python callable expressions defined by the core library's **named-expression framework** (looked up by module qualified name).

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-expression \
    myapp.queries.top_users --host localhost --database test_db --user root --password password
```

Specific arguments: `-e EXAMPLE`, `--describe`, `--dry-run`, `--list`, `--force`, `--explain`, `--dialect-version`, `--param KEY=VALUE`.

## named-procedure — execute named procedures

Execute named procedures of the **named-expression framework** (Python classes, **not SQL stored procedures**).

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-procedure \
    myapp.procedures.monthly_report --host localhost --database test_db --user root --password password \
    --param month=2026-03
```

> ClickHouse does not support SQL `CREATE PROCEDURE`/`CALL` (see [Unsupported features](../capabilities/unsupported.md)). `named-procedure` is the core library's Python-layer callable object framework and is unrelated to SQL stored procedures.

Specific arguments: `--describe`, `--dry-run`, `--list`, `--transaction {auto,step,none}` (note: ClickHouse has no transactions; `--transaction` only controls execution orchestration and does not provide rollback), `--param`.

## named-procedure-graph — execute named procedure graphs

Execute a procedure graph composed of multiple named procedures (DAG orchestration). Arguments are the same as `named-procedure`.

## named-migration — execute named migrations

Execute the UP/DOWN of a named migration (core library migration framework, DDL version management).

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-migration \
    myapp.migrations.create_users --host localhost --database test_db --user root --password password
```

Specific arguments: `--describe`, `--dry-run`, `--list`, `--force`, `--explain`.

## Testing

CLI black-box tests are in `tests/rhosocial/activerecord_clickhouse_test/feature/backend/cli/test_cli_blackbox.py` and are covered by CI.

## Next steps

- [Connection configuration](../installation/configuration.md)
- [Test configuration](../testing/README.md)
