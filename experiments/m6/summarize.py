"""Recheck panel completeness, hashes and paired denominators without model calls."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

root = Path(__file__).resolve().parent
panel = json.loads((root/'e05.json').read_text())
rows = [json.loads(line) for line in (root/'e05-results.jsonl').read_text().splitlines()]
pairs = [json.loads(line) for line in (root/'e06-results.jsonl').read_text().splitlines()]
seeds = [11, 29, 47]
assert [(r['group'], r['case'], r['request'], r['seed']) for r in rows] == [
    (group, i, text, seed) for group, texts in panel.items()
    for i, text in enumerate(texts) for seed in [None, *seeds]]
assert [(r['side'], r['axes'], r['seed']) for r in pairs] == list(product(
    [7, 9, 11], ['xx', 'xy', 'yx', 'yy'], seeds))
assert all(not r['published'] and r['drafts'] == 0 for r in rows)


def costs(attempts):
    for a in attempts:
        assert sha256(a['raw'].encode()).hexdigest() == a['output_sha256']
    return {k: sum(a[k] for a in attempts) for k in ('latency_ms', 'input_tokens', 'output_tokens')}


def classify(records):
    return {group: dict(correct=sum(r['correct'] for r in records if r['group'] == group),
                        kinds=Counter(r['kind'] for r in records if r['group'] == group))
            for group in panel}


live = [r for r in rows if r['seed'] is not None]
assert all(json.loads(r['attempts'][-1]['raw'])['choice'] == r['classifier'] for r in live)
assert all(r['kind'] in ('alternatives', 'question') for r in live if r['group'] == 'ambiguous')
e05 = dict(grammar=classify([r for r in rows if r['seed'] is None]), guarded=classify(live),
           raw=Counter(r['classifier'] for r in live),
           costs=costs([a for r in live for a in r['attempts']]))
calls = [a for r in pairs for step in r['steps'] for a in step['attempts']]
e06 = dict(calls=len(calls), costs=costs(calls),
           arms={arm: Counter(r['arms'][arm].get('failure', 'complete') for r in pairs) for arm in 'ABD'})
print(json.dumps(dict(e05=e05, e06=e06), indent=2))
