"""Validate captured evidence and current source URL accessibility."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parent
sources = json.loads((root / 'sources.json').read_text())

def check(source):
    evidence = root / source['local_evidence']
    assert hashlib.sha256(evidence.read_bytes()).hexdigest() == source['sha256']
    response = subprocess.run(
        ['curl', '-sS', '-I', '-L', '--fail', '--max-time', '15',
         '-o', '/dev/null', '-w', '%{http_code}', source['url']],
        capture_output=True, text=True)
    return {'num': source['num'], 'url': source['url'],
            'http_status': response.stdout.strip(),
            'accessible': response.returncode == 0,
            'captured_evidence_hash_verified': True,
            'error': response.stderr.strip() if response.returncode else ''}

with ThreadPoolExecutor(max_workers=8) as pool:
    results = list(pool.map(check, sources))
(root / 'citation-validation.json').write_text(json.dumps(
    {'checked_on': '2026-10-16',
     'method': 'HTTPS HEAD with redirects, plus SHA256 verification of captured source body',
     'results': results}, ensure_ascii=False, indent=2))
print('Accessible sources:', sum(x['accessible'] for x in results), '/', len(results))
print('Failures:', [(x['num'], x['http_status']) for x in results if not x['accessible']])
