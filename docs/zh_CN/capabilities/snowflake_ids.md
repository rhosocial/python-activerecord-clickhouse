# 客户端雪花 ID

ClickHouse 没有 `AUTO_INCREMENT` 或 `SERIAL`，主键值需要由调用方提供。本后端在客户端用**雪花算法**生成 `Int64` 主键，在 `save()` 时回填到模型并写入。

## 工作原理

`SnowflakeIDGenerator`（`id_generator.py`）把 64 位拆为：

| 位段 | 宽度 | 含义 |
|------|------|------|
| 时间戳 | 41 bit | 毫秒级，相对自定义 epoch |
| 机器 id | 10 bit | 区分不同进程/节点 |
| 序列号 | 12 bit | 同毫秒内自增 |

- **时间敏感**：时钟回拨时会等待到追平，避免重复 id；
- **进程内单线程安全**：生成器实例维护序列号，同毫秒内可生成 4096 个 id；
- **批量生成**：`bulk_insert` 时用 `generate_id_sequence(count)` 一次性生成一批连续序列号，避免逐条开销。

## 在 save() 中的流程

```python
user = User(username="alice", email="...")
# user.id 此时是 None
user.save()
# 后端：
#   1. 检测 options.primary_key 不在 columns 中
#   2. generate_id_sequence(1) 生成雪花 id
#   3. 把 id 列拼到 INSERT 的 columns 前
#   4. 执行 INSERT
#   5. 回填 user.id
```

`backend.py` 的 `bulk_insert` / `insert` 路径均依赖核心库 dev30 的 `BulkInsertOptions.primary_key` 字段把生成的 id 传播进插入选项。

## 机器 id 配置

多节点部署时需为不同进程分配不同机器 id，避免 id 冲突。单节点开发场景用默认值即可。

## 插入读回与批量 scope

ClickHouse 没有 `RETURNING`，但本后端自行生成 `Int64` 主键并把它注入 INSERT
参数。方言的 `suggest_dml_returning` 对单列、整型、数据库生成的键报告
`LAST_INSERT_ID`：

- 单行 `save()` → `scope=SINGLE`；
- `bulk_create` → `scope=FIRST_OF_BATCH` —— 后端一次生成连续的一段 id，因此只报告
  第一个；写路径仅在模型接受连续 ID 时按 `first + j` 回填。

其他键形状回退为 `FOLLOW_UP`（自然键/调用方键，尽力而为）或 `NONE`。完整决策流程见
核心文档
[DML 写回](https://github.com/rhosocial/python-activerecord/blob/main/docs/zh_CN/backend/dml_returning.md)。

后续读取是**按操作区分**的：没有生成键的 INSERT 和 UPDATE 在写入**之后**读取行；
DELETE 则在写入**之前**读取，因为变更一旦落地该行就不复存在。读取配方放在
`follow_up` 中，携带时机（`AFTER_WRITE` / `BEFORE_WRITE`）、键来源
（`PRIMARY_KEY` / `NATURAL_KEY` / `WRITE_PREDICATE`）、列范围与批量范围。
ClickHouse 没有多语句事务，因此一致性恒为 `NONE`：这次重读是诚实的尽力而为，
并不保证行已可见。

## 与其他后端对比

| 后端 | 主键生成 |
|------|---------|
| SQLite/MySQL/PostgreSQL | 服务端 `AUTO_INCREMENT`/`SERIAL`，`last_insert_rowid()` 回取 |
| ClickHouse（本后端）| **客户端雪花 `Int64`**，写入前即已知 |

这意味着：

1. 你在 `save()` 后立即拿到 `user.id`，无需再查库；
2. id 是趋势递增的（时间高位），利于 `ORDER BY id` 排序与数据局部性；
3. id 是 `Int64`，不是字符串 UUID（如需 UUID 主键，模型用 `uuid.UUID` 类型另配）。

> 💡 *AI 提示词："雪花 id 的时钟回拨如何处理？为什么 ClickHouse 后端选择客户端生成而非服务端？"*

## 下一步

- [变更（UPDATE/DELETE）](mutations.md)
- [与核心库的关系](../introduction/relationship.md)
