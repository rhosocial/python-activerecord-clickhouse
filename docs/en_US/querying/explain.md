# EXPLAIN plans

ClickHouse reports the execution plan as **text**, not as MySQL's tabular
access-path output. `backend.explain(expression, options)` executes the
statement through this backend and returns a typed `ClickHouseExplainResult`.

## What the server returns

Every form this dialect renders puts the plan in a single `explain` String
column; there is one row per plan-node line (or per multi-line cell).

| Request | SQL the backend renders | Output shape |
|---------|------------------------|--------------|
| default | `EXPLAIN <stmt>` | one `explain` column; one plan-node line per row |
| analyze | `EXPLAIN ANALYZE <stmt>` | same column, with a runtime summary header prepended |
| json | `EXPLAIN json=1 <stmt>` | same column; each cell is one JSON document, returned as text |
| tree | `EXPLAIN QUERY TREE <stmt>` | same column; the query-tree dump as text |

`EXPLAIN ANALYZE` was accepted by ClickHouse from **26.7**; the older maintained
lines (25.8 LTS, 26.3 LTS) reject the keyword. The dialect gates it through
`supports_explain_analyze()`, so rendering `ExplainOptions(analyze=True)`
below 26.7 raises `UnsupportedFeatureError`. `EXPLAIN ANALYZE` takes no
output-format setting, so combining `analyze=True` with `format=JSON` or
`format=TREE` is refused too; only `ExplainFormat.TEXT` (the default) is
allowed alongside it.

Format capability switches answer: `text`, `json` and `tree` are `True`;
`xml`, `yaml` and `traditional` are `False`. The generic PostgreSQL-style
options (`VERBOSE`, `COSTS`, `BUFFERS`, `TIMING`, `SETTINGS`, `WAL`) are all
`False`, and asking for one raises `UnsupportedFeatureError`.
`ExplainOptions(type=ExplainType.QUERY_PLAN)` renders a plain `EXPLAIN`,
because ClickHouse has no `QUERY_PLAN` keyword.

## Typed result shape

`ClickHouseExplainRow` has exactly one field:

| Field | Type | Meaning |
|-------|------|---------|
| `explain` | `Optional[str]` | the plan text carried by this row: one plan-node line, or several lines for a multi-line cell |

The model sets `extra="forbid"`: a row whose column set is anything other than
`explain` raises a Pydantic `ValidationError`. That is deliberate. A row with
other columns came from output this result type does not describe
(`EXPLAIN ESTIMATE`, `EXPLAIN PIPELINE`, `EXPLAIN indexes=1`), so it must not be
flattened into a typed row whose fields are silently all `None`.

`ClickHouseExplainResult` adds these members on top of `BaseExplainResult`:

| Member | Type | Meaning |
|--------|------|---------|
| `rows` | `List[ClickHouseExplainRow]` | typed rows; each carries one `explain` cell |
| `plan_lines` | `List[str]` | the non-empty cells in server order, one entry per row |
| `plan_text` | `str` | `plan_lines` joined by newlines (`""` when the plan is empty) |
| `raw_rows` | `List[Dict[str, Any]]` | the exact rows the server returned, untouched |
| `sql` | `str` | the EXPLAIN statement that ran |
| `duration` | `float` | wall-clock execution time in seconds |

`plan_lines` keeps a multi-line cell verbatim as one entry: `EXPLAIN ANALYZE`'s
header block, a `json=1` document and a `QUERY TREE` dump each stay whole.
Use `raw_rows` when you want the full server rows rather than the typed cells.

## Example

```python
from rhosocial.activerecord.backend.expression import AllColumnsWildcard, QueryStatement
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.expression.statements import ExplainOptions

query = QueryStatement(
    dialect,
    select=[AllColumnsWildcard(dialect)],
    from_=NamedRelationRef(dialect, Table(dialect, "events")),
)

result = backend.explain(query)
print(result.sql)                 # EXPLAIN SELECT * FROM `events`
print(result.plan_text)           # the plan tree, newline-joined
for line in result.plan_lines:    # one entry per plan-node row
    print(line)
for row in result.raw_rows:       # full server rows, untouched
    print(row)
```

`json=1` is opaque text, not structured columns:

```python
result = backend.explain(query, ExplainOptions(format="JSON"))
payload = result.plan_text        # one JSON document; json.loads it yourself
```

`ANALYZE` adds a runtime header, when the server is new enough:

```python
if dialect.supports_explain_analyze():
    result = backend.explain(query, ExplainOptions(analyze=True))
    print(result.plan_text)       # runtime summary + plan tree
```

## Native plan nodes instead of MySQL columns

ClickHouse has no `select_type`, `type`, `possible_keys`, `key`, `rows` or
`filtered` columns. What MySQL expresses as an access type, ClickHouse names as
a plan node:

| What you want to know | MySQL column | ClickHouse evidence in the plan text |
|-----------------------|--------------|--------------------------------------|
| read source | `table` / `type` | `ReadFromMergeTree`, `ReadFromStorage`, `ReadFromMemory`, `ReadNothing` |
| predicate pushdown | `key` / `Extra` | `Filter`, `Prewhere filter`, `Expression` |
| row estimate | `rows` / `filtered` | not in the default plan text; `EXPLAIN ESTIMATE` via `fetch_all` |
| key pruning / skip index | `key` / `possible_keys` | key ranges inside the read node; `EXPLAIN indexes=1` via `fetch_all` |
| projection | `key` | `ReadFromProjection` |
| sort / aggregate / join | `Extra` | `Sorting`, `Aggregating`, `Limit`, `Join`, `Union` |

Because there is no column to branch on, this backend exposes no
`analyze_index_usage()`, `is_full_scan`, `is_index_used` or
`is_covering_index`. Those labels describe MySQL/SQLite access paths. A
MergeTree primary key is a sorting key, not an index the optimizer chooses
between, and skip indexes are pruned per granule inside the read node, so a
`full_scan` / `index_with_lookup` / `covering_index` ladder cannot be derived.
Read the plan text instead.

## Statements this result type does not describe

These forms have their own output shapes and are **not** rendered by the
dialect's formatter. Run them through `fetch_all`; the rows stay untyped
dictionaries:

- `EXPLAIN ESTIMATE <stmt>`: `database`, `table`, `parts`, `rows`, `marks`, ...
- `EXPLAIN PIPELINE <stmt>`: pipeline stage lines
- `EXPLAIN indexes=1 <stmt>`: the plan plus skip-index detail

```python
rows = backend.fetch_all("EXPLAIN PIPELINE SELECT * FROM events")
```

Feeding such a row to `ClickHouseExplainRow` raises, which is the intended
signal that it belongs to a different result shape.

## API reference

`backend.explain(expression, options=None)`

| Parameter | Type | Description |
|-----------|------|-------------|
| `expression` | `BaseExpression` | any expression except `ExplainStatement` itself |
| `options` | `ExplainOptions \| None` | optional `analyze`, `format` and `type` switches |

`ExplainOptions` on this backend:

| Field | Accepted values | Notes |
|-------|-----------------|-------|
| `analyze` | `bool` | gated on ClickHouse >= 26.7 |
| `format` | `TEXT`, `JSON`, `TREE` | rendered as the default plan, `json=1`, `QUERY TREE` |
| `type` | `QUERY_PLAN` | accepted, renders a plain `EXPLAIN` |

## Next steps

- [Table engines & sorting key](../ddl/table_engine.md): why the primary key is a
  sorting key rather than an index
- [Skip indexes](../ddl/skip_indexes.md): granule-level pruning seen in read nodes
- [Signed seconds between two instants](seconds_between.md)
