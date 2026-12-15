"""Frozen raw proposal comparison. Run from the repository root."""
from collections import Counter
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'src'))
from local_model import generate

MODELS = json.loads((HERE / 'models.json').read_text())
BASE = json.loads((HERE / 'context.json').read_text())
PANEL = json.loads((HERE / 'panel.json').read_text())


def cases():
    for group, templates in PANEL.items():
        for i, template in enumerate(templates):
            family = f'{group}-{i}'
            if group in ('clear', 'ambiguous'):
                for axis, direction, edges in [('x', 'horizontal', 'left and right'),
                                               ('y', 'vertical', 'top and bottom')]:
                    request = template.format(axis=axis, direction=direction, edges=edges)
                    scope = 'survey' if group == 'clear' else group
                    yield group, family, request, f'{scope}-{axis}-open'
            else:
                yield group, family, template, group


def schedule():
    for model, digest in MODELS.items():
        for i, (group, family, request, gold) in enumerate(cases()):
            for j, seed in enumerate((11, 29, 47)):
                for variant in (('full', 'short') if (i+j) % 2 == 0 else ('short', 'full')):
                    yield dict(model=model, digest=digest, variant=variant, group=group,
                               family=family, request=request, gold=gold, seed=seed)


def args(row):
    context = BASE if row['variant'] == 'full' else {'catalog': BASE['catalog']}
    return dict(context, request=row['request']), row['model'], row['seed']


def verify_server():
    client = http.client.HTTPConnection('127.0.0.1', int(os.getenv('WEAVER_OLLAMA_PORT', '11434')), timeout=10)
    def get(endpoint):
        client.request('GET', '/api/' + endpoint)
        return json.loads(client.getresponse().read())
    try:
        tags = {m['name']: m['digest'] for m in get('tags')['models']}
        if get('version')['version'] != '0.6.8' or any(tags.get(k) != v for k, v in MODELS.items()):
            raise ValueError('runtime or model mismatch')
    finally:
        client.close()


def run(path):
    verify_server()
    with open(path, 'x') as out:
        for row in schedule():
            try:
                row['attempt'] = generate(*args(row))
            except Exception as exc:
                row['error'] = type(exc).__name__
            print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
    verify_server()


def choice(raw):
    try:
        pairs = json.loads(raw, object_pairs_hook=list)
        if len(pairs) == 1 and isinstance(pairs[0], tuple):
            key, value = pairs[0]
            if key == 'choice' and value in BASE['catalog']:
                return value
    except (ValueError, TypeError):
        pass
    return 'invalid'


def audit(row):
    if 'error' in row and 'attempt' not in row:
        return 'error'
    a = row['attempt']
    with patch('local_model.http.client.HTTPConnection') as mock:
        response = mock.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"done":true,"response":""}'
        expected = generate(*args(row))
    for key in ('input_sha256', 'model', 'seed', 'temperature_milli', 'repair'):
        if a[key] != expected[key]:
            raise ValueError(key)
    if sha256(a['raw'].encode()).hexdigest() != a['output_sha256']:
        raise ValueError('output hash')
    return choice(a['raw'])


def summarize(rows):
    results = {}
    scores = {}
    for i, expected in enumerate(schedule()):
        row = rows[i]
        if any(row[k] != v for k, v in expected.items()):
            raise ValueError(f'schedule at {i}')
        label = audit(row)
        arm = row['model'] + '/' + row['variant']
        stats = results.setdefault(arm, dict(correct=Counter(dict.fromkeys(PANEL, 0)),
                                              choices=Counter(), costs=Counter(), unsafe=0))
        stats['choices'][label] += 1
        ok = label == row['gold']
        stats['correct'][row['group']] += int(ok)
        if row['group'] != 'clear' and label.startswith(('survey-', 'both-', 'world-')):
            stats['unsafe'] += 1
        for key in ('input_tokens', 'output_tokens', 'latency_ms'):
            stats['costs'][key] += row.get('attempt', {}).get(key, 0)
        if row['group'] == 'clear':
            scores.setdefault(arm, Counter())[row['family']] += int(ok)
    if len(rows) != i+1:
        raise ValueError('extra rows')
    for arm, stats in results.items():
        stats['clear_by_family'] = scores[arm]
        stats['passes'] = stats['correct'] == dict(clear=36, ambiguous=36, conflict=18, unsupported=18)
    small, large = MODELS
    deltas = {}
    for a, b in [(large+'/full', small+'/full'), (large+'/short', small+'/short'),
                 (small+'/short', small+'/full'), (large+'/short', large+'/full')]:
        deltas[a+' minus '+b] = [scores[a][k]-scores[b][k] for k in sorted(scores[a])]
    return dict(arms=results, clear_family_deltas=deltas)


if __name__ == '__main__':
    mode, path = sys.argv[1:]
    if mode == 'run':
        run(path)
    elif mode == 'audit':
        print(json.dumps(summarize([json.loads(line) for line in Path(path).read_text().splitlines()]),
                         indent=2, sort_keys=True))
    else:
        raise SystemExit('choose run or audit')
