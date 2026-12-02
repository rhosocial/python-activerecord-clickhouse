# 命令行：查看方言支持情况

ClickHouse 后端自带一个 CLI，用于在不写代码的情况下查看"这个方言答什么、与共有词汇差在哪"，
以及在连上服务器之后读取真实的库结构。

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse --help
```

子命令：`info`、`query`、`introspect`、`status`、`named-expression`、`named-procedure`、
`named-procedure-graph`、`named-migration`、`named-connection`。

## `info`：不需要数据库

`info` 只构造方言类，不连接任何服务器——除非你指定了数据库，那时它会先连接并适配：

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse info
python -m rhosocial.activerecord.backend.impl.clickhouse info -v
python -m rhosocial.activerecord.backend.impl.clickhouse info -vv
python -m rhosocial.activerecord.backend.impl.clickhouse info -o json
```

这是判断"框架认为这个引擎能做什么"的入口。它回答的是**能力面**，不是"服务器此刻有什么"。

离线时方言类用一个模拟版本作答：25.8.0，仍在维护的最老 LTS；除非 `--version` 另有指定。
这是有意的——更新版本的开关保持关闭，所以输出是一个保守答案，而不是最新服务器的答案。

### 读输出

末尾会多出一节：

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

四个数字是**来由**，不是开关值：

| 词 | 含义 |
|---|---|
| `reuse` | 通用层的实现在生效 |
| `override` | 本后端替换了通用层的 |
| `proprietary` | 通用层从未声明的词汇，本引擎自有 |
| `absent` | 无人声明 |

开关另有一行统计：`yes=… no=…`。若出现 `unresolved=…`，表示那个探针抛了异常——通常是服务器
版本或编译期扩展不足，**不是**"拒绝"。

这里没有任何组报告 `absent`：本后端声明的每个组都回答了它持有的每个成员，所以四个来由词只出现
`reuse`、`override`、`proprietary`，`absent` 始终为零。

这个方言上没有任何探针抛异常：97 个组全部报告 `unresolved=0`，无论离线模拟的 25.8.0 还是连上
服务器之后。这里的版本门一律走 `version_at_least()`，它返回 `False` 而不是抛异常——所以离线
拿到的是一个保守的"否"，而不是 unresolved。

`-v` 会在末尾展开"差异清单"，逐成员列出。这里每一条都是 `clickhouse:` 组：具体层的 598 个成员
都与共有词汇不同，而通用层的 464 个成员全部是 `reuse`，所以 `generic:` 下什么都不列。清单共
52 条，每个具体层组一条。

### 两个值得先看的组

`clickhouse:qualify_clause` 自成一个域，因为回答 `supports_qualify_clause` 的是查询子句，不是
时序表（temporal）的事实：

```text
  This backend's own vocabulary (specific layer)
    qualify_clause                         1 members  (1 override)  yes=1 no=0
  Shared vocabulary (generic layer)
    qualify_clause                         1 members  (1 reuse)  yes=0 no=0
```

各 1 个成员：通用层持有子句格式化器（`format_qualify_clause`），本后端持有开关，答 `True`。
在答案搬进 `mixins/qualify_clause.py` 之前，它住在 `mixins/temporal.py`，于是被归为
`clickhouse:temporal`——借用了通用 `TemporalTableMixin` 的组名来描述一个与之无关的子句。
`generic:temporal` 现在只有两个成员——`format_temporal_options_expression` 与
`supports_temporal_tables`——不再有 QUALIFY 开关。

`clickhouse:ddl_column` 持有列动作相关的探针——与通用组同名，8 个成员对通用的 66 个，且八个
都由同一个 mixin 作答：

```text
    ddl_column                             8 members  (6 override, 2 proprietary)  yes=3 no=1
        format_add_column_action                 -            override   <- ClickHouseDDLColumnMixin
        supports_add_column_if_not_exists        True         override   <- ClickHouseDDLColumnMixin
        supports_drop_column_if_exists           True         override   <- ClickHouseDDLColumnMixin
        supports_drop_constraint_if_exists       True         override   <- ClickHouseDDLColumnMixin
        supports_generated_columns               False        proprietary <- ClickHouseDDLColumnMixin
        ...
```

这个组正是过去答错的那一个。`ClickHouseDDLColumnMixin` 曾排在核心库 `TableMixin` 之后，而
`TableMixin` 也回答那三个 `supports_*_if_*` 探针；按 C3 的"靠前者优先"规则，三个答案全部落到
核心库的 `False`——一个能解析这些子句的引擎被报成拒绝。现在该 mixin 位于 MRO 第 81 位，排在
`TableMixin` 的第 82 位之前，三个答案都是 `True`。通用的 66 个成员仍归核心库的
`DDLColumnMixin`（全部 `reuse`），本后端自己的 8 个在自己的组里。

### `-vv`：诊断视图

`-vv` 会为每个成员追加一行，给出**答案、来由、以及生效声明的类**：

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

`<-` 右边那一列最值得看：

- 提供者是某个**域 mixin** → 正常，答案属于它所在的域。上面 `ddl_column`、`qualify_clause`
  都是这个形状。
- 提供者是**方言类自身** → 答案写在了组合骨架上，而那里不是能力域。这里出现的是 `dialect`
  组：七个能力开关与 `format_identifier` 都声明在 `ClickHouseDialect` 上，因此只出现在
  `clickhouse:dialect` 里。发生这种情况时，某个组通常会从解析面上消失。
- 开关显示 `unresolved(…)` → 依赖服务器状态，不可当作拒绝。本方言没有出现，理由见上。

### `-o json`

JSON 里同一个结构位于 `capability_surface` 键下，与 `totals`、`groups`、`differences`、
`generic_groups`、`specific_groups`、`dialect_class`、`target` 并列。一个组，原样如下：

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

成员的逐项细节**默认不携带**——它按成员重复一个全限定类名，会占掉绝大部分体积；只有 `-vv`
时才在 `member_detail` 键下带上：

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

实测本方言：能力面单独计量，摘要 39,800 字节，带成员细节 314,700 字节；整个 `info` 载荷从
71,625 字节增到 492,840 字节。

## `rich` 是可选依赖

装了就渲染成表格与彩色排版；没装则 `info` 在任何详细度下都输出 JSON——`-v` 是摘要，`-vv`
带成员细节。两者都是正常结果，不是降级错误：

```bash
pip install rich          # 想要表格
```

本页的表格片段来自装好 `rich` 的环境，即本 worktree 实际运行的形态。缺 `rich` 时命令依然
正确：实测 `info -vv` 改为输出 492,840 字节的 JSON，内容与带成员细节的能力面相同。CI 任务
只在 `Rich rendering smoke` 这一步安装 `rich` 并运行纯样式测试，因此两种渲染都被覆盖。

程序化调用时不要依赖输出格式，用 `-o json` 明确请求。

## 连上服务器之后：`status` 与 `introspect`

`info` 说的是**方言类**的答案；要判断**这台服务器**的真实情况，需要先连接。

### `status`：服务器此刻的配置与状态

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse status --host 127.0.0.1 \
  --port 8123 --user root --password password --database docs_demo
```

可选位置参数是状态类型：`all`（默认）、`config`、`performance`、`connections`、`storage`、
`databases`、`users`。`-o` 选 `table`/`json`/`csv`/`tsv`；`-v` 追加额外列（描述与只读标记、
单位、表与视图计数）；`--rich-ascii` 把表格边框换成 ASCII。这里 `--database` 是必填的——
不给就退出 1。

`all` 返回一个概览对象，键就是那几类活值：`server_name`、`server_version`、`server_vendor`、
`session`、`configuration`、`performance`、`connections`、`storage`、`databases`、`users`、
`processes`、`extensions`、`extra`。对 ClickHouse 26.7 实测：`server_version` 为
`26.7.38.18`，配置项 74 条，性能指标 134 条，`connections.max_connections` 为 4096，数据库 5
个，用户 2 个。

`config` 读取一份固定的配置项清单，一条一记录：`system.settings` 提供会话或查询可改的项，
`system.server_settings` 提供 `config.xml` 里的项，`extra.source` 说明是哪一边作答的。本服务器
上十条全部来自 `system.settings`（此处裁到稳定字段；每条记录还带 `description`、`unit` 与
`default_value`）：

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

### `introspect`：库结构

导出 `CLICKHOUSE_HOST`、`CLICKHOUSE_PORT`、`CLICKHOUSE_DATABASE`、`CLICKHOUSE_USER`、
`CLICKHOUSE_PASSWORD` 后，下列 catalogue 命令无需再带连接参数：

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse introspect tables -o json
python -m rhosocial.activerecord.backend.impl.clickhouse introspect views -o json
python -m rhosocial.activerecord.backend.impl.clickhouse introspect columns orders -o json
python -m rhosocial.activerecord.backend.impl.clickhouse introspect indexes orders -o json
python -m rhosocial.activerecord.backend.impl.clickhouse introspect table-engine orders -o json
python -m rhosocial.activerecord.backend.impl.clickhouse introspect partitions events -o json
```

这一步读的是 catalogue：真实存在哪些表、列、索引、视图与分区。它与能力面是两个不同的问题——
能力面说"我能渲染什么语句"，内省说"库里实际有什么"。

ClickHouse 特有的结构是单独的类型，而不是额外列。`tables` 回答整个数据库，并拒绝名字（此处
记录裁到讨论所需的字段）：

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

`table-engine` 给出存储模型——引擎、排序键、分区键、TTL 与存储策略（已裁；记录还带
`comment` 与 `is_temporary`）：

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

`partitions` 报告分区方案与现存的分区，读自 `system.parts`，每个分区一条 bound（bounds 裁到
名称、行数与大小）：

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

一共二十一个类型。每个都挂在 dialect 的支持开关上；连上的服务器若对该开关回答 `False`，就以
退出 2 拒绝，而不是返回空清单。这里有十六个回答 `True`；回答 `False` 的五个是
`unused-indexes`、`table-stats`、`runtime`、`index-stats`、`dependencies`，因为 ClickHouse
没有统计收集器，也没有依赖图。DDL 获取完全不提供，`foreign-keys` / `triggers` 则不在词汇表
里，而不是被拒绝。这些类型背后的家族、数据来源与陷阱见 [数据库自省](introspection/README.md)。

### 版本会改变答案

后端连上服务器后会执行 `introspect_and_adapt()`，把服务器的真实版本写回方言。此后
`supports_*()` 的回答才反映**这台服务器**，而不是类上的默认值。给 `info` 一个 `--database`
时它走的是同一条路。

差别看得见。离线 `info` 按 25.8.0 作答；同一条命令加上 `--database` 连到 ClickHouse 26.7.38
后，恰好两个开关翻转：

| 组 | 成员 | 离线 | 连接后 |
|---|---|---|---|
| `clickhouse:explain` | `supports_explain_analyze` | `False` | `True` |
| `clickhouse:json` | `supports_json_merge_patch` | `False` | `True` |

两者都是版本门——`EXPLAIN ANALYZE` 要 26.7.0，JSON merge patch 要 26.0.0——所以在服务器确认
之前，离线的保守答案是正确的那一个。

要判断一个版本相关的特性到底能不能用，正确顺序是：连接、适配、再问。

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse status --host ... --user ...
python -m rhosocial.activerecord.backend.impl.clickhouse info -vv --database ... --host ... --user ...
```

未连接时显示 `unresolved(…)` 的探针，连上之后再问通常会得到明确的是/否，因为适配补上了门所需
的版本。本后端很少产生这种条目：它的版本门返回 `False` 而不抛异常，所以离线的代价是一个保守
的"否"，而不是一条 unresolved。

## 与代码里调用同一份实现

CLI 与程序用的是同一套内核：

```python
from rhosocial.activerecord.backend.dialect import describe_dialect
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect

surface = describe_dialect(ClickHouseDialect())                               # 摘要
detailed = describe_dialect(ClickHouseDialect(), include_member_detail=True)  # 诊断视图
```

`describe_dialect` 只需要方言类，不需要连接——这与 `info` 离线可用的原因是同一个。成员细节是
可选参数，所以 CLI 只在 `-vv` 时才请求它。

## 相关文档

- **[能力边界与快速失败](introduction/capability_boundaries.md)** —— 本后端拒绝什么，以及
  拒绝为什么不等于"不存在"
- **[不支持的功能](capabilities/unsupported.md)** —— 本引擎不渲染的语句，以及替代做法
- **[数据库自省](introspection/README.md)** —— `introspect` 各类型背后的 catalogue 家族
- **[CLI 用法](cli/README.md)** —— 连接参数与其余子命令
- **[通用层与具体层](https://github.com/Rhosocial/python-activerecord/blob/main/docs/zh_CN/backend/capability-surface.md)**
  —— 能力组、来由状态与组合策略
