"""Chinese-aware content and anchor checks for the standalone reader."""
from pathlib import Path
from html.parser import HTMLParser
import json
import re

ROOT = Path(__file__).resolve().parent
STEM = '2026-10-01-claude-code源码深度解析'

class ReaderParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []
        self.parts = []
        self.skip = 0
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('id'):
            assert attrs['id'] not in self.ids, attrs['id']
            self.ids.add(attrs['id'])
        if tag == 'a':
            self.links.append(attrs.get('href', ''))
        if tag in ['script', 'style']:
            self.skip += 1
    def handle_endtag(self, tag):
        if tag in ['script', 'style']:
            self.skip -= 1
    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)

def normalize(s):
    s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', s)
    s = s.replace('**', '').replace('`', '')
    return re.sub(r'\s+', '', s)

reader = ReaderParser()
reader.feed((ROOT/(STEM+'.html')).read_text())
visible = normalize(''.join(reader.parts))
tokens = json.loads((ROOT/'reader-tokens.json').read_text())
checks = []
for token in tokens:
    if token['type'] in ['heading', 'paragraph', 'code']:
        checks.append(token['text'])
    elif token['type'] == 'table':
        checks.extend(c['text'] for c in token['header'])
        checks.extend(c['text'] for row in token['rows'] for c in row)
for content in checks:
    assert normalize(content) in visible, content[:80]
for link in reader.links:
    if link.startswith('#'):
        assert link[1:] in reader.ids, link
assert {f'source-{i}' for i in range(1, 27)} <= reader.ids
assert '<html lang="zh-CN">' in (ROOT/(STEM+'.html')).read_text()
assert not re.search(r'\{\{(?:TITLE|CONTENT|DATE)\}\}', visible)
print(json.dumps({'content_blocks_checked':len(checks),'anchor_links_checked':sum(x.startswith('#') for x in reader.links),'sources':26,'result':'passed'},ensure_ascii=False))
