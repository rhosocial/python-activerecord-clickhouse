# 目录

* [rhosocial-activerecord ClickHouse 后端文档](README.md)

## 简介

* [概述](introduction/README.md)
* [与核心库的关系](introduction/relationship.md)
* [支持版本](introduction/supported_versions.md)
* [能力边界与快速失败](introduction/capability_boundaries.md)

## 安装

* [安装](installation/README.md)
* [安装指南](installation/installation.md)
* [连接配置](installation/configuration.md)

## 快速入门

* [快速入门](getting_started/README.md)
* [快速开始](getting_started/quick_start.md)
* [第一个 CRUD 应用](getting_started/first_crud.md)

## 模型定义

* [模型定义](modeling/README.md)
* [字段类型映射](modeling/field_types.md)
* [Nullable 与可选字段](modeling/nullable.md)

## 查询

* [查询](querying/README.md)
* [JSON 查询](querying/json.md)
* [数组、Map、Tuple](querying/arrays_maps.md)
* [两个时刻之间的带符号秒数](querying/seconds_between.md)
* [EXPLAIN 查询计划](querying/explain.md)

## DDL

* [DDL](ddl/README.md)
* [表引擎与排序键](ddl/table_engine.md)
* [分区维护](ddl/partition_maintenance.md)
* [跳数索引](ddl/skip_indexes.md)

## 迁移

* [ClickHouse 后端的迁移](migration/README.md)
* [可运行的迁移示例](../examples/migration/README.md)

## 能力特性

* [能力特性](capabilities/README.md)
* [客户端雪花 ID](capabilities/snowflake_ids.md)
* [变更（UPDATE/DELETE）](capabilities/mutations.md)
* [不支持的功能](capabilities/unsupported.md)

## 自省

* [数据库自省](introspection/README.md)

## 命令行

* [CLI 用法](cli/README.md)
* [查看方言支持情况](cli.md)

## 测试

* [测试配置](testing/README.md)
