#!/usr/bin/env node
import { randomInt } from 'node:crypto';
import { parseArgs } from 'node:util';
import { pathToFileURL } from 'node:url';

// All bit strings and numerical line arrays run from bottom to top.
export const TRIGRAMS = Object.freeze({
  乾: '111', 兑: '110', 离: '101', 震: '100',
  巽: '011', 坎: '010', 艮: '001', 坤: '000',
});

// King Wen order; each row is name, lower trigram, upper trigram.
// Cross-check: https://zh.wikisource.org/zh/周易 (table read 2026-09-22).
const rows = `
乾 乾 乾
坤 坤 坤
屯 震 坎
蒙 坎 艮
需 乾 坎
讼 坎 乾
师 坎 坤
比 坤 坎
小畜 乾 巽
履 兑 乾
泰 乾 坤
否 坤 乾
同人 离 乾
大有 乾 离
谦 艮 坤
豫 坤 震
随 震 兑
蛊 巽 艮
临 兑 坤
观 坤 巽
噬嗑 震 离
贲 离 艮
剥 坤 艮
复 震 坤
无妄 震 乾
大畜 乾 艮
颐 震 艮
大过 巽 兑
坎 坎 坎
离 离 离
咸 艮 兑
恒 巽 震
遯 艮 乾
大壮 乾 震
晋 坤 离
明夷 离 坤
家人 离 巽
睽 兑 离
蹇 艮 坎
解 坎 震
损 兑 艮
益 震 巽
夬 乾 兑
姤 巽 乾
萃 坤 兑
升 巽 坤
困 坎 兑
井 巽 坎
革 离 兑
鼎 巽 离
震 震 震
艮 艮 艮
渐 艮 巽
归妹 兑 震
丰 离 震
旅 艮 离
巽 巽 巽
兑 兑 兑
涣 坎 巽
节 兑 坎
中孚 兑 巽
小过 艮 震
既济 离 坎
未济 坎 离
`.trim().split('\n');

export const HEXAGRAMS = Object.freeze(rows.map((row, index) => {
  const [name, lower, upper] = row.split(' ');
  return Object.freeze({
    number: index + 1, name, lower, upper,
    bits_bottom_up: TRIGRAMS[lower] + TRIGRAMS[upper],
    symbol: String.fromCodePoint(0x4dc0 + index),
  });
}));
const byBits = new Map(HEXAGRAMS.map(h => [h.bits_bottom_up, h]));

function lineLabel(position, yang) {
  const nature = yang ? '九' : '六';
  if (position === 1) return `初${nature}`;
  if (position === 6) return `上${nature}`;
  return nature + ['二', '三', '四', '五'][position - 2];
}

export function analyzeLines(lines) {
  if (!Array.isArray(lines) || lines.length !== 6 ||
      lines.some(value => !Number.isInteger(value) || ![6, 7, 8, 9].includes(value))) {
    throw new Error('须提供从初爻到上爻的六个整数，每个只能为 6、7、8、9。');
  }
  const baseBits = lines.map(n => n % 2).join('');
  const changedBits = lines.map(n => n === 6 ? 1 : n === 9 ? 0 : n % 2).join('');
  const base = byBits.get(baseBits);
  const changed = byBits.get(changedBits);
  if (!base || !changed) throw new Error('卦表不完整。');
  const moving = lines.flatMap((n, i) => n === 6 || n === 9 ? [i + 1] : []);
  const detail = lines.map((value, i) => ({
    position: i + 1,
    label: lineLabel(i + 1, value % 2 === 1),
    value,
    nature: ({ 6: '老阴', 7: '少阳', 8: '少阴', 9: '老阳' })[value],
    moving: moving.includes(i + 1),
  }));
  return {
    values_bottom_up: [...lines],
    base,
    moving_positions: moving,
    moving_labels: detail.filter(line => line.moving).map(line => line.label),
    changed,
    has_change: moving.length > 0,
    special_text: moving.length === 6 && base.number === 1 ? '乾用九' :
      moving.length === 6 && base.number === 2 ? '坤用六' : null,
    lines_bottom_up: detail,
    diagram_top_down: [...detail].reverse().map(line =>
      `${line.label} ${line.value % 2 ? '━━━━━━' : '━━  ━━'}${line.moving ? ' 动' : ''}`),
  };
}

export function fromHexagram(number, moving) {
  if (!Number.isInteger(number) || number < 1 || number > 64) {
    throw new Error('卦号须为 1–64 的整数。');
  }
  if (!Array.isArray(moving) || moving.some(n => !Number.isInteger(n) || n < 1 || n > 6) ||
      new Set(moving).size !== moving.length) {
    throw new Error('须明确动爻；位置为不重复的 1–6，明确无动爻时传空数组。');
  }
  return HEXAGRAMS[number - 1].bits_bottom_up.split('').map((bit, i) =>
    moving.includes(i + 1) ? (bit === '1' ? 9 : 6) : (bit === '1' ? 7 : 8));
}

export function coinValue(record) {
  if (typeof record !== 'string' || !/^[HT]{3}$/.test(record)) {
    throw new Error('每次三钱记录须为三个 H/T，例如 HHT；H=3，T=2。');
  }
  return [...record].reduce((sum, face) => sum + (face === 'H' ? 3 : 2), 0);
}

export function analyzeCoins(records) {
  if (!Array.isArray(records) || records.length !== 6) {
    throw new Error('须提供从初爻到上爻的六组三钱记录。');
  }
  return analyzeLines(records.map(coinValue));
}

export function castCoins() {
  const records = Array.from({ length: 6 }, () =>
    Array.from({ length: 3 }, () => randomInt(2) === 1 ? 'H' : 'T').join(''));
  return { records, analysis: analyzeCoins(records) };
}

function integerList(text) {
  if (typeof text !== 'string' || !/^\d+(\s*,\s*\d+)*$/.test(text.trim())) {
    throw new Error('使用逗号分隔的整数；不得留空、带小数或遗漏数值。');
  }
  return text.trim().split(',').map(Number);
}

const HELP = `周易卦象工具（Node.js 18+，不联网、不保存记录）
  --cast coins                      明确生成一次三钱卦
  --lines 7,7,9,7,7,7                已有六个数值，自下而上
  --coins HTT,HTT,HHH,HTT,HTT,HTT    已有六次投掷，H=3、T=2
  --hexagram 1 --moving 3            已有卦号与动爻
  --hexagram 1 --moving none         明确没有动爻
  --help                            使用说明
以上四种输入互斥；不提供输入时只显示帮助，不自动起卦。`;

export function runCli(args) {
  const { values, tokens } = parseArgs({ args, strict: true, allowPositionals: false,
    tokens: true, options: {
      cast: { type: 'string' }, lines: { type: 'string' }, coins: { type: 'string' },
      hexagram: { type: 'string' }, moving: { type: 'string' }, help: { type: 'boolean' },
    } });
  const optionNames = tokens.filter(t => t.kind === 'option').map(t => t.name);
  if (new Set(optionNames).size !== optionNames.length) throw new Error('同一参数不得重复。');
  if (values.help || args.length === 0) return HELP;
  const modes = ['cast', 'lines', 'coins', 'hexagram'].filter(key => values[key] !== undefined);
  if (modes.length !== 1) throw new Error('须且只能选择一种输入方式。');
  if (values.moving !== undefined && values.hexagram === undefined) {
    throw new Error('--moving 只能配合 --hexagram。');
  }
  let analysis, records, method;
  if (values.cast !== undefined) {
    if (values.cast !== 'coins') throw new Error('本版仅支持 --cast coins；没有实现完整蓍草法。');
    ({ analysis, records } = castCoins());
    method = 'three-coins-os-random';
  } else if (values.lines !== undefined) {
    analysis = analyzeLines(integerList(values.lines));
    method = 'user-supplied-line-values';
  } else if (values.coins !== undefined) {
    records = values.coins.split(',').map(record => record.trim().toUpperCase());
    analysis = analyzeCoins(records);
    method = 'user-supplied-three-coins';
  } else {
    const numbers = integerList(values.hexagram);
    if (numbers.length !== 1) throw new Error('只能提供一个本卦卦号。');
    if (values.moving === undefined) throw new Error('动爻信息缺失；若确无动爻，请用 --moving none。');
    const moving = values.moving === 'none' ? [] : integerList(values.moving);
    analysis = analyzeLines(fromHexagram(numbers[0], moving));
    method = 'user-supplied-hexagram-and-moving-lines';
  }
  return JSON.stringify({
    schema_version: 1,
    processed_at_utc: new Date().toISOString(),
    method,
    line_order: 'bottom-to-top (初、二、三、四、五、上)',
    ...(records ? {
      coin_convention: 'H=3,T=2; independent fair coins for program generation',
      coin_records_bottom_up: records,
    } : {}),
    ...analysis,
    interpretation_policy: '经传义理参读，见 references/divination.md；之卦并非确定的未来。',
    source_index_url: 'https://zh.wikisource.org/zh/周易',
  }, null, 2);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    console.log(runCli(process.argv.slice(2)));
  } catch (error) {
    console.error(`输入错误：${error.message}`);
    process.exitCode = 2;
  }
}
