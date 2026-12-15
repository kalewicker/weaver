"""Verify the frozen comparison offline, including the host's original context."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

folder = Path('experiments/m6b')
sys.path.insert(0, str(folder.resolve()))
import compare

with tempfile.TemporaryDirectory() as tmp:
    project = Path(tmp) / 'project'
    subprocess.check_output(['bin/weaver', 'init', project, '--world', 'examples/seam/world.json',
                             '--tag', 'R0'])
    actual = subprocess.check_output(['sbcl', '--script', folder/'context.lisp', project])
    assert json.loads(actual) == compare.BASE

for raw in ('{}', 'null', 'invalid', '{"choice":"survey-x-open","extra":1}',
            '{"choice":"question","choice":"question"}', '{"choice":"unknown"}',
            '[["choice","question"]]'):
    assert compare.choice(raw) == 'invalid'
assert compare.choice('{"choice":"question"}') == 'question'

old = folder.parent / 'm6'
panel = json.loads((old/'e05.json').read_text())
requests = {case[2] for case in compare.cases()}
assert len(requests) == 36 and requests.isdisjoint(x for group in panel.values() for x in group)
previous = json.loads((old/'e05-results.jsonl').read_text().splitlines()[1])
historical = dict(next(compare.schedule()), request=previous['request'], attempt=previous['attempts'][0])
assert compare.audit(historical) == previous['classifier']

rows = [json.loads(line) for line in (folder/'results.jsonl').read_text().splitlines()]
assert len(rows) == 432
summary = compare.summarize(rows)
assert summary == json.loads((folder/'summary.json').read_text())
assert len(summary['arms']) == 4
for arm in summary['arms'].values():
    assert sum(arm['choices'].values()) == 108
    assert sum(arm['clear_by_family'].values()) == arm['correct']['clear']

for key in ('input_sha256', 'output_sha256'):
    try:
        compare.audit(dict(historical, attempt={**historical['attempt'], key: '0'*64}))
    except ValueError:
        continue
    raise AssertionError(key)
print('M6b offline comparison audit passed')
