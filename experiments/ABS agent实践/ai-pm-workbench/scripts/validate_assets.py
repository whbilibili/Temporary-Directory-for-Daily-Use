"""Dependency-free asset checks; not a general YAML parser or behavior evaluator."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
errors=[];skills=list((ROOT/'.agents/skills').glob('*/SKILL.md'))
for p in skills:
 text=p.read_text();match=re.match(r'\A---\nname: ([a-z0-9-]+)\ndescription: ("[^\n]+")\n---\n',text)
 if not match:errors.append(str(p)+': unsupported/missing frontmatter');continue
 if match[1]!=p.parent.name:errors.append(str(p)+': folder/name mismatch')
 try:description=json.loads(match[2])
 except ValueError:errors.append(str(p)+': invalid quoted description');continue
 if not description.strip():errors.append(str(p)+': empty description')
 if '[TODO]' in text or '[待填写]' in text:errors.append(str(p)+': unfinished skill scaffold')
for s in json.loads((ROOT/'config/workflow.json').read_text())['stages']:
 if not (ROOT/'.agents/skills'/s['skill']/'SKILL.md').is_file():errors.append('missing '+s['skill'])
 if not (ROOT/'templates'/s['filename']).is_file():errors.append('missing '+s['filename'])
for p in [ROOT/'README.md',*list((ROOT/'docs').rglob('*.md'))]:
 for link in re.findall(r'\]\(([^)]+)\)',p.read_text()):
  if '://' not in link and not (p.parent/link.split('#')[0]).exists():errors.append(str(p)+': missing '+link)
print(json.dumps({'ok':not errors,'skill_count':len(skills),'errors':errors,'scope':'frontmatter/naming/scaffold/local references only; target-client discovery and PM judgment require real sessions'},ensure_ascii=False,indent=2))
raise SystemExit(2 if errors else 0)
