# 工具契约模板
name / contract_version / 所属任务 / 优先级证据 / 粒度理由 / 非职责 / 接入形式
主体由哪一可信层提供｜租户与父子对象检查｜对象引用来源/时效｜scope/角色｜副作用/间接影响｜现有授权如何绑定请求
inputSchema（完整JSON Schema，required、default、enum、additionalProperties、数组/分页上限、动态config二级schema来源）
outputSchema（成功/失败envelope、逐项状态、partial/unknown_effect、cursor/截断、request/operation IDs、version）
成功例子｜失败例子｜至少一调用例子；使用合成数据并标注，不拿真实ID写测试。
并发原子版本条件｜幂等key作用域/请求hash/保留期/事件去重｜可重试条件/收据优先｜回读证明｜敏感值/日志策略
内部API/真实源码路径行号/commit；缺上下文写[待定位]。验收断言：契约/权限/边界/并发/故障/任务端到端。

