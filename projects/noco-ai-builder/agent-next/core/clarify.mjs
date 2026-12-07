// 澄清轮把「需要用户回答什么」结构化提交，前端据此渲染单选/多选/文本答题卡，
// 并允许用户自由编辑答案。问题数量在 Schema 层就受限，避免一次抛出一堆问题。
export const clarifyTool = {
  name: 'submit_clarification',
  description: '在澄清轮提交需要用户回答的问题。优先用单选或多项选择并给出选项（用户也可自由编辑答案）；只有确实无法列出选项时才用 text。一次最多 4 个问题，问最关键、无法合理推断的即可。提交后停止本轮，等待用户在界面作答。',
  inputSchema: {
    type: 'object',
    properties: {
      questions: {
        type: 'array', minItems: 1, maxItems: 4,
        items: {
          type: 'object',
          properties: {
            key: { type: 'string', description: '问题的短标识，用于把用户答案映射回需求上下文' },
            question: { type: 'string', description: '需要用户回答的问题，尽量具体' },
            kind: { type: 'string', enum: ['single', 'multi', 'text'], description: 'single=单选，multi=多选，text=自由填写' },
            options: { type: 'array', maxItems: 6, items: { type: 'string' }, description: 'single/multi 的候选答案，text 可不填' },
            why: { type: 'string', description: '一句话说明为什么需要这个信息' },
          },
          required: ['key', 'question', 'kind'],
          additionalProperties: false,
        },
      },
      summary: { type: 'string', description: '一句话总结本轮澄清的目的' },
    },
    required: ['questions'],
    additionalProperties: false,
  },
};

export function validateClarification(args) {
  const questions = args?.questions;
  if (!Array.isArray(questions) || !questions.length || questions.length > 4) throw Error('一次提交 1 至 4 个问题。');
  const seen = new Set();
  for (const question of questions) {
    if (!question || typeof question !== 'object') throw Error('问题必须是对象。');
    const { key, question: text, kind, options } = question;
    if (typeof key !== 'string' || !/^[\w-]{1,64}$/.test(key) || seen.has(key)) throw Error('问题标识必须唯一且仅含字母、数字、短横线或下划线。');
    if (typeof text !== 'string' || !text.trim() || text.length > 500) throw Error('问题文本不能为空且不超过 500 字。');
    if (!['single', 'multi', 'text'].includes(kind)) throw Error('问题类型仅支持 single、multi 或 text。');
    if (kind !== 'text') {
      if (!Array.isArray(options) || options.length < 2 || options.length > 6) throw Error('单选/多选须提供 2 至 6 个选项。');
      if (options.some(option => typeof option !== 'string' || !option.trim() || option.length > 120)) throw Error('选项须为不超过 120 字的非空文本。');
    }
    seen.add(key);
  }
  return { summary: typeof args.summary === 'string' ? args.summary.slice(0, 300) : '', questions };
}

export const clarifySystemBlock = `\n\n## 本轮澄清规范（仅本轮）\n遇到需要用户决策且无法合理推断的关键信息，才调用 submit_clarification 提问，并遵循以下规则：\n1. 同一任务整体澄清不超过 2 轮；每轮问题不超过 3 个，只问真正影响方案可行性的关键点。\n2. 能列选项的用单选/多选并给出 2–6 个候选；列不出选项才用文本。用户可在界面上自由编辑答案，因此选项只是加速，不是限制。\n3. 提交问题后停止本轮，只用一句话收尾说明「请在下方作答」，不要把问题原文再复述一遍，也不要继续执行操作。\n4. 若信息仍不足以澄清、或已接近澄清上限，不要卡住：给出你自主选择的推荐方案、主要假设和影响，并继续推进；用户不认可时再调整。\n`;
