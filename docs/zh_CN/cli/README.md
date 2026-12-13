# 命令行界面

本后端提供独立 CLI，通过 `python -m` 入口运行。所有子命令均**实测可行**（下文示例来自对 ClickHouse 26.7 的实际调用）。

```bash
python -m rhosocial.activerecord.backend.impl.clickhouse --help
```

## 通用参数

所有连接类子命令共享：

| 参数 | 默认 | 说明 |
|------|------|------|
| `--host` | `localhost`（env `CLICKHOUSE_HOST`）| ClickHouse 主机 |
| `--port` | **`8123`**（env `CLICKHOUSE_PORT`）| ClickHouse HTTP 端口 |
| `--database` | —（env `CLICKHOUSE_DATABASE`）| 数据库名 |
| `--user` | `root`（env `CLICKHOUSE_USER`）| 用户名 |
| `--password` | —（env `CLICKHOUSE_PASSWORD`）| 密码 |
| `--ssl` | `auto` | SSL 模式：`auto`/`disabled`（HTTP 明文）、`require`（HTTPS 不校验）、`verify-ca`（HTTPS 校验证书）、`verify-full`（HTTPS 校验证书+主机名）。详见 [SSL/TLS 配置](../installation/configuration.md#ssltls)。实测 `require`/`verify-ca`/`verify-full` 对 ClickHouse 26.7 均可用 |
| `--async` | — | **不可用**：ClickHouse 是纯同步后端，传 `--async` 会失败 |
| `--named-connection` | — | 命名连接的 Python 模块限定名（如 `myapp.connections.prod`）|
| `--conn-param KEY=VALUE` | — | 命名连接参数覆盖，可多次 |
| `-o, --output` | `table` | `table`/`json`/`csv`/`tsv` |

## query — 执行 SQL

执行任意 SQL（SELECT 或 DDL），输出格式化结果。SQL 可作位置参数、`-f FILE` 或 stdin。

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse query \
    "SELECT version()" --host localhost --database test_db --user root --password password
[
  {
    "version()": "26.7.3.19"
  }
]
```

专属参数：`-f FILE`（从文件读 SQL）、`--log-level`、`--rich-ascii`。

## info — 环境信息

显示 ClickHouse 环境、版本与**能力矩阵**（各 protocol 支持率）。

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse info \
    --host localhost --database test_db --user root --password password
```

输出含 `capabilities` 块，列出各 `ClickHouseXxxSupport` protocol 的 supported/total/percentage（不支持的能力显示 0%，与 [不支持的功能](../capabilities/unsupported.md) 一致）。

专属参数：`--version`（模拟版本，默认用服务端报告值）、`-v`/`-vv`（详细度，family/details）。

## introspect — 数据库自省

通过 `system.*` 表自省 schema。

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse introspect tables \
    --host localhost --database test_db --user root --password password

$ python -m rhosocial.activerecord.backend.impl.clickhouse introspect views daily_totals \
    --host localhost --database test_db --user root --password password
```

位置参数（自省类型）：`tables` / `views` / `columns` / `indexes` / `partitions` / `table-engine` / `database` / `functions` / `dictionaries` / `clusters` / `quotas` / `users` / `roles` / `unused-indexes` / `table-stats` / `runtime` / `index-stats` / `dependencies` / `column-profiles` / `value-samples` / `join-coverage`，共 21 个类型，`--help` 按此顺序列出。本 dialect 有十六个回答 `True`（七个表级 catalogue 家族、六个服务端级 catalogue 家族加三个读取行的家族），另外五个被提供但被支持开关拒绝（退出 2），而不是返回空清单。DDL 获取完全不提供：本 dialect 没有读取它的实现。

`NAME` 对 `columns` / `indexes` / `partitions` / `table-engine` / `column-profiles` / `value-samples` / `join-coverage` 是表名，对 `views` 是视图本身，对 `dependencies` 可选收窄到该对象的边，对六个服务端级 catalogue 家族（`functions` / `dictionaries` / `clusters` / `quotas` / `users` / `roles`）是可选成员名，用于收窄清单（集群名收窄到该集群的成员行）。`tables` / `database` 以及四个 operational 家族（`unused-indexes` / `table-stats` / `runtime` / `index-stats`）回答的是整个数据库，因此**拒绝**名字（退出 2），不会打印一份看起来被收窄过的列表。退出 1 表示运行失败——连接或查询出错，或指定的视图不存在。

`foreign-keys` / `triggers` / `constraints` / `tablespaces` 根本不提供：ClickHouse 既没有外键也没有触发器，CHECK 约束是 DDL 声明而不是 `system.*` 目录，存储则是磁盘/part 加存储策略而非 SQL 表空间，所以这些类型不在本后端的词汇表里，而不是返回空列表。每个提供的类型都挂在 dialect 的支持开关上；服务端对该开关回答 `False` 时以退出 2 拒绝，并输出 `Error: <type> introspection is not supported by this server`。后端的 `show.*`（SHOW 直通）同样不从这里暴露：`SHOW` 与 `system.*` 并不等价，而所有自省类型都读 `system.*`。这些类型背后的家族、各自的数据来源与陷阱，见 [数据库自省](../introspection/README.md)。

专属参数：`--include-system`（含系统表）。

## status — 服务器状态

显示服务器状态概览。

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse status databases \
    --host localhost --database test_db --user root --password password
```

位置参数（状态类型）：`all`（默认）/`config`/`performance`/`connections`/`storage`/`databases`/`users`。数据来自 `system.metrics`/`system.processes` 等。

专属参数：`-v`、`--rich-ascii`。

## partition — 分区维护

`partition` 汇总分区维护命令。共享动词为 `status`、`list`、`plan`、`apply`；
ClickHouse 另有 `freeze`、`unfreeze`、`clear-in-partition`、`optimize-final`、`replace`。

```bash
# 能力矩阵与在线分区
python -m rhosocial.activerecord.backend.impl.clickhouse partition status
python -m rhosocial.activerecord.backend.impl.clickhouse partition status --table visits
python -m rhosocial.activerecord.backend.impl.clickhouse partition list --table visits --stats

# 表生命周期的一对：CREATE 时的子句与 DROP 计划
python -m rhosocial.activerecord.backend.impl.clickhouse partition plan --table visits --op build --key created_at
python -m rhosocial.activerecord.backend.impl.clickhouse partition plan --table visits --op table_drop
python -m rhosocial.activerecord.backend.impl.clickhouse partition apply --table visits --op table_drop --yes

# 单个维护意图，按服务器分配的分区 id 寻址
python -m rhosocial.activerecord.backend.impl.clickhouse partition plan --table visits --op drop --name 202601
```

`--name` 即 `system.parts.partition_id`：由 ClickHouse 从键表达式推导，从不在 DDL 中声明。
`--schema` 会按名字被拒绝——ClickHouse 只有一层命名空间，数据库用 `--catalog` 指定。
`retention` 的 `--definition` 是显式的 id 列表。`apply` 只有在带 `--yes` 时才执行链。

退出码：**0** 有值，**1** 被拒绝，**2** 无动作（命令行参数错误时 argparse 也返回 2），
**3** 结构上不存在，**4** 用法错误（如 `apply` 缺少 `--yes`，或传了 `--schema`），
**5** 执行失败。`build` 与 `table_drop` 没有自己的能力探测，因此 `direct_support` 为
`null`，不会打印等价支持提示；当探测为 `False` 但答案仍通过等价机制有值时，才会出现该提示。

## named-connection — 管理命名连接

列出/查看/预览命名连接配置（来自 Python 模块），**不连库**。

```bash
# 列出模块内所有命名连接
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-connection --list myapp.connections

# 查看详情（脱敏）
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-connection --show myapp.connections.prod_db

# 预览解析后的配置（dry-run）
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-connection --describe myapp.connections.prod_db
```

专属参数：`--list`、`--show`、`--describe`、`--param KEY=VALUE`。

## named-expression — 执行命名表达式

执行核心库 **named-expression 框架**定义的 Python 可调用表达式（按模块限定名查找）。

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-expression \
    myapp.queries.top_users --host localhost --database test_db --user root --password password
```

专属参数：`-e EXAMPLE`、`--describe`、`--dry-run`、`--list`、`--force`、`--explain`、`--dialect-version`、`--param KEY=VALUE`。

## named-procedure — 执行命名过程

执行 **named-expression 框架**的命名过程（Python 类，**非 SQL 存储过程**）。

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-procedure \
    myapp.procedures.monthly_report --host localhost --database test_db --user root --password password \
    --param month=2026-03
```

> ClickHouse 不支持 SQL `CREATE PROCEDURE`/`CALL`（见 [不支持的功能](../capabilities/unsupported.md)）。`named-procedure` 是核心库 Python 层的可调用对象框架，与 SQL 存储过程无关。

专属参数：`--describe`、`--dry-run`、`--list`、`--transaction {auto,step,none}`（注意 ClickHouse 无事务，`--transaction` 仅控制执行编排，不提供回滚）、`--param`。

## named-procedure-graph — 执行命名过程图

执行由多个命名过程组成的过程图（DAG 编排）。参数同 `named-procedure`。

## named-migration — 执行命名迁移

执行命名迁移的 UP/DOWN（核心库迁移框架，DDL 版本管理）。

```bash
$ python -m rhosocial.activerecord.backend.impl.clickhouse named-migration \
    myapp.migrations.create_users --host localhost --database test_db --user root --password password
```

专属参数：`--describe`、`--dry-run`、`--list`、`--force`、`--explain`。

## 测试

CLI 黑盒测试在 `tests/rhosocial/activerecord_clickhouse_test/feature/backend/cli/test_cli_blackbox.py`，CI 已覆盖。

## 下一步

- [连接配置](../installation/configuration.md)
- [测试配置](../testing/README.md)
