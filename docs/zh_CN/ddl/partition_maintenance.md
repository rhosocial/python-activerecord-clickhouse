# 分区维护

ClickHouse 只有**单层分区**。MergeTree 家族在 `CREATE TABLE` 中通过
`PARTITION BY <expr>` 声明分区键（见[表引擎与排序键](table_engine.md)），
第一条落入某个键值的行会创建对应分区。ClickHouse 没有 `SUBPARTITION BY`，
没有具名的 `PARTITION ... VALUES LESS THAN` 边界，因此也不存在分区树：
一张表的所有分区都是同级，按服务器从键表达式推导、并在
`system.parts.partition_id` 中报告的 id 来寻址。

因此 `ALTER TABLE` 只有三个维护动词：

```sql
ALTER TABLE visits DROP PARTITION ID '202601';
ALTER TABLE visits DETACH PARTITION ID '202601';
ALTER TABLE visits ATTACH PARTITION ID '202601';
```

后端通过 `backend.partition_maintenance` 提供这三个动词，以及保留策略真正
需要的读取入口。该服务不内置任何表名或保留策略：维护哪些表、保留多久，
属于应用层的决定。

## 列出分区

`list()` 返回自省器（introspector）的结果——每个分区 id 一条
`ClickHousePartitionInfo`，只聚合 active part——因此两个入口不会给出不同答案：

```python
from rhosocial.activerecord.backend.impl.clickhouse.backend import ClickHouseBackend
from rhosocial.activerecord.backend.impl.clickhouse.config import ClickHouseConnectionConfig

config = ClickHouseConnectionConfig(
    host="localhost", port=8123, database="analytics",
    username="root", password="password",
)
backend = ClickHouseBackend(connection_config=config)
backend.connect()
backend.introspect_and_adapt()

service = backend.partition_maintenance
for partition in service.list("visits"):
    print(partition.partition_id, partition.partition, partition.row_count)
```

`partition_id` 正是三个维护方法接收的值。`partition` 是可读的键值
（对 `toYYYYMM(created_at)` 而言是 `'202601'`）；没有 `PARTITION BY` 的表
只有唯一的 `'all'` 分区。传 `database` 可显式指定 ClickHouse 数据库，
省略时使用当前连接的数据库。

自省器会缓存这份列表。如果分区是在助手之外被改动的——例如直接通过
`backend.execute` 执行原始 `ALTER TABLE`，或同一服务器上的另一个进程——
请传 `refresh=True` 重新读取服务器：

```python
service.list("visits", refresh=True)
```

## 删除、分离与重新附加

```python
service.drop("visits", "202601")     # 删除分区及其数据
service.detach("visits", "202601")   # 移到一边，数据仍保留在磁盘上
service.attach("visits", "202601")   # 把分离的分区重新接回
```

`drop` 正是分区存在的意义：服务器把该分区的 part 标记为 inactive 并在后台
删除，而不是逐行删除。`detach` 与 `attach` 是一对：后者从表的 `detached/`
目录读回分区并把行归还给表。一次助手调用就是一条语句，因为 ClickHouse 没有
事务；分区变更成功后还会清除该表的自省缓存，使下一次 `list()` 描述服务器
当前的真实状态。

如果调用方把动词保存在配置中，可以按名称分派：

```python
service.execute("detach", "visits", "202601")
```

## CREATE TABLE / DROP TABLE 计划

`suggest_create_table` 与 `suggest_drop_table` 除了扁平的语句链之外，还会返回一份有序计划。
两者的答案都带 `steps`、`failure_policy`、`advisories`；DROP 答案还带
`sequence_dispositions`。

```python
from rhosocial.activerecord.backend.suggestion import CreateTableRequest, DropTableRequest

create = dialect.suggest_create_table(CreateTableRequest(table=table))
drop = dialect.suggest_drop_table(
    DropTableRequest(table=table, inbound_foreign_keys=("mv_visits.order_id",))
)
```

每个步骤的 `role` 取自封闭的 `TableStepRole` 词表：

| 角色 | ClickHouse 的计划 |
|------|-------------------|
| `GENERATED_KEY_OBJECT` | 从不出现：整数主键是客户端生成的 snowflake id，内嵌在存储类型中，不是服务器对象。 |
| `TABLE` | 表本身；索引、表注释和 `PARTITION BY` 都在这一条语句里。 |
| `PARTITION_CHILD` | 从不出现：ClickHouse 划分的是同一张表内的 part，不是子表。 |
| `INDEX` / `COMMENT` | 仅在布局不内联时出现。ClickHouse 内联跳数索引和表注释，因此它们留在 `TABLE` 步骤中。 |
| `CONSTRAINT` | 从不出现：ClickHouse 不强制表约束或外键。请求 `constraints` 属性会以该原因报告为未兑现。 |
| `DEPENDENT_CONSTRAINT` | 调用方指名的依赖对象，排在表之前。 |
| `SEQUENCE` | 从不规划：ClickHouse 没有 sequence 对象。 |

`failure_policy` 取决于链的长度。单步答案是 `SINGLE_STATEMENT`；多步链答案是
`STOP_AND_REPORT`，因为 ClickHouse 没有 ACID DDL，无法回滚先前的步骤。这样的链仍会返回
——它会被执行——同时带三条提示：`NON_TRANSACTIONAL_CHAIN`（无法回滚）、
`EXTERNAL_INTERFERENCE`（其它会话可能看到或改动半完成的 schema）和
`NO_SUCCESS_GUARANTEE`（前面的步骤不保证后面的步骤成功）。DROP 计划是创建顺序的反向：
先依赖对象，再删表。

尽管 ClickHouse 没有 sequence，`sequence_dispositions` 仍会报告：以 owned 传入的名字为
`KEPT`（不会随表删除），以 external 传入的为 `EXTERNAL_OWNER`。永远不会规划
`DROP SEQUENCE` 步骤，因为引擎没有这个对象。

被拒绝的答案不带语句，而是带 `alternatives` 与 `reason`。例如请求 `IDENTITY` 生成键会得到
`none / unsupported`，唯一替代是 `CLIENT`，并说明 id 在 INSERT 之前就已赋值。

CLI 以 `partition plan --op build`（`PARTITION BY` 子句）以及 `partition plan` /
`partition apply --op table_drop` 暴露同一对能力，见 [CLI 用法](../cli/README.md)。

## ClickHouse 没有的能力

上面的三个动词就是完整清单。不存在 `ADD PARTITION`，因为分区随第一条行
自动产生；`TRUNCATE PARTITION` 的替代写法是
`ALTER TABLE ... DELETE IN PARTITION ID ... WHERE ...`；也不存在
`REORGANIZE`、`EXCHANGE`、`COALESCE`、`REMOVE PARTITIONING` 或
`SUBPARTITION BY`。`execute()` 对其他任何动词抛出 `UnsupportedFeatureError`，
dialect 的支持开关也给出同样的答案：
`supports_subpartitioning()`、`supports_range_table_partitioning()`、
`supports_list_table_partitioning()`、`supports_hash_table_partitioning()`
均为 `False`，而 `supports_drop_partition()`、`supports_detach_partition()`、
`supports_attach_partition()` 为 `True`。对引擎没有对应语句的那些动作开关
——`supports_add_partition()`、`supports_truncate_partition()`、
`supports_split_partition()`、`supports_merge_partition()`、
`supports_exchange_partition()`、`supports_reorganize_partition()`、
`supports_coalesce_partition()`、`supports_analyze_partition()`、
`supports_check_partition()`、`supports_optimize_partition()`、
`supports_rebuild_partition()`、`supports_repair_partition()`、
`supports_remove_partitioning()`——一律声明并返回 `False`，而不是缺席，
这样调用方可以逐个询问整族名字并得到确定的答案。这里不做任何模拟，也不会渲染服务器
会拒绝的语句。

> ⚠️ 分区 id 由服务器分配。这些助手只作用于已经存在的分区；ClickHouse
> 无法预先创建一个空分区。某个键值第一次写入时会自动产生对应分区，
> 因此写路径之前没有 `ensure()` 需要调用。
