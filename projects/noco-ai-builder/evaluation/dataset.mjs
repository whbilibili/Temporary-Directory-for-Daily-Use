import { readFileSync } from 'node:fs';
import { z } from 'zod';
import { digest, readMaterials } from './evidence.mjs';

const nonempty = z.string().min(1);
export const seedSchema = z.object({
  case_id: z.string().regex(/^[A-Z]+-\d{3}$/), case_version: nonempty, case_name: nonempty,
  category: nonempty, business_domain: nonempty, complexity: z.enum(['L1','L2','L3']), priority: z.enum(['P0','P1','P2']),
  dataset_split:z.literal('development'), scenario_family:nonempty, is_golden_seed:z.literal(true), is_regression:z.boolean(),
  review_status:z.literal('pending_human_review'), evaluation_mode:z.enum(['plan','e2e']), capability_tags:z.array(nonempty).min(1),
  user_input:nonempty.max(4500), conversation_context:z.array(nonempty), user_response_script:z.object({}).passthrough(),
  environment:z.object({}).passthrough(), expected_behavior:z.object({}).passthrough(), expected_final_state:z.object({}).passthrough(),
  acceptable_variations:z.object({}).passthrough(), prohibited_behaviors:z.object({}).passthrough(),
  assertions:z.array(z.object({assertion_id:nonempty,importance:z.enum(['critical','general','redline']),description:nonempty}).passthrough()).min(1),
  metric_applicability:z.object({}).passthrough(), expected_terminal_state:nonempty,
  source:z.object({file:nonempty,line:z.number().int().positive(),excerpt:nonempty,excerpt_sha256:z.string().length(64)}),
  source_sections:z.record(z.string(),z.string()),
});

export function readGoldenSeeds(materials = readMaterials()) {
  const data = readFileSync(new URL('./datasets/golden_seeds.jsonl', import.meta.url), 'utf8').trim().split('\n');
  const cases = new Map();
  for (const line of data) {
    const seed = seedSchema.parse(JSON.parse(line));
    const source = materials.contents.get(seed.source.file)?.toString('utf8');
    const raw = seed.source.excerpt;
    if (!source?.includes(raw) || !raw.includes(seed.user_input) || digest(raw) !== seed.source.excerpt_sha256 ||
        cases.has(seed.case_id) || !raw.includes(seed.case_id)) throw Error('种子与原文不符或 ID 重复：' + seed.case_id);
    cases.set(seed.case_id, seed);
  }
  return cases;
}
