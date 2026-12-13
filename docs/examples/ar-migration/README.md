# ActiveRecord-layer migration examples — ClickHouse

Offline (no server) examples of the partition-lifecycle backend suggestions for
the ClickHouse backend. Each script builds a `ClickHouseDialect` and one
operation's request class (`PartitionBuildRequest`, `PartitionDropRequest`, ...),
asks for that operation's `suggest_partition_*` suggestion, and prints
`expr.to_sql()[0]` for each expression node. No connection and no `ctx.apply()`
are used.

Run from the repository root with `PYTHONPATH=src`:

```bash
python docs/examples/ar-migration/01_partition_build.py
python docs/examples/ar-migration/02_partition_lifecycle.py
```

| Script | Scenarios |
|---|---|
| `01_partition_build.py` | Build a partitioned table via `PARTITION BY <expr>`; a request without a partition-key expression is refused (`absent`) |
| `02_partition_lifecycle.py` | `table_drop` (`DROP TABLE`); `add` (no-op, `satisfied`/`absent`); `drop` one partition id; `retention` as an ordered drop chain; conservative `retention` with no ids (`satisfied`/`absent`); `remove_partitioning` refused toward `rebuild`; `split` / `merge` refused toward `build` |

## ClickHouse-specific differences

- **No declarative strategy**: a partition is an inline `PARTITION BY <expr>`
  storage clause on `CREATE TABLE`. Each suggestion takes its own typed request;
  `PartitionBuildRequest` carries the real `Column` expression in `keys`.
- **No `ADD PARTITION`**: a partition appears the first time a row lands in it,
  so `suggest_partition_add` answers `satisfied`/`absent` ("no action needed")
  rather than a DDL statement.
- **Maintenance by partition id**: `DROP PARTITION ID '<id>'` addresses a
  partition by the server-assigned id from `system.parts.partition_id`.
  `retention` takes an explicit, ordered `definitions` list; with no ids there
  is no action (`satisfied`/`absent`), and an id list without a table is refused.
- **No `REORGANIZE` / `COALESCE` / `REMOVE PARTITIONING`**: `split` and `merge`
  are refused with `build` as the alternative; `remove_partitioning` is refused
  with `rebuild` as the alternative. `table_drop` drops the whole table.
- This backend is synchronous only; there is no async suggestion counterpart.

All output comes from `expr.to_sql()`; a decision with no expression chain prints
its `status` / `state` (and the alternatives of a refusal). For the shared index
and the core SQLite examples, see the core repository's
`docs/examples/ar-migration/README.md`.
