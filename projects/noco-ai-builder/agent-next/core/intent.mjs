// Only an independently validated confirmation can select the execution route.
export const routes = ['none', 'clarify', 'read', 'plan', 'plan_read', 'operate'];
// 只有纯对话轮不连环境；其余轮次统一只挂发现入口，工具面不再由路由决定。
export const usesMcp = route => route !== 'none';
export const escalatable = route => !usesMcp(route);
export const escalationRoute = () => 'read';

// A planning turn starts without the environment. This tool lets the model ask for it
// inside the same turn instead of letting a misroute end the run.
export const environmentTool = {
  name: 'request_environment',
  description: '当前轮次尚未连接真实 NocoDB 环境，可见工具只有方案提交。需要查询实际应用结构、读取真实数据，或用户要求实际执行修改时调用本工具，Runtime 会在同一轮接通环境并继续，不需要用户重新发问。没有环境访问需求时不要调用。',
  inputSchema: {
    type: 'object',
    properties: { reason: { type: 'string', description: '需要访问真实环境的简短原因。' } },
    required: ['reason'], additionalProperties: false,
  },
};

export function hasCurrentTarget(history) {
  // Look only at the latest business turn with an unambiguous, successfully read target.
  const results = new Map(history.filter(m=>m.type==='tool' && m.status!=='error').map(m=>[m.tool_call_id,m]));
  for (const message of history.toReversed()) {
    const ids = new Set((message.tool_calls ?? []).filter(c=>results.has(c.id))
      .map(c => c.name === 'callTool' ? c.args.arguments?.baseId : c.args.baseId).filter(Boolean));
    if (ids.size) return ids.size === 1;
  }
  const answer = history.findLast(m => m.type==='ai' && !m.tool_calls?.length)?.text ?? '';
  const listing = history.findLast(m=>m.type==='tool' && m.name==='listBases' && m.status!=='error');
  if (!listing || !answer) return false;
  try {
    const result = JSON.parse(listing.text);
    const data = result.structuredContent ?? JSON.parse(result.content.find(b=>b.type==='text').text);
    const rows = [data,data?.bases,data?.resources,data?.list,data?.items,data?.data].find(Array.isArray) ?? [];
    return rows.filter(r=>typeof r.id==='string' && answer.includes(r.id)).length===1;
  } catch { return false; }
}

export function classifyIntent(input, { hasTarget = false, previousReply = '' } = {}) {
  const text = input.trim().replace(/[？?！!。.]+$/u, '').trim();
  if (/^(你好呀?|您好|嗨|哈喽|谢谢|hello|hi|help|你是谁|你能做什么|怎么使用你|(?:你能)?(?:给我)?(?:讲|说)(?:一)?个笑话(?:吗)?|tell me a joke)$/iu.test(text)) return 'none';
  if (/^(当前|这个)应用(里|中)?(有|包含)?哪些(数据)?表$/u.test(text)) return hasTarget ? 'read' : 'clarify';
  if (/^(?:只读)?(?:查询|列出|查看)「[^」]{1,150}」(?:应用)?的(?:数据)?表(?:[，。].*)?$/u.test(text)) return 'read';
  if (/^(查询|列出|查看|检查)(当前)?(测试)?(工作)?空间(中|里|内|下)?的?(应用|应用列表)$/u.test(text)) return 'read';
  if (/^(?:请|帮我|帮忙|麻烦|我想|我要|需要)?(?:做|建|搭建|创建|设计|规划)[^，。；]{0,30}(?:系统|应用|平台)(?:[，。；].*)?$/u.test(text)) return 'plan';
  // A repair verb on an already-read target means execution, whatever the wording of the previous reply.
  if (hasTarget && /^(?:请)?(?:直接|继续)?(?:修复|修正|修好|改好|搞定)(?:吧|一下|下|它)?$/u.test(text) &&
      /(?:应用|表格|字段|视图|仪表盘|组件|图表|记录|报错|失败)/u.test(previousReply)) return 'operate';
  // 短确认/执行意图：只负责把工具拿出来，具体动作仍由模型判断。
  if (/^(?:确认|确定|开始|执行|动手|开工|继续)(?:吧|一下|了)?(?:方案|执行)?$/u.test(text) ||
      /^(?:就)?(?:这么|这样|按这个|按刚才说的|按上面)(?:办|做|改|来吧?)?$/u.test(text) ||
      /^(?:没问题|可以)[，,]?(?:开始|做|干|执行|动手)(?:吧)?$/u.test(text)) return 'operate';
  return null;
}

export const routerPrompt = `为 NocoDB 助手选择本轮准备方式，只返回一个标签。none 用于问候、概念或无需查询实际环境的讨论。read 用于查询实际环境或工具契约。clarify 仅用于缺少无法推断的目标或关键约束；用户要求新建完整应用或系统时一律选 plan，不得选 clarify。plan 用于纯设计和方案修订。plan_read 用于必须先查询实际环境的设计或方案修订。operate 用于按用户指令修复、修改或操作已有 NocoDB 资源，需要实际工具。用户说「修复吧」「按刚才说的改」「就这样」时，结合前文判断指代的资源和改动，明确时选 operate。用户只要求提供方案时用 plan 或 plan_read。新建完整应用、系统或平台时选 plan；修改已有资源时才选 operate。选择标签只负责准备工具，执行仍遵循现有确认和权限规则。clarify 轮不得执行写入。`;
