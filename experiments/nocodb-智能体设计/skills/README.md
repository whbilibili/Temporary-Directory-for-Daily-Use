# NocoDB 项目内Skill

- nocodb-cli：用户提供的SKILL.md与scripts/noco.sh原样复制；未执行安装，未配置Token，未运行CLI。它的接口断言必须与当前部署核对，不代替真实MCP schema。
- nocodb-mcp：当前连接generateSkillGuide生成的指南快照，带stamp，未手改。scope.md包含该凭据可达范围，可能大于评测授权；本轮仅允许wdpr1jzl。每次接入刷新scope并比对stamp。
- provenance.json：文件哈希与来源。没有复制秘密Token。

正式模型比较按任务选相同知识节选，公开工具条件统一；不能只给某个候选整份Skill。CLI作为备用接口，主评测不依赖本机shell或用户全局安装。
