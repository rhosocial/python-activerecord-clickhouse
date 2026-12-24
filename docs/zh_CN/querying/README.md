# 查询

本节说明 ClickHouse 后端的查询构建，重点是 ClickHouse 列式复合类型与 JSON 函数族。

- [JSON 查询](json.md)：`JSONExtract*` 函数族
- [数组、Map、Tuple](arrays_maps.md)：列式复合类型查询
- [两个时刻之间的带符号秒数](seconds_between.md)：`seconds_between` 节点以毫秒 `dateDiff` 渲染
- [EXPLAIN 查询计划](explain.md)：ClickHouse 返回的计划文本与承载它的类型化结果
