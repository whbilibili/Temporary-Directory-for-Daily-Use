"""Validate navigation and task evidence; does not validate business truth."""
from pathlib import Path
from urllib.parse import unquote, urlsplit
import json
import os
import re
import sys

root = Path(__file__).resolve().parents[1]
errors = []
required = ['AGENTS.md', 'CLAUDE.md', 'README.md', 'docs/00-project/PLAN.md',
            'docs/00-project/STATUS.md', 'docs/01-discovery/FACTS.md',
            'docs/01-discovery/OPEN-QUESTIONS.md', 'tasks/active.md',
            'tasks/feature_list.json', 'prompts/continue-project.md',
            'references/harness-sources.md']
for name in required:
    if not (root / name).is_file():
        errors.append(f'Missing required file: {name}')
# Historical archive is a byte-preserved snapshot; its original links are not current navigation.
checked = 0
markdown_files = []
for directory, children, filenames in os.walk(root):
    children[:] = [name for name in children if name not in {
        'node_modules', '.venv', '.next', '.runtime', '.git', '__pycache__'
    }]
    markdown_files.extend(Path(directory) / name for name in filenames if name.endswith('.md'))
for file in markdown_files:
    if 'archive' in file.relative_to(root).parts:
        continue
    content = re.sub(r'```.*?```', '', file.read_text(), flags=re.S)
    for raw in re.findall(r'\[[^\]\n]+\]\(([^)\n]+)\)', content):
        target = raw.strip().split(' "', 1)[0].strip('<>')
        parsed = urlsplit(target)
        if parsed.scheme or target.startswith('#'):
            continue
        path = unquote(parsed.path)
        if path and not (file.parent / path).exists():
            errors.append(f'Broken link: {file.relative_to(root)} -> {target}')
        checked += 1
try:
    tasks = json.loads((root / 'tasks/feature_list.json').read_text())['tasks']
    ids = [t['id'] for t in tasks]
    if len(ids) != len(set(ids)):
        errors.append('Duplicate task IDs')
    by_id = {t['id']: t for t in tasks}
    for task in tasks:
        name = task['id']
        if task['status'] not in {'todo', 'in-progress', 'blocked', 'done'}:
            errors.append(f'{name}: invalid status')
        if not task.get('acceptance') or not task.get('artifact'):
            errors.append(f'{name}: missing acceptance or artifact')
        for dep in task['dependencies']:
            if dep not in by_id:
                errors.append(f'{name}: unknown dependency {dep}')
            elif task['status'] == 'done' and by_id[dep]['status'] != 'done':
                errors.append(f'{name}: dependency {dep} not done')
        if task['status'] == 'done':
            if not task.get('evidence'):
                errors.append(f'{name}: done without evidence')
            for item in [task['artifact'], *task.get('evidence', [])]:
                if not (root / item).is_file():
                    errors.append(f'{name}: missing completed artifact/evidence {item}')
    def visit(name, path):
        if name in path:
            errors.append(f'Dependency cycle: {name}')
            return
        for dep in by_id[name]['dependencies']:
            if dep in by_id:
                visit(dep, path | {name})
    for name in ids:
        visit(name, set())
except (KeyError, TypeError, json.JSONDecodeError, FileNotFoundError) as exc:
    errors.append(f'Invalid task table: {exc}')
if errors:
    print('\n'.join(errors))
    sys.exit(1)
print(f'PASS: {len(required)} required files, {checked} local links, {len(tasks)} tasks checked.')
print('Historical archive excluded; content truth and Demo behavior require separate review.')
