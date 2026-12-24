# EXPLAIN 查询计划

ClickHouse 把执行计划以**文本**返回，而不是 MySQL 那种表格化的访问路径列。`backend.explain(expression, options)` 通过本后端执行该语句，返回类型化的 `ClickHouseExplainResult`。

## 服务器返回什么

本方言渲染的每种形式都把计划放在单个 String 类型的 `explain` 列里；每行对应一行计划节点（或多行单元格）。

| 请求 | 后端渲染的 SQL | 输出形状 |
|------|---------------|----------|
| 默认 | `EXPLAIN <stmt>` | 一个 `explain` 列；每行一行计划节点 |
| 分析 | `EXPLAIN ANALYZE <stmt>` | 同一列，并在前面加上运行时汇总头 |
| json | `EXPLAIN json=1 <stmt>` | 同一列；每个单元格是一个 JSON 文档，以文本返回 |
| tree | `EXPLAIN QUERY TREE <stmt>` | 同一列；查询树转储的文本 |

`EXPLAIN ANALYZE` 自 ClickHouse **26.7** 起才被接受；仍在维护的旧版本线（25.8 LTS、26.3 LTS）会拒绝该关键字。方言通过 `supports_explain_analyze()` 做版本门控，因此在 26.7 以下渲染 `ExplainOptions(analyze=True)` 会抛 `UnsupportedFeatureError`。`EXPLAIN ANALYZE` 不接受任何输出格式设置，所以把 `analyze=True` 与 `format=JSON` 或 `format=TREE` 组合也会被拒绝；只允许搭配 `ExplainFormat.TEXT`（默认）。

格式能力探测的结果是：`text`、`json`、`tree` 为 `True`；`xml`、`yaml`、`traditional` 为 `False`。PostgreSQL 式的通用选项（`VERBOSE`、`COSTS`、`BUFFERS`、`TIMING`、`SETTINGS`、`WAL`）全部为 `False`，请求其中任何一个都会抛 `UnsupportedFeatureError`。`ExplainOptions(type=ExplainType.QUERY_PLAN)` 渲染成普通的 `EXPLAIN`，因为 ClickHouse 没有 `QUERY_PLAN` 关键字。

## 类型化结果形状

`ClickHouseExplainRow` 只有一个字段：

| 字段 | 类型 | 含义 |
|------|------|------|
| `explain` | `Optional[str]` | 该行携带的计划文本：一行计划节点，或多行单元格时包含若干行 |

该模型设置了 `extra="forbid"`：只要行的列集合不是 `explain`，就会抛 Pydantic 的 `ValidationError`。这是刻意的。带其它列的行来自本结果类型不描述的输出来源（`EXPLAIN ESTIMATE`、`EXPLAIN PIPELINE`、`EXPLAIN indexes=1`），因此不能把它压成字段全为 `None` 的类型化行。

`ClickHouseExplainResult` 在 `BaseExplainResult` 之上增加这些成员：

| 成员 | 类型 | 含义 |
|------|------|------|
| `rows` | `List[ClickHouseExplainRow]` | 类型化行；每行携带一个 `explain` 单元格 |
| `plan_lines` | `List[str]` | 非空单元格，按服务器顺序，每行一项 |
| `plan_text` | `str` | `plan_lines` 用换行拼接（计划为空时为 `""`） |
| `raw_rows` | `List[Dict[str, Any]]` | 服务器返回的原始行，原样保留 |
| `sql` | `str` | 实际执行的 EXPLAIN 语句 |
| `duration` | `float` | 实际耗时（秒） |

`plan_lines` 把多行单元格原样保留为一项：`EXPLAIN ANALYZE` 的汇总头、`json=1` 文档和 `QUERY TREE` 转储都各自完整保留。需要完整服务器行而不是类型化单元格时，用 `raw_rows`。

## 示例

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
print(result.plan_text)           # 计划树，以换行拼接
for line in result.plan_lines:    # 每个计划节点一行
    print(line)
for row in result.raw_rows:       # 完整服务器行，原样保留
    print(row)
```

`json=1` 是不透明文本，不是结构化列：

```python
result = backend.explain(query, ExplainOptions(format="JSON"))
payload = result.plan_text        # 一个 JSON 文档；需要时自行 json.loads
```

`ANALYZE` 会在服务器足够新时加上运行时汇总头：

```python
if dialect.supports_explain_analyze():
    result = backend.explain(query, ExplainOptions(analyze=True))
    print(result.plan_text)       # 运行时汇总 + 计划树
```

## 原生计划节点取代 MySQL 列

ClickHouse 没有 `select_type`、`type`、`possible_keys`、`key`、`rows`、`filtered` 这些列。MySQL 用访问类型表达的东西，ClickHouse 用计划节点表达：

| 想了解 | MySQL 列 | ClickHouse 计划文本中的证据 |
|--------|----------|--------------------------|
| 读取来源 | `table` / `type` | `ReadFromMergeTree`、`ReadFromStorage`、`ReadFromMemory`、`ReadNothing` |
| 谓词下推 | `key` / `Extra` | `Filter`、`Prewhere filter`、`Expression` |
| 行数估计 | `rows` / `filtered` | 默认计划文本中没有；用 `fetch_all` 执行 `EXPLAIN ESTIMATE` |
| 键裁剪 / 跳数索引 | `key` / `possible_keys` | 读取节点内的键区间；用 `fetch_all` 执行 `EXPLAIN indexes=1` |
| 投影 | `key` | `ReadFromProjection` |
| 排序 / 聚合 / 连接 | `Extra` | `Sorting`、`Aggregating`、`Limit`、`Join`、`Union` |

因为没有一个可分支判断的列，本后端不提供 `analyze_index_usage()`、`is_full_scan`、`is_index_used`、`is_covering_index`。那些标签描述的是 MySQL/SQLite 的访问路径。MergeTree 的主键是排序键，不是优化器在多个索引之间挑选的对象；跳数索引在读取节点内按 granule 裁剪，因此无法推导出 `full_scan` / `index_with_lookup` / `covering_index` 这样的阶梯。请直接读计划文本。

## 本结果类型不描述的语句

下列形式有自己的输出形状，且**不**由本方言的格式化器渲染。用 `fetch_all` 执行它们，行保持为未类型化的字典：

- `EXPLAIN ESTIMATE <stmt>`：`database`、`table`、`parts`、`rows`、`marks` 等
- `EXPLAIN PIPELINE <stmt>`：流水线阶段文本
- `EXPLAIN indexes=1 <stmt>`：计划文本加上跳数索引细节

```python
rows = backend.fetch_all("EXPLAIN PIPELINE SELECT * FROM events")
```

把这样的行喂给 `ClickHouseExplainRow` 会抛错，这正是“它属于另一种结果形状”的预期信号。

## API 速查

`backend.explain(expression, options=None)`

| 参数 | 类型 | 说明 |
|------|------|------|
| `expression` | `BaseExpression` | 除 `ExplainStatement` 自身以外的任意表达式 |
| `options` | `ExplainOptions \| None` | 可选的 `analyze`、`format`、`type` 开关 |

本后端的 `ExplainOptions`：

| 字段 | 接受值 | 说明 |
|------|--------|------|
| `analyze` | `bool` | 受 ClickHouse >= 26.7 版本门控 |
| `format` | `TEXT`、`JSON`、`TREE` | 渲染为默认计划、`json=1`、`QUERY TREE` |
| `type` | `QUERY_PLAN` | 接受，渲染成普通 `EXPLAIN` |

## 下一步

- [表引擎与排序键](../ddl/table_engine.md)：为什么主键是排序键而不是索引
- [跳数索引](../ddl/skip_indexes.md)：读取节点中可见的 granule 级裁剪
- [两个时刻之间的带符号秒数](seconds_between.md)
