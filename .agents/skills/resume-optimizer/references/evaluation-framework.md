# Resume Evaluation Framework

Use this framework for diagnosis and JD matching. Scores support judgment; they are not scientific hiring probabilities.

## Core dimensions

| Dimension | What to inspect | Common failure |
|---|---|---|
| Positioning and fit | Target role, seniority, domain relevance, JD evidence | Generic profile or mismatched level |
| Credibility and evidence | Dates, ownership, scope, decisions, metrics, causality | Inflated claims or team results presented as personal |
| Product leadership | Problem framing, prioritization, trade-offs, roadmap, cross-functional leadership | Feature list without judgment |
| Outcomes and value | Adoption, efficiency, quality, cost, revenue, risk, user or organizational impact | Activity without result |
| Scanability and ATS | Information hierarchy, keywords, concise bullets, standard headings, single-column layout | Dense prose, decorative layout, keyword stuffing |

For a scored review, rate each dimension from 1–5 and explain the evidence. Do not calculate a precise “offer probability.”

## JD matching

1. Extract the role mission, must-have capabilities, responsibilities, preferred evidence, domain terms, and seniority signals.
2. Map every important requirement to one status:
   - **Strong evidence**: directly supported with credible examples.
   - **Partial evidence**: related experience exists but scope or result is unclear.
   - **No evidence**: not present in the supplied material.
3. Recommend ordering and wording changes using only supported evidence.
4. Put unsupported requirements in a gap list; never manufacture them to improve the score.

Suggested reporting table:

| JD requirement | Resume evidence | Status | Recommended action |
|---|---|---|---|

## B2B R&D-efficiency product signals

Look for evidence of:

- Developer journey and internal platform product design
- Requirements across engineering, QA, operations, security, and management
- CI/CD, DevOps, release governance, observability, quality, or engineering metrics
- Platform adoption, migration, standardization, enablement, and change management
- Cycle time, deployment frequency, defect escape, reliability, cost, or developer satisfaction
- Multi-team governance and the trade-off between standardization and team autonomy

Do not treat tool names alone as product expertise. Favor problem, adoption, governance, and measured effect.

## AI-platform product signals

Look for evidence of:

- Clear user problem and why AI is appropriate
- Model access, prompt/tool orchestration, RAG, agents, knowledge or data pipelines
- Evaluation design: quality, latency, reliability, safety, cost, and human feedback
- Platform abstraction, permissions, observability, multi-tenancy, and reusable capabilities
- Experiment-to-production lifecycle and adoption by real users or teams
- Business value, operational constraints, and build-versus-buy judgment

Do not infer model depth from AI vocabulary. Favor shipped capability, evaluation method, trade-offs, adoption, and value.

## Hiring-risk checks

- Overlapping or inconsistent dates
- Unexplained rapid transitions or title inflation
- Claims larger than the described authority or team context
- Percent improvements without baseline, measurement method, or ownership
- Confidential data that should be generalized
- Too many tools and too little product reasoning
- Repeated “led/owned” claims without decisions or artifacts
- Summary statements unsupported by later experience

## Finding format

For material issues, use:

```markdown
### [Priority] Finding title
- Evidence: [what appears in the resume/JD]
- Hiring impact: [why it matters]
- Recommendation: [specific action]
- Example: [truth-preserving rewrite, if useful]
```

