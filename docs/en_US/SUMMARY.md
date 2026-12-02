# Table of Contents

* [rhosocial-activerecord ClickHouse Backend Documentation](README.md)

## Introduction

* [Overview](introduction/README.md)
* [Relationship with the core library](introduction/relationship.md)
* [Supported versions](introduction/supported_versions.md)
* [Capability boundaries & fail-fast](introduction/capability_boundaries.md)

## Installation

* [Installation guide](installation/installation.md)
* [Connection configuration](installation/configuration.md)

## Getting Started

* [Quick start](getting_started/quick_start.md)
* [First CRUD application](getting_started/first_crud.md)

## Modeling

* [Field type mapping](modeling/field_types.md)
* [Nullable & optional fields](modeling/nullable.md)

## Querying

* [JSON queries](querying/json.md)
* [Arrays, Maps, Tuples](querying/arrays_maps.md)
* [Signed seconds between two instants](querying/seconds_between.md)

## DDL

* [Table engines & sorting key](ddl/table_engine.md)
* [Partition maintenance](ddl/partition_maintenance.md)
* [Skip indexes](ddl/skip_indexes.md)

## Migrations

* [Migrations on the ClickHouse backend](migration/README.md)
* [Runnable migration examples](../examples/migration/README.md)

## Capabilities

* [Client-side snowflake IDs](capabilities/snowflake_ids.md)
* [Mutations (UPDATE/DELETE)](capabilities/mutations.md)
* [Unsupported features](capabilities/unsupported.md)

## Introspection

* [Database introspection](introspection/README.md)

## Command Line

* [CLI usage](cli/README.md)
* [Inspecting Dialect Support](cli.md)

## Testing

* [Test configuration](testing/README.md)

## Runnable Examples

* [Examples index](../examples/README.md)
* [Chapter 3 — Connection](../examples/chapter_03_connection/README.md)
* [Chapter 4 — Modeling](../examples/chapter_04_modeling/README.md)
* [Chapter 6 — DDL](../examples/chapter_06_ddl/README.md)
* [Chapter 8 — Introspection](../examples/chapter_08_introspection/README.md)
