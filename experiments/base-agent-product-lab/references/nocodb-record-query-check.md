# db_record_list示例技术核对

日期2026-10-12。仅核验公开文档，不证明2025年ABS实际版本/内部接口。

## 官方来源
- [REST APIs](https://nocodb.com/docs/apis-and-mcp/rest-apis)：where使用括号表达式如`(colName,eq,colValue)`；一般查询参数表列有limit默认值。页面更新于2026-10-10，不能倒推ABS历史接口。
- [NocoDB v2 Data API](https://nocodb.com/apis/v2/data)：记录列表分页返回，含list/pageInfo，说明pageSize默认25；与通用文档默认值不同，按具体版本与端点核验。
- [旧0.109.7 REST APIs](https://docs.nocodb.com/0.109.7/developer-resources/rest-apis/)：记录列表路径是`/api/v1/db/data/{orgs}/{projectName}/{tableName}`。用户示例路径不作为经核验的官方/ABS契约。

## 结论
不沿用“where必为JSON”“不传limit整表返回”“描述简单必然误调用”“API必然只返回数组”等绝对表述。
保留设计问题：Agent调用边界需清楚、参数需可校验、查询和响应需预算、结果需记录与分页信息。
JSON过滤条件可以是自定义工具的中间表示，由内部函数或适配器校验并转换，不让模型自行猜底层语法。
敏感数据授权与limit分别约束；行数limit并不保证避免底层全表扫描。
