import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { HEXAGRAMS, analyzeLines, fromHexagram, coinValue, analyzeCoins, runCli } from './cast_hexagram.mjs';

const skillDir = resolve(dirname(fileURLToPath(import.meta.url)), '..');

test('all 64 mappings match the independently transcribed public trigram matrix', () => {
  // Rows: lower trigram; columns: upper trigram. Source: 周易六十四卦速查表.
  const names = ['乾', '兑', '离', '震', '巽', '坎', '艮', '坤'];
  const matrix = [
    [1,43,14,34,9,5,26,11], [10,58,38,54,61,60,41,19],
    [13,49,30,55,37,63,22,36], [25,17,21,51,42,3,27,24],
    [44,28,50,32,57,48,18,46], [6,47,64,40,59,29,4,7],
    [33,31,56,62,53,39,52,15], [12,45,35,16,20,8,23,2],
  ];
  assert.equal(HEXAGRAMS.length, 64);
  assert.equal(new Set(HEXAGRAMS.map(h => h.bits_bottom_up)).size, 64);
  matrix.forEach((row, lower) => row.forEach((number, upper) => {
    assert.equal(HEXAGRAMS[number - 1].lower, names[lower]);
    assert.equal(HEXAGRAMS[number - 1].upper, names[upper]);
  }));
});

test('known orientation and transitions including the earlier 乾九三 example', () => {
  for (const [lines, base, changed] of [
    [[7,7,9,7,7,7],1,10], [[7,7,7,8,8,8],11,11],
    [[8,8,8,7,7,7],12,12], [[7,8,7,8,7,8],63,63],
    [[8,7,8,7,8,7],64,64], [[6,8,8,8,8,8],2,24],
  ]) {
    const result = analyzeLines(lines);
    assert.equal(result.base.number, base);
    assert.equal(result.changed.number, changed);
  }
  const qian = analyzeLines([7,7,9,7,7,7]);
  assert.deepEqual(qian.moving_labels, ['九三']);
  assert.match(qian.diagram_top_down[0], /^上九/);
  assert.match(qian.diagram_top_down[5], /^初九/);
});

test('exhaustive 4096 line states: flips, round trip, and coverage', () => {
  const transitions = new Set();
  for (let encoded = 0; encoded < 4096; encoded++) {
    let value = encoded;
    const lines = Array.from({ length: 6 }, () => {
      const line = 6 + value % 4;
      value = Math.floor(value / 4);
      return line;
    });
    const before = [...lines];
    const result = analyzeLines(lines);
    assert.deepEqual(lines, before);
    assert.deepEqual(fromHexagram(result.base.number, result.moving_positions), lines);
    const restored = analyzeLines(fromHexagram(result.changed.number, result.moving_positions));
    assert.equal(restored.changed.number, result.base.number);
    result.lines_bottom_up.forEach((line, i) => {
      assert.equal(result.base.bits_bottom_up[i], [7,9].includes(lines[i]) ? '1' : '0');
      assert.equal(result.changed.bits_bottom_up[i], [6,7].includes(lines[i]) ? '1' : '0');
      assert.equal(line.moving, lines[i] === 6 || lines[i] === 9);
    });
    transitions.add(`${result.base.number}:${result.changed.number}`);
  }
  assert.equal(transitions.size, 4096);
});

test('all eight coin combinations have the exact 1:3:3:1 distribution', () => {
  const counts = { 6: 0, 7: 0, 8: 0, 9: 0 };
  for (const record of ['TTT','TTH','THT','HTT','THH','HTH','HHT','HHH']) {
    counts[coinValue(record)]++;
  }
  assert.deepEqual(counts, { 6: 1, 7: 3, 8: 3, 9: 1 });
  assert.equal(analyzeCoins(['HTT','HTT','HHH','HTT','HTT','HTT']).changed.number, 10);
});

test('six moving lines, special texts, and all static lines', () => {
  assert.equal(analyzeLines([9,9,9,9,9,9]).special_text, '乾用九');
  assert.equal(analyzeLines([9,9,9,9,9,9]).changed.number, 2);
  assert.equal(analyzeLines([6,6,6,6,6,6]).special_text, '坤用六');
  assert.equal(analyzeLines([6,6,6,6,6,6]).changed.number, 1);
  assert.equal(analyzeLines([6,9,6,9,6,9]).special_text, null);
  for (let number = 1; number <= 64; number++) {
    const result = analyzeLines(fromHexagram(number, []));
    assert.equal(result.changed.number, number);
    assert.equal(result.has_change, false);
    assert.deepEqual(result.moving_positions, []);
  }
});

test('invalid, missing, duplicate and mixed inputs are rejected without casting', () => {
  for (const values of [[], [6,7,8], [6,7,8,9,6,10], ['7',7,7,7,7,7], [7.5,7,7,7,7,7]]) {
    assert.throws(() => analyzeLines(values));
  }
  for (const moving of [undefined, [0], [7], [1,1], [1.5]]) {
    assert.throws(() => fromHexagram(1, moving));
  }
  for (const args of [
    ['--hexagram','1'], ['--hexagram','65','--moving','none'],
    ['--hexagram','1','--moving','3,3'], ['--lines','7,7,7,7,7,'],
    ['--lines','7,7,7,7,7,7.0'], ['--coins','HHH,TTT'],
    ['--cast','yarrow'], ['--lines','7,7,7,7,7,7','--cast','coins'],
    ['--moving','3'], ['--hexagram','1','--moving',''],
    ['--lines','7,7,7,7,7,7','--lines','8,8,8,8,8,8'], ['--seed','1'],
  ]) assert.throws(() => runCli(args), JSON.stringify(args));
  assert.throws(() => coinValue('HHX'));
  assert.match(runCli([]), /不自动起卦/);
});

test('CLI records provenance and original tosses; smoke generation is test data only', () => {
  const manual = JSON.parse(runCli(['--hexagram','1','--moving','3']));
  assert.equal(manual.method, 'user-supplied-hexagram-and-moving-lines');
  assert.deepEqual(manual.values_bottom_up, [7,7,9,7,7,7]);
  const generated = JSON.parse(runCli(['--cast','coins']));
  assert.equal(generated.method, 'three-coins-os-random');
  assert.equal(generated.coin_records_bottom_up.length, 6);
  assert.deepEqual(generated.values_bottom_up, generated.coin_records_bottom_up.map(coinValue));
  const invalid = spawnSync(process.execPath, [resolve(skillDir, 'scripts/cast_hexagram.mjs'), '--hexagram', '1'], { encoding: 'utf8' });
  assert.equal(invalid.status, 2);
  assert.equal(invalid.stdout, '');
  assert.match(invalid.stderr, /动爻信息缺失/);
});

test('all documented local Markdown links resolve and all 64 index rows agree', () => {
  const markdown = [resolve(skillDir, 'SKILL.md'), ...readdirSync(resolve(skillDir, 'references'))
    .filter(name => name.endsWith('.md')).map(name => resolve(skillDir, 'references', name))];
  for (const path of markdown) {
    const content = readFileSync(path, 'utf8');
    for (const match of content.matchAll(/\]\(([^)]+)\)/g)) {
      if (/^https?:/.test(match[1])) continue;
      assert.ok(existsSync(resolve(dirname(path), match[1].split('#')[0])), `${path}: ${match[1]}`);
    }
  }
  const index = readFileSync(resolve(skillDir, 'references/hexagram-index.md'), 'utf8');
  const entries = [...index.matchAll(/^\| (\d+) \| ([^|]+) \| ([^／]+)／([^ |]+) \|/gm)];
  assert.equal(entries.length, 64);
  for (const [, id, name, lower, upper] of entries) {
    const hexagram = HEXAGRAMS[Number(id) - 1];
    assert.equal(name.trim(), hexagram.name);
    assert.equal(lower.trim(), hexagram.lower);
    assert.equal(upper.trim(), hexagram.upper);
  }
});
